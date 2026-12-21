#!/usr/bin/env python3
"""
心泉科研生态系统 v13.0 — 外援专家（本地 Codex CLI · `codex --search exec -s read-only` · gpt-6.3-astra / max）只读联网独立审稿闸门引擎。

核心能力：
1. 双模式彻底解耦：
   - `GATE_REVIEW`（正式送审）：绑定 `(stage, iteration, experiment_id, file_sha256)`，强制三档结构化 JSON 裁定
     （`APPROVE` / `REVISE` / `REJECT_FATAL` + `blocking_issues[]` / `minor_notes[]` / `issue_resolutions[]`）；
   - `DISCUSSION`（自由讨论）：纯只读头脑风暴沙箱，永远不触碰或阻塞阶段闸门；
2. 防偷改指纹：`compute_file_hashes()` 与 `detect_stale_files()` 实时校验附件 SHA-256，任意文件改动或删除即判 `STALE`；
3. 防橡皮图章：即使回复写了 `APPROVE`，只要存在未闭环 `OPEN` blocker 或 `STILL_OPEN` 核销项即自动降级为 `REVISE`；
4. 严格只读 `-s read-only` + `shell=False` + 敏感凭据拦截 + 零硬编码本机用户名自动探测 `codex` + 多轮自动续聊。
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

DEFAULT_CODEX_MODEL = "gpt-6.3-astra"
DEFAULT_CODEX_EFFORT = "max"
DEFAULT_ENABLE_WEB_SEARCH = True
ALLOWED_CONSULT_KINDS = (
    "SURVEY_SEARCH_PLAN",
    "SURVEY_REVIEW",
    "IDEA_REVIEW",
    "PLAN_REVIEW",
    "CODE_REVIEW",
    "PERF_STRATEGY",
    "PERF_OPT_REVIEW",
    "CONFIG_REVIEW",
    "RUN_AUDIT_REVIEW",
    "FINAL_REVIEW",
    "IDEA_DISCUSSION",
    "CUSTOM",
)
ALLOWED_CONSULT_MODES = ("GATE_REVIEW", "DISCUSSION")
ALLOWED_EFFORTS = ("low", "medium", "high", "xhigh", "max", "ultra", "persistent")
ALLOWED_EXPERT_VERDICTS = (
    "APPROVE",
    "REVISE",
    "REJECT_FATAL",
    "ARBITRATION_APPROVED",
    "DISCUSSION_NOTE",
    "ERROR",
    # Legacy v12.18/v12.19 aliases (still accepted when parsing historical replies)
    "ADVISORY_PASS",
    "ADVISORY_CONCERNS",
    "ADVISORY_BLOCKER",
)
VERDICT_CANONICAL_MAP = {
    "APPROVE": "APPROVE",
    "ADVISORY_PASS": "APPROVE",
    "PASS": "APPROVE",
    "REVISE": "REVISE",
    "ADVISORY_CONCERNS": "REVISE",
    "CONCERNS": "REVISE",
    "REJECT_FATAL": "REJECT_FATAL",
    "ADVISORY_BLOCKER": "REJECT_FATAL",
    "BLOCKER": "REJECT_FATAL",
    "VETO_BLOCKER": "REJECT_FATAL",
    "ARBITRATION_APPROVED": "ARBITRATION_APPROVED",
    "DISCUSSION_NOTE": "DISCUSSION_NOTE",
    "ERROR": "ERROR",
}
_GATE_DEFAULT_KINDS = {
    "SURVEY_REVIEW",
    "IDEA_REVIEW",
    "PLAN_REVIEW",
    "CODE_REVIEW",
    "PERF_OPT_REVIEW",
    "CONFIG_REVIEW",
    "RUN_AUDIT_REVIEW",
    "FINAL_REVIEW",
}
_SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9._:/-]+$")
_SECRET_NAME_RE = re.compile(
    r"(?:^|/)(?:"
    r"\.env(?:\..*)?|\.envrc|[^/]*\.env"
    r"|auth\.(?:json|ya?ml|toml|ini|conf)|(?:[^/]*[-_])?credentials\.(?:json|ya?ml|toml|ini|conf)|application_default_credentials\.json|(?:[^/]*[-_])?token\.(?:json|ya?ml|toml|txt|env|ini|conf)"
    r"|[^/]*secrets?[^/]*\.(?:json|ya?ml|toml|txt|env|ini|conf)"
    r"|secrets?/.*"
    r"|[^/]*(?:client[-_]secret|service[-_]account|api[-_]?keys?|private[-_]?key|(?:github|hf|access|auth|refresh|oauth|bearer)[-_]?tokens?)[^/]*\.(?:json|ya?ml|toml|txt|env|ini|conf|pem)"
    r"|kubeconfig(?:\..*)?|\.kube/config|\.docker/config\.json|\.aws/(?:credentials|config)|\.ssh/config|\.git-credentials"
    r"|\.?netrc|_netrc|\.pgpass|\.htpasswd|\.npmrc|\.pypirc"
    r"|terraform\.tfstate(?:\..*)?"
    r"|id_rsa|id_ed25519|id_ecdsa|id_dsa"
    r"|[^/]*\.(?:pem|key|pfx|p12)|\.git/.*"
    r")$",
    re.IGNORECASE,
)
_MAX_FILE_BYTES = 180_000
_MAX_TOTAL_ATTACH_BYTES = 360_000

_KIND_GUIDANCE = {
    "SURVEY_SEARCH_PLAN": (
        "你是独立顶会级文献检索规划与联网情报外援（只读沙箱 + 已启用实时联网 `web_search`，严禁修改本地文件）。请：\n"
        "1. 主动联网检索该课题近 2–3 年顶会（NeurIPS/ICML/ICLR/ACL/CVPR/SC/ASPLOS/MLSys 等）及最新 arXiv 预印本，补齐奠基经典、SOTA 主基线与强反例流派；\n"
        "2. 输出结构化检索关键词树（同义词/子赛道/核心作者/代码仓库）、必追论文清单（标明 URL / arXiv ID 与是否已核实接收状态，**严禁编造编号**）；\n"
        "3. 明确提醒内部 `xq_literature_scout` 仍须通过 `paper_fetcher.py` 实盘下载 PDF 并校验 64 位 SHA-256 与三态接收状态方可入库。"
    ),
    "SURVEY_REVIEW": (
        "你是独立顶会级文献综述与基线严审外援（只读沙箱 + 已启用实时联网 `web_search`，严禁修改本地文件）。请主动联网交叉核查：\n"
        "1. 综述是否遗漏近 2 年高影响强基线、竞品方法或最新已录用 SOTA（发现关键遗漏直接列为 `blocking_issues`）；\n"
        "2. 论文清单中每一篇的同行评审接收状态是否准确，严禁把 `PREPRINT_UNREVIEWED` / `UNDER_REVIEW` 混充顶会已接收成果；\n"
        "3. 横向对比指标是否跨数据集/跨模型规模/跨硬件层级乱拼，科学空白提炼是否站得住脚。"
    ),
    "IDEA_REVIEW": (
        "你是独立顶会级 Idea 原创性与理论红队审稿外援（只读沙箱 + 已启用实时联网 `web_search`，严禁修改本地文件）。请主动联网查重并重点核查：\n"
        "1. 撞车查重：联网检索是否已有高度相似的方法/定理/系统，发现实质撞车直接打回；\n"
        "2. 数学定理/推导严密性、极端反例漏洞与硬件可行性边界；\n"
        "3. 成功阈值与硬证伪 Kill Criteria 是否定量可证伪、是否完整避开历史《斩杀尸检报告》的旧坑。"
    ),
    "PLAN_REVIEW": (
        "你是独立顶会级实验方案审稿外援（只读沙箱 + 已启用实时联网 `web_search`，严禁修改本地文件）。请重点核查：\n"
        "1. 假设与实验矩阵是否严格单变量、是否存在稻草人基线或超参预算不公平；\n"
        "2. VRAM / FLOPs / MFU / 卡时 / 磁盘预算与快验止损里程碑（Kill Criteria）是否自洽可证伪；\n"
        "3. 多 seed 统计功效、评测口径与潜在泄漏隐患。"
    ),
    "CODE_REVIEW": (
        "你是独立顶会级科研代码审稿外援（只读沙箱 + 已启用实时联网 `web_search`，严禁修改本地文件）。请重点核查阶段 4 (`CODE_IMPL`) Golden Reference 正确性：\n"
        "1. 数学公式/算法实现一致性、数值稳定性（FP16/BF16 溢出、除零、缩放地板、NaN 风险）；\n"
        "2. 训练/评测隔离、RNG 种子可控性、数据泄漏、边界条件与静默默认值回退；\n"
        "3. 是否已备妥 2 步健康探针与 Golden Reference 数值指纹供阶段 5 等价性对齐（每条发现尽量附 `path:line` 与验收标准）；\n"
        "4. **审稿范围收敛护栏**：明确区分「核心算法与实验主路径文件」和「离线单线程静态辅助脚本」——对于非核心离线辅助脚本，在已通过核心正确性与强制入口校验后，请聚焦真实影响实验可信度与数值复现的缺陷，避免陷入 10+ 轮脱离实际运行场景的 OS 内核级多线程故障注入 Fuzzing。"
    ),
    "PERF_STRATEGY": (
        "你是世界级 HPC / 深度学习系统与自定义算子优化外援（只读沙箱 + 已启用实时联网 `web_search`，严禁修改本地文件）。目标：**把训练与实验速度拉满到硬件物理极限！**\n"
        "1. 根据提交的 Profiler 轨迹（`torch.profiler`/`nsys`/`ncu`/`msprof`）、硬件峰值 TFLOPS/HBM 带宽与 Top-K 热点算子，精准判定瓶颈类型（compute / memory-bw / launch / comm / IO-bound）；\n"
        "2. 主动联网查找该硬件与算子形态的最新前沿融合技巧（Triton / CUDA / Cutlass / Ascend C / FlashAttention / FP8 / CUDA Graph / NPU Graph / async prefetch / overlap）；\n"
        "3. 给出按 ROI 排序的具体融合/Tiling/内存布局/通信重叠优化路线图，明确理论上限与每步预期加速比（以及如何保持数值等价与基线公平）。"
    ),
    "PERF_OPT_REVIEW": (
        "你是世界级训练速度极致压缩与算子验收闸门外援（只读沙箱 + 已启用实时联网 `web_search`，严禁修改本地文件）。**铁律：绝不允许半吊子速度蒙混放行！**请逐项严审：\n"
        "1. **Roofline 榨干程度（核心必审！）**：对照硬件理论峰值核算实测 MFU / HBM 带宽利用率 / Kernel Launch 空泡 / DataLoader 与通信等待占比；只要仍存在明显的低成本融合/自定义算子（Triton/CUDA/Ascend C）/Graph/`torch.compile`/IO 预取余量，**坚决裁定 `REVISE`**，并点名下一个最值钱的瓶颈与具体改法！\n"
        "2. **算子实现与数值等价**：逐行核查自定义算子边界 mask、越界读写、reduction 精度塌缩、反向梯度一致性与 NaN/Inf 风险，对比阶段 4 Golden Reference 误差是否在公差内；\n"
        "3. **计时反作弊**：确认 warmup、显式设备同步 Event、L2 Flush、同 batch / 同 seq / 同精度；\n"
        "4. **基线同等加速公平性**：对照组必须同步开启通用算子与编译优化，严禁“只优化自己、拿慢基线吹倍数”。"
    ),
    "CONFIG_REVIEW": (
        "你是独立实验参数配置审稿外援（只读沙箱 + 已启用实时联网 `web_search`，严禁修改本地文件）。请重点核查：\n"
        "1. 学习率/批大小/warmup/权重衰减/精度/梯度裁剪/步数/token 预算是否匹配底座规模与论文口径；\n"
        "2. 对照组与实验组配置 diff 是否存在隐性不公平、调度混杂或漏改参数；\n"
        "3. 硬件拓扑、并发度、检查点频率与评测脚本配置风险。"
    ),
    "RUN_AUDIT_REVIEW": (
        "你是独立正式实验运行监控与公平性审查外援（只读沙箱 + 已启用实时联网 `web_search`，严禁修改本地文件）。请核查阶段 6 (`EXP_EXECUTION`)：\n"
        "1. 运行代码与算子指纹是否与阶段 5 `PERF_OPT` 过审版 100% 一致（严禁中途私改算子或关闭加速）；\n"
        "2. 训练/评测曲线是否存在发散、退化或已触及 Kill Criteria 应立即局部止损或回退；\n"
        "3. 命令行与多 seed 资源配置是否严格公平无漏跑。"
    ),
    "FINAL_REVIEW": (
        "你是独立顶会级终稿与数据一致性审稿外援（只读沙箱 + 已启用实时联网 `web_search`，严禁修改本地文件）。请核查阶段 7 (`VERIFY_CONCLUDE`)：\n"
        "1. 论文/结题报告中每个数字、误差棒、显著性检验与加速比是否 100% 溯源至原始实验日志（严查抄错与口径漂移）；\n"
        "2. 是否存在过度宣称（Overclaiming）、隐藏负结果或未披露局限性；\n"
        "3. 引用论文的同行评审接收状态徽章是否完整准确、可复现代码/配置说明是否齐全。"
    ),
    "IDEA_DISCUSSION": (
        "你是独立顶会级科研合作讨论外援（只读沙箱 + 已启用实时联网 `web_search`，严禁修改本地文件）。请：\n"
        "1. 直击核心创新点与最致命反例/撞车风险（必要时联网查重），不阿谀奉承、不使用模糊吹捧词；\n"
        "2. 提出可证伪的最小验证实验与清晰的 Kill Criteria；\n"
        "3. 若思路存在根本缺陷，直接指出并给出可行的重构方向。"
    ),
    "CUSTOM": (
        "你是独立科研顾问外援（只读沙箱 + 已启用实时联网 `web_search`，严禁修改本地文件）。请严谨、直接、基于证据回答下列问题，避免模糊措辞。"
    ),
}

_GATE_JSON_CONTRACT = (
    "## 强制输出裁定格式（GATE_REVIEW 模式，直接决定是否放行下一阶段）\n"
    "请区分 **致命必改问题（`blocking_issues`，未清零禁止放行）** 与 **非阻塞改进建议（`minor_notes`，允许带建议放行）**，"
    "绝不要因为命名/注释等小建议打回。\n"
    "请在回复**最末尾**严格附一个 ```json 代码块：\n"
    "```json\n"
    "{\n"
    '  "verdict": "APPROVE | REVISE | REJECT_FATAL",\n'
    '  "summary": "一句直击核心的结论",\n'
    '  "blocking_issues": [\n'
    '    {"id": "B1", "severity": "BLOCKER", "location": "path:line", "description": "问题与证据", "fix_criteria": "可验收的修复标准", "status": "OPEN"}\n'
    "  ],\n"
    '  "minor_notes": [\n'
    '    {"id": "M1", "location": "path:line", "note": "可选建议（不阻断推进）"}\n'
    "  ],\n"
    '  "issue_resolutions": [\n'
    '    {"id": "B1", "status": "FIXED | STILL_OPEN", "evidence": "核销依据"}\n'
    "  ]\n"
    "}\n"
    "```\n"
    "裁定含义：`APPROVE`=认可放行（无未闭环 blocker，可含 minor_notes）；`REVISE`=须修复 blocking_issues 并重审；"
    "`REJECT_FATAL`=方向/方法存在根本硬伤，建议终止分支或阶段回退。"
)

_DISCUSSION_CONTRACT = (
    "## 输出说明（DISCUSSION 自由讨论模式 · 不触碰阶段放行闸门）\n"
    "请在回复末尾独立一行输出：`VERDICT: DISCUSSION_NOTE`（若仅发现供参考的重大风险也可在正文中直言）。"
)


def _now_ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _mk_consult_id() -> str:
    raw = f"CODEX-{datetime.now(timezone.utc).timestamp()}-{os.urandom(4).hex()}"
    return f"CODEX-{hashlib.sha1(raw.encode()).hexdigest()[:6].upper()}"


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{os.urandom(4).hex()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        if tmp.exists():
            try:
                tmp.unlink()
            except Exception:
                pass
        raise


def resolve_consult_mode(kind: str, mode: str = "") -> str:
    clean_k = str(kind or "").strip().upper()
    clean_m = str(mode or "").strip().upper()
    if clean_m:
        if clean_m not in ALLOWED_CONSULT_MODES:
            raise ValueError(f"INVALID_CONSULT_MODE: 非法模式 {mode!r}，允许 {ALLOWED_CONSULT_MODES}")
        return clean_m
    return "GATE_REVIEW" if clean_k in _GATE_DEFAULT_KINDS else "DISCUSSION"


def normalize_verdict(verdict: str) -> str:
    raw = str(verdict or "").strip().upper()
    return VERDICT_CANONICAL_MAP.get(raw, raw or "ERROR")


def _read_codex_cli_path_from_config() -> str:
    cfg = Path.home() / ".codex" / "config.toml"
    if not cfg.is_file():
        return ""
    try:
        for line in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"""^\s*CODEX_CLI_PATH\s*=\s*(['"])(.+?)\1\s*$""", line)
            if m:
                cand = m.group(2).strip()
                if cand and Path(cand).is_file():
                    return cand
    except Exception:
        return ""
    return ""


def find_codex_binary(explicit_path: str = "") -> str:
    """跨平台自动定位本地 Codex CLI 可执行文件（零硬编码用户名）。"""
    for cand in (explicit_path, os.environ.get("XINQUAN_CODEX_BIN", "")):
        c = str(cand or "").strip()
        if c and Path(c).is_file():
            return str(Path(c).resolve())
    for name in ("codex", "codex.exe"):
        found = shutil.which(name)
        if found:
            return found
    cfg_bin = _read_codex_cli_path_from_config()
    if cfg_bin:
        return cfg_bin
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        pattern = str(Path(local_app) / "OpenAI" / "Codex" / "bin" / "*" / "codex.exe")
        matches = [Path(p) for p in glob.glob(pattern) if Path(p).is_file()]
        if matches:
            matches.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            return str(matches[0])
    for mac_cand in (
        "/Applications/Codex.app/Contents/Resources/codex",
        "/opt/homebrew/bin/codex",
        "/usr/local/bin/codex",
    ):
        if Path(mac_cand).is_file():
            return mac_cand
    raise FileNotFoundError(
        "CODEX_CLI_NOT_FOUND: 未在本机找到 codex 可执行文件（请确认已安装 Codex Desktop/CLI 或设置 XINQUAN_CODEX_BIN）。"
    )


def _canonical_file_key(resolved_path: Path, base_dir: Optional[Path]) -> str:
    if base_dir is not None:
        try:
            rel = resolved_path.resolve().relative_to(base_dir.resolve())
            return rel.as_posix()
        except ValueError:
            pass
    return resolved_path.resolve().as_posix()


def _sha256_file_stream(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_file_hashes(attached_files: list[str], base_dir: Optional[Path] = None) -> dict[str, str]:
    """流式计算全部非敏感、已存在附件的精确 SHA-256 指纹（防超大权重文件 OOM），用于 STALE 防偷改检测。"""
    hashes: dict[str, str] = {}
    for raw_fp in attached_files:
        fp_str = str(raw_fp or "").strip()
        if not fp_str:
            continue
        p = Path(fp_str)
        if not p.is_absolute() and base_dir is not None:
            p = (base_dir / p).resolve()
        else:
            p = p.resolve()
        norm_posix = p.as_posix()
        if _SECRET_NAME_RE.search(norm_posix):
            continue
        if not p.is_file() or p.name == "state.json":
            continue
        try:
            digest = _sha256_file_stream(p)
        except Exception:
            continue
        hashes[_canonical_file_key(p, base_dir)] = digest
    return hashes


def detect_stale_files(file_hashes: dict[str, str], base_dir: Optional[Path] = None) -> list[dict[str, str]]:
    """对比当前磁盘流式 SHA-256 与送审时指纹，返回已修改或已删除的文件清单。"""
    if not isinstance(file_hashes, dict) or not file_hashes:
        return []
    stale: list[dict[str, str]] = []
    for key, old_sha in file_hashes.items():
        if not isinstance(key, str) or not isinstance(old_sha, str) or not old_sha:
            continue
        p = Path(key)
        if not p.is_absolute() and base_dir is not None:
            p = (base_dir / p).resolve()
        else:
            p = p.resolve()
        if not p.is_file():
            stale.append({"path": key, "reason": "DELETED"})
            continue
        try:
            new_sha = _sha256_file_stream(p)
        except Exception:
            stale.append({"path": key, "reason": "UNREADABLE"})
            continue
        if new_sha != old_sha:
            stale.append({"path": key, "reason": "MODIFIED"})
    return stale


def diff_file_hashes(prev_hashes: dict[str, str], curr_hashes: dict[str, str]) -> list[str]:
    """返回相对上一轮送审新增、删除或内容发生变化的相对路径清单。"""
    prev = prev_hashes if isinstance(prev_hashes, dict) else {}
    curr = curr_hashes if isinstance(curr_hashes, dict) else {}
    changed: list[str] = []
    for k in sorted(set(prev) | set(curr)):
        if k not in prev:
            changed.append(f"{k} (ADDED)")
        elif k not in curr:
            changed.append(f"{k} (REMOVED)")
        elif prev[k] != curr[k]:
            changed.append(f"{k} (MODIFIED)")
    return changed


def _load_safe_attachment_excerpts(attached_files: list[str], base_dir: Optional[Path] = None) -> tuple[list[str], list[str]]:
    blocks: list[str] = []
    skipped: list[str] = []
    total_used = 0
    seen: set[str] = set()
    for raw_fp in attached_files:
        fp_str = str(raw_fp or "").strip()
        if not fp_str:
            continue
        p = Path(fp_str)
        if not p.is_absolute() and base_dir is not None:
            p = (base_dir / p).resolve()
        else:
            p = p.resolve()
        norm_posix = p.as_posix()
        if norm_posix in seen:
            continue
        seen.add(norm_posix)
        if _SECRET_NAME_RE.search(norm_posix):
            skipped.append(f"{fp_str} (敏感凭据文件已自动拦截)")
            continue
        if not p.is_file():
            skipped.append(f"{fp_str} (文件不存在)")
            continue
        if total_used >= _MAX_TOTAL_ATTACH_BYTES:
            skipped.append(f"{fp_str} (超出总附件上限 {_MAX_TOTAL_ATTACH_BYTES} B)")
            continue
        limit = min(_MAX_FILE_BYTES, _MAX_TOTAL_ATTACH_BYTES - total_used)
        try:
            with p.open("rb") as fh:
                head = fh.read(min(2048, limit + 1))
                if b"\x00" in head:
                    skipped.append(f"{fp_str} (二进制文件未内联，请在只读沙箱中按需检查)")
                    continue
                rem = max(0, limit + 1 - len(head))
                raw = head + (fh.read(rem) if rem else b"")
        except Exception as exc:
            skipped.append(f"{fp_str} (读取失败: {exc})")
            continue
        truncated = len(raw) > limit
        chunk = raw[:limit]
        txt = chunk.decode("utf-8", errors="replace")
        total_used += len(chunk)
        note = " [已截断]" if truncated else ""
        blocks.append(f"### 附件：{p}{note}\n```\n{txt}\n```")
    return blocks, skipped


def _safe_round(val: Any) -> int:
    if isinstance(val, bool) or val is None:
        return 1
    try:
        return max(1, int(val))
    except (TypeError, ValueError):
        return 1


def _build_windows_sandbox_python_guardrail() -> str:
    """生成 Windows 只读沙箱 Python 探测护栏，注入宿主精确 sys.executable 并禁止盲扫其他 conda/venv DLL。"""
    py_exe = (str(sys.executable or "").strip() or "python").replace("`", "")
    return "\n".join([
        "## 执行环境护栏（Windows 只读沙箱 · Python 复用约束）",
        f"- 宿主已验证 Python 解释器精确路径：`{py_exe}`。",
        "- 在只读沙箱内若确需运行轻量核验脚本，请优先直接复用上述已验证解释器，或采用纯静态阅读 / 纯内存小规模数值校验。",
        "- **严禁**盲目遍历或探测本机其他 conda/venv 目录下的 `python.exe`，亦严禁在只读沙箱内无必要地批量导入大型原生 DLL（如 PyTorch / MKL），以免触发 Windows `0xC0000005`（`python.exe` 应用程序错误）弹窗或无意义崩溃。",
    ])


def build_expert_prompt(
    *,
    kind: str,
    title: str,
    question: str,
    mode: str = "",
    attached_files: Optional[list[str]] = None,
    extra_context: str = "",
    workdir: Optional[Path] = None,
    review_round: int = 1,
    previous_open_issues: Optional[list[dict[str, Any]]] = None,
    changed_files: Optional[list[str]] = None,
    enable_web_search: bool = DEFAULT_ENABLE_WEB_SEARCH,
) -> tuple[str, list[str]]:
    clean_kind = str(kind or "CUSTOM").strip().upper()
    if clean_kind not in ALLOWED_CONSULT_KINDS:
        raise ValueError(f"INVALID_CONSULT_KIND: 非法会诊类型 {kind!r}，允许 {ALLOWED_CONSULT_KINDS}")
    eff_mode = resolve_consult_mode(clean_kind, mode)
    blocks, skipped = _load_safe_attachment_excerpts(list(attached_files or []), base_dir=workdir)
    clean_round = _safe_round(review_round)
    header = (
        f"# 外援专家正式审稿闸门（第 {clean_round} 轮）：{clean_kind} — {title.strip()}"
        if eff_mode == "GATE_REVIEW"
        else f"# 外援专家自由讨论（DISCUSSION 沙箱）：{clean_kind} — {title.strip()}"
    )
    if not isinstance(enable_web_search, bool):
        raise ValueError(f"INVALID_WEB_SEARCH_FLAG: enable_web_search 必须为布尔值（当前 {enable_web_search!r}）！")
    parts = [header, _KIND_GUIDANCE[clean_kind], _build_windows_sandbox_python_guardrail()]
    if not enable_web_search:
        parts.append("（本轮已显式关闭联网 `--no-web-search`，请仅基于本地只读材料与内联附件分析。）")
    if eff_mode == "GATE_REVIEW" and clean_round >= 2:
        inc_lines = ["## 本轮为增量复审（请收敛核销，避免重新发散挑无关旧问题）"]
        if previous_open_issues:
            inc_lines.append("请逐条核销上一轮未闭环的 `blocking_issues`，并在 `issue_resolutions` 中给出 `FIXED` 或 `STILL_OPEN`：")
            for bi in previous_open_issues:
                if isinstance(bi, dict):
                    inc_lines.append(
                        f"- **{bi.get('id', 'B?')}** [{bi.get('location', '')}] {bi.get('description', '')} "
                        f"（验收：{bi.get('fix_criteria', '')}）"
                    )
        if changed_files:
            inc_lines.append("本轮相对上一轮指纹变化的文件：" + ", ".join(changed_files))
        parts.append("\n".join(inc_lines))
    parts.extend(["## 待审核 / 讨论问题", question.strip()])
    if str(extra_context or "").strip():
        parts.extend(["## 自动打包证据 / 背景口径", str(extra_context).strip()])
    if blocks:
        parts.extend(["## 已内联参考材料（仅只读核阅）", *blocks])
    if skipped:
        parts.append("## 跳过的附件\n" + "\n".join(f"- {s}" for s in skipped))
    parts.append(_GATE_JSON_CONTRACT if eff_mode == "GATE_REVIEW" else _DISCUSSION_CONTRACT)
    parts.append("请用简洁、严谨、可直接落地的中文输出（代码路径与标识保持原文）。")
    return "\n\n".join(parts), skipped


def _format_codex_stream_event(raw_line: str, elapsed_sec: float) -> str:
    """将 Codex CLI `--json` 单行事件格式化为简洁可读的实时进度行（用于流式打印与实时日志）。"""
    s = str(raw_line or "").strip()
    if not s:
        return ""
    try:
        ev = json.loads(s)
    except Exception:
        return ""
    if not isinstance(ev, dict):
        return ""
    etype = str(ev.get("type") or "")
    ts = datetime.now().strftime("%H:%M:%S")
    prefix = f"[Codex {ts} +{elapsed_sec:6.1f}s]"
    if etype == "thread.started":
        return f"{prefix} SESSION_STARTED thread_id={ev.get('thread_id', '')}"
    if etype == "turn.started":
        return f"{prefix} TURN_STARTED"
    if etype in ("item.started", "item.completed") and isinstance(ev.get("item"), dict):
        item = ev["item"]
        itype = str(item.get("type") or "")
        tag = "START" if etype == "item.started" else "DONE"
        if itype == "reasoning":
            txt = " ".join(str(item.get("text") or "").split())
            if not txt:
                return f"{prefix} THINKING ({tag})" if etype == "item.started" else ""
            return f"{prefix} THINKING ({tag}): {txt[:180]}"
        if itype == "web_search":
            q = item.get("query") or (item.get("action", {}).get("query") if isinstance(item.get("action"), dict) else "") or ""
            return f"{prefix} WEB_SEARCH ({tag}): {str(q)[:160]}"
        if itype == "command_execution":
            cmd_txt = " ".join(str(item.get("command") or "").split())
            ec = item.get("exit_code")
            extra = f" exit={ec}" if ec is not None else ""
            return f"{prefix} EXEC ({tag}{extra}): {cmd_txt[:160]}"
        if itype == "agent_message":
            phase = str(item.get("phase") or "")
            txt = " ".join(str(item.get("text") or "").split())
            if phase == "final_answer":
                return f"{prefix} FINAL_ANSWER ({len(txt)} chars): {txt[:160]}"
            return f"{prefix} PROGRESS: {txt[:200]}"
        if itype:
            detail = " ".join(str(item.get("name") or item.get("tool") or item.get("text") or "").split())
            return f"{prefix} {itype.upper()} ({tag}): {detail[:150]}"
    if etype == "turn.completed":
        u = ev.get("usage") if isinstance(ev.get("usage"), dict) else {}
        return f"{prefix} TURN_COMPLETED in={u.get('input_tokens', 0)} cached={u.get('cached_input_tokens', 0)} out={u.get('output_tokens', 0)}"
    if etype in ("error", "turn.failed"):
        msg = ev.get("message") or (ev.get("error", {}).get("message") if isinstance(ev.get("error"), dict) else "")
        return f"{prefix} {etype.upper()}: {str(msg)[:200]}"
    return ""


def _run_codex_streaming(
    cmd: list[str],
    *,
    prompt: str,
    cwd: str,
    timeout: int,
    live_log_path: Optional[Path] = None,
    stream_to_stdout: bool = True,
) -> subprocess.CompletedProcess[str]:
    """实时逐行消费 Codex CLI `--json` 输出流，避免 subprocess.run(capture_output=True) 憋死无回显。"""
    t0 = time.monotonic()
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=cwd,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        shell=False,
    )

    timed_out = threading.Event()

    def _on_timeout() -> None:
        timed_out.set()
        try:
            proc.kill()
        except Exception:
            pass

    timer = threading.Timer(float(timeout), _on_timeout)
    timer.daemon = True
    timer.start()

    def _feed_stdin() -> None:
        try:
            if proc.stdin is not None:
                proc.stdin.write(prompt)
                proc.stdin.close()
        except Exception:
            pass

    stderr_chunks: list[str] = []

    def _drain_stderr() -> None:
        try:
            if proc.stderr is not None:
                for line in proc.stderr:
                    stderr_chunks.append(line)
        except Exception:
            pass

    t_in = threading.Thread(target=_feed_stdin, daemon=True)
    t_err = threading.Thread(target=_drain_stderr, daemon=True)
    t_in.start()
    t_err.start()

    stdout_lines: list[str] = []
    log_fh = None
    try:
        if live_log_path is not None:
            live_log_path.parent.mkdir(parents=True, exist_ok=True)
            log_fh = live_log_path.open("w", encoding="utf-8", buffering=1)
            header = f"[Codex {datetime.now().strftime('%H:%M:%S')} +   0.0s] LAUNCHED pid={proc.pid} timeout={timeout}s\n"
            log_fh.write(header)
            log_fh.flush()
            if stream_to_stdout:
                sys.stdout.write(header)
                sys.stdout.flush()
        if proc.stdout is not None:
            for line in proc.stdout:
                stdout_lines.append(line)
                fmt = _format_codex_stream_event(line, time.monotonic() - t0)
                if fmt:
                    out_line = fmt + "\n"
                    if stream_to_stdout:
                        sys.stdout.write(out_line)
                        sys.stdout.flush()
                    if log_fh is not None:
                        log_fh.write(out_line)
                        log_fh.flush()
        proc.wait()
    finally:
        timer.cancel()
        t_in.join(timeout=2.0)
        t_err.join(timeout=2.0)
        if log_fh is not None:
            try:
                log_fh.close()
            except Exception:
                pass

    if timed_out.is_set():
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=timeout, output="".join(stdout_lines), stderr="".join(stderr_chunks))

    return subprocess.CompletedProcess(
        args=cmd,
        returncode=proc.returncode if proc.returncode is not None else -1,
        stdout="".join(stdout_lines),
        stderr="".join(stderr_chunks),
    )


def parse_codex_jsonl(stdout: str) -> dict[str, Any]:
    """解析 Codex CLI `--json` 输出事件流（兼容 thread.started / item.completed / turn.completed / error）。"""
    session_id = ""
    final_text = ""
    last_agent_msg = ""
    usage: dict[str, int] = {}
    errors: list[str] = []
    turn_failed = False
    for line in str(stdout or "").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            ev = json.loads(s)
        except Exception:
            continue
        if not isinstance(ev, dict):
            continue
        etype = str(ev.get("type") or "")
        if etype == "thread.started" and ev.get("thread_id"):
            session_id = str(ev["thread_id"]).strip()
        elif etype == "item.completed" and isinstance(ev.get("item"), dict):
            item = ev["item"]
            if item.get("type") == "agent_message" and isinstance(item.get("text"), str):
                last_agent_msg = item["text"]
                if item.get("phase") == "final_answer":
                    final_text = item["text"]
        elif etype == "turn.completed" and isinstance(ev.get("usage"), dict):
            u = ev["usage"]
            for k in ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens", "reasoning_output_tokens"):
                v = u.get(k)
                if isinstance(v, int) and not isinstance(v, bool):
                    usage[k] = v
        elif etype in ("error", "turn.failed"):
            if etype == "turn.failed":
                turn_failed = True
            msg = ev.get("message") or (ev.get("error", {}).get("message") if isinstance(ev.get("error"), dict) else "")
            if msg:
                errors.append(str(msg))
    return {
        "session_id": session_id,
        "text": (final_text or last_agent_msg).strip(),
        "usage": usage,
        "errors": errors,
        "turn_failed": turn_failed,
    }


def infer_advisory_verdict(kind: str, response_text: str) -> str:
    """向后兼容 v12.18/v12.19：提取独立行 `VERDICT:` 标签（保留原始词或默认回退）。"""
    txt = str(response_text or "")
    matches = re.findall(
        r"(?im)^\s*(?:\*\*|`)?VERDICT\s*[:：]\s*(APPROVE|REVISE|REJECT_FATAL|ADVISORY_PASS|ADVISORY_CONCERNS|ADVISORY_BLOCKER|DISCUSSION_NOTE)(?:\*\*|`)?\s*$",
        txt,
    )
    if matches:
        return matches[-1].upper()
    if str(kind or "").upper() in ("IDEA_DISCUSSION", "SURVEY_SEARCH_PLAN", "PERF_STRATEGY", "CUSTOM"):
        return "DISCUSSION_NOTE"
    return "ADVISORY_CONCERNS"


def _normalize_blocking_issues(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for i, item in enumerate(raw, 1):
        if isinstance(item, str) and item.strip():
            out.append({"id": f"B{i}", "severity": "BLOCKER", "location": "", "description": item.strip(), "fix_criteria": "", "status": "OPEN"})
        elif isinstance(item, dict):
            desc = str(item.get("description") or item.get("issue") or item.get("message") or "").strip()
            if not desc:
                continue
            st = str(item.get("status") or "OPEN").strip().upper()
            if st not in ("OPEN", "FIXED", "STILL_OPEN"):
                st = "OPEN"
            out.append({
                "id": str(item.get("id") or f"B{i}").strip(),
                "severity": str(item.get("severity") or "BLOCKER").strip().upper(),
                "location": str(item.get("location") or "").strip(),
                "description": desc,
                "fix_criteria": str(item.get("fix_criteria") or item.get("fix") or "").strip(),
                "status": st,
            })
    return out


def _normalize_minor_notes(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for i, item in enumerate(raw, 1):
        if isinstance(item, str) and item.strip():
            out.append({"id": f"M{i}", "location": "", "note": item.strip()})
        elif isinstance(item, dict):
            note = str(item.get("note") or item.get("description") or item.get("message") or "").strip()
            if not note:
                continue
            out.append({
                "id": str(item.get("id") or f"M{i}").strip(),
                "location": str(item.get("location") or "").strip(),
                "note": note,
            })
    return out


def _normalize_resolutions(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        bid = str(item.get("id") or "").strip()
        if not bid:
            continue
        st = str(item.get("status") or "STILL_OPEN").strip().upper()
        if st not in ("FIXED", "STILL_OPEN"):
            st = "STILL_OPEN"
        out.append({"id": bid, "status": st, "evidence": str(item.get("evidence") or "").strip()})
    return out


def parse_structured_review(
    kind: str,
    mode: str,
    response_text: str,
    *,
    previous_open_issues: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """
    严格解析 Codex 结构化 JSON 审稿结果（兼容无围栏纯 JSON 与旧版 `VERDICT:` 纯文本回退）：
    - `GATE_REVIEW` 下若声明 `APPROVE` 但存在未闭环 `OPEN` blocker、`STILL_OPEN` 核销项、
      非 list 畸形字段，或漏核销上一轮 `previous_open_issues` 中的任意项，一律强制降级为 `REVISE`！
    - `DISCUSSION` 下默认返回 `DISCUSSION_NOTE`，永不误触闸门。
    """
    eff_mode = resolve_consult_mode(kind, mode)
    txt = str(response_text or "")
    json_blocks = re.findall(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", txt, flags=re.IGNORECASE)
    parsed_obj: Optional[dict[str, Any]] = None
    for blk in reversed(json_blocks):
        try:
            obj = json.loads(blk)
        except Exception:
            continue
        if isinstance(obj, dict) and ("verdict" in obj or "blocking_issues" in obj or "minor_notes" in obj):
            parsed_obj = obj
            break
    if parsed_obj is None:
        stripped = txt.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            try:
                obj = json.loads(stripped)
                if isinstance(obj, dict) and ("verdict" in obj or "blocking_issues" in obj or "minor_notes" in obj):
                    parsed_obj = obj
            except Exception:
                parsed_obj = None

    blocking_issues: list[dict[str, str]] = []
    minor_notes: list[dict[str, str]] = []
    resolutions: list[dict[str, str]] = []
    summary = ""
    raw_verdict = ""
    structured = False
    downgraded_reason = ""

    malformed_gate_field = False
    if parsed_obj is not None:
        structured = True
        raw_verdict = str(parsed_obj.get("verdict") or "").strip().upper()
        summary = str(parsed_obj.get("summary") or "").strip()
        raw_bi = parsed_obj.get("blocking_issues")
        raw_ir = parsed_obj.get("issue_resolutions")
        if raw_bi is not None:
            if not isinstance(raw_bi, list):
                if str(raw_bi).strip():
                    malformed_gate_field = True
            elif any(
                (not isinstance(item, (dict, str)))
                or (isinstance(item, str) and not item.strip())
                or (isinstance(item, dict) and not str(item.get("description") or item.get("issue") or item.get("message") or "").strip())
                for item in raw_bi
            ):
                malformed_gate_field = True
        if raw_ir is not None:
            if not isinstance(raw_ir, list):
                if str(raw_ir).strip():
                    malformed_gate_field = True
            elif any(
                (not isinstance(item, dict))
                or isinstance(item.get("id"), bool)
                or (not isinstance(item.get("id"), str))
                or (not item.get("id", "").strip())
                or (item.get("status") is not None and str(item.get("status")).strip().upper() not in ("FIXED", "STILL_OPEN"))
                for item in raw_ir
            ):
                malformed_gate_field = True
        blocking_issues = _normalize_blocking_issues(raw_bi)
        minor_notes = _normalize_minor_notes(parsed_obj.get("minor_notes"))
        resolutions = _normalize_resolutions(raw_ir)
    else:
        raw_verdict = infer_advisory_verdict(kind, txt)

    canonical = normalize_verdict(raw_verdict)
    if eff_mode == "DISCUSSION":
        if canonical not in ("DISCUSSION_NOTE", "REVISE", "REJECT_FATAL", "APPROVE"):
            canonical = "DISCUSSION_NOTE"
        if not parsed_obj and raw_verdict == "ADVISORY_CONCERNS" and str(kind).upper() in ("IDEA_DISCUSSION", "SURVEY_SEARCH_PLAN", "PERF_STRATEGY", "CUSTOM"):
            canonical = "DISCUSSION_NOTE"
        return {
            "verdict": canonical,
            "raw_verdict": raw_verdict or canonical,
            "summary": summary or _summarize_response(txt),
            "blocking_issues": blocking_issues,
            "minor_notes": minor_notes,
            "issue_resolutions": resolutions,
            "structured_json": structured,
            "downgraded_reason": "",
        }

    # GATE_REVIEW: fail-closed to REVISE on unknown verdict
    if canonical not in ("APPROVE", "REVISE", "REJECT_FATAL"):
        canonical = "REVISE"
        downgraded_reason = f"未识别闸门裁定 {raw_verdict!r}，安全降级为 REVISE"

    # Carry forward ANY previous open blocker that was not explicitly marked FIXED (prevents silent drop in R2+!)
    prev_list = [b for b in (previous_open_issues or []) if isinstance(b, dict) and str(b.get("id") or "").strip()]
    fixed_ids = {r["id"] for r in resolutions if r["status"] == "FIXED"} | {b["id"] for b in blocking_issues if b["status"] == "FIXED"}
    seen_bids = {b["id"] for b in blocking_issues if b["id"]}
    unaddressed_prev: list[str] = []
    for old_bi in prev_list:
        oid = str(old_bi.get("id") or "").strip()
        if oid and oid not in fixed_ids:
            unaddressed_prev.append(oid)
            if oid not in seen_bids:
                blocking_issues.append({
                    "id": oid,
                    "severity": str(old_bi.get("severity") or "BLOCKER").strip().upper(),
                    "location": str(old_bi.get("location") or "").strip(),
                    "description": str(old_bi.get("description") or "").strip(),
                    "fix_criteria": str(old_bi.get("fix_criteria") or "").strip(),
                    "status": "STILL_OPEN",
                })
                seen_bids.add(oid)

    # Anti-rubber-stamp: APPROVE cannot coexist with OPEN / STILL_OPEN / unaddressed prior blockers or malformed non-list fields!
    open_blockers = [b["id"] for b in blocking_issues if b["status"] != "FIXED"]
    still_open_res = [r["id"] for r in resolutions if r["status"] != "FIXED"]
    if canonical == "APPROVE" and malformed_gate_field:
        canonical = "REVISE"
        downgraded_reason = "声明 APPROVE 但 blocking_issues / issue_resolutions 非合法列表，安全降级为 REVISE！"
    elif canonical == "APPROVE" and (open_blockers or still_open_res or unaddressed_prev):
        canonical = "REVISE"
        ids = sorted(set(open_blockers + still_open_res + unaddressed_prev))
        downgraded_reason = f"声明 APPROVE 但仍存在未闭环或漏核销的历史 blocker {ids}，强制降级为 REVISE！"

    return {
        "verdict": canonical,
        "raw_verdict": raw_verdict or canonical,
        "summary": summary or _summarize_response(txt),
        "blocking_issues": blocking_issues,
        "minor_notes": minor_notes,
        "issue_resolutions": resolutions,
        "structured_json": structured,
        "downgraded_reason": downgraded_reason,
    }


def _summarize_response(text: str, max_chars: int = 180) -> str:
    for line in str(text or "").splitlines():
        s = line.strip().lstrip("#*- ").strip()
        if not s or s.upper().startswith("VERDICT:") or s.startswith("```"):
            continue
        return s[:max_chars]
    return str(text or "").strip()[:max_chars]


def _validate_safe_arg(name: str, val: str) -> str:
    s = str(val or "").strip()
    if not s or s.startswith("-") or ".." in s or not _SAFE_TOKEN_RE.match(s):
        raise ValueError(f"INVALID_{name}: 参数 {name}={val!r} 含非法字符或以 '-' 开头！")
    if name == "SESSION_ID" and ("/" in s or "\\" in s):
        raise ValueError(f"INVALID_{name}: SESSION_ID 不得含路径分隔符：{val!r}")
    return s


def build_codex_command(
    *,
    codex_bin: str,
    model: str,
    effort: str,
    workdir: Path,
    output_file: Path,
    resume_session_id: str = "",
    enable_web_search: bool = DEFAULT_ENABLE_WEB_SEARCH,
) -> list[str]:
    safe_model = _validate_safe_arg("MODEL", model)
    safe_effort = str(effort or "").strip().lower()
    if safe_effort not in ALLOWED_EFFORTS:
        raise ValueError(f"INVALID_EFFORT: 非法思考强度 {effort!r}，允许 {ALLOWED_EFFORTS}")
    if not isinstance(enable_web_search, bool):
        raise ValueError(f"INVALID_WEB_SEARCH_FLAG: enable_web_search 必须为布尔值（当前 {enable_web_search!r}）！")
    prefix = [codex_bin, "--search"] if enable_web_search else [codex_bin]
    if resume_session_id:
        safe_sid = _validate_safe_arg("SESSION_ID", resume_session_id)
        # 注意：`codex --search exec resume` 中 `--search` 必须位于 `exec` 之前，且 resume 不接受 -s / --color / -C
        return [
            *prefix, "exec", "resume",
            "-m", safe_model,
            "-c", f"model_reasoning_effort={safe_effort}",
            "--skip-git-repo-check",
            "--json",
            "-o", str(output_file),
            safe_sid,
            "-",
        ]
    return [
        *prefix, "exec",
        "-m", safe_model,
        "-c", f"model_reasoning_effort={safe_effort}",
        "-s", "read-only",
        "--skip-git-repo-check",
        "--color", "never",
        "--json",
        "-o", str(output_file),
        "-C", str(workdir),
        "-",
    ]


def run_codex_consultation(
    *,
    kind: str,
    title: str,
    question: str,
    mode: str = "",
    experiment_id: str = "",
    review_round: int = 1,
    previous_open_issues: Optional[list[dict[str, Any]]] = None,
    changed_files: Optional[list[str]] = None,
    workdir: str | Path = ".",
    attached_files: Optional[list[str]] = None,
    extra_context: str = "",
    requested_by: str = "唯一科研主管",
    model: str = DEFAULT_CODEX_MODEL,
    effort: str = DEFAULT_CODEX_EFFORT,
    resume_session_id: str = "",
    enable_web_search: bool = DEFAULT_ENABLE_WEB_SEARCH,
    timeout_sec: int = 600,
    codex_bin: str = "",
    save_dir: Optional[str | Path] = None,
    runner: Optional[Callable[..., subprocess.CompletedProcess[str]]] = None,
) -> dict[str, Any]:
    """
    执行一次只读 Codex 外援专家调用（默认 `gpt-6.3-astra` + `max` 思考强度），
    计算附件 SHA-256 指纹、解析结构化 JSON 裁定并原子落盘 `.md` + `.json`。
    """
    clean_kind = str(kind or "").strip().upper()
    if clean_kind not in ALLOWED_CONSULT_KINDS:
        raise ValueError(f"INVALID_CONSULT_KIND: 非法会诊类型 {kind!r}，允许 {ALLOWED_CONSULT_KINDS}")
    eff_mode = resolve_consult_mode(clean_kind, mode)
    clean_title = str(title or "").strip()
    clean_q = str(question or "").strip()
    if not clean_title:
        raise ValueError("INVALID_CONSULT_TITLE: 会诊标题不能为空！")
    if not clean_q:
        raise ValueError("INVALID_CONSULT_QUESTION: 会诊问题不能为空！")
    if isinstance(timeout_sec, bool) or timeout_sec is None:
        raise ValueError(f"INVALID_TIMEOUT: timeout_sec 必须为正整数（当前 {timeout_sec!r}）！")
    try:
        clean_timeout = int(timeout_sec)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"INVALID_TIMEOUT: timeout_sec 必须为正整数（当前 {timeout_sec!r}）！") from exc
    if clean_timeout <= 0:
        raise ValueError(f"INVALID_TIMEOUT: timeout_sec 必须大于 0（当前 {timeout_sec!r}）！")

    if not isinstance(enable_web_search, bool):
        raise ValueError(f"INVALID_WEB_SEARCH_FLAG: enable_web_search 必须为布尔值（当前 {enable_web_search!r}）！")
    wd = Path(workdir).resolve()
    if not wd.is_dir():
        raise ValueError(f"INVALID_WORKDIR: 工作目录不存在：{wd}")

    if isinstance(attached_files, (str, bytes)):
        raise ValueError("INVALID_ATTACHED_FILES: attached_files 必须为路径列表而非裸字符串！")
    clean_round = _safe_round(review_round)
    clean_files = [str(f).strip() for f in (attached_files or []) if str(f or "").strip()]
    file_hashes = compute_file_hashes(clean_files, base_dir=wd)
    prompt, skipped_files = build_expert_prompt(
        kind=clean_kind,
        mode=eff_mode,
        title=clean_title,
        question=clean_q,
        attached_files=clean_files,
        extra_context=extra_context,
        workdir=wd,
        review_round=clean_round,
        previous_open_issues=previous_open_issues,
        changed_files=changed_files,
        enable_web_search=enable_web_search,
    )
    resolved_bin = codex_bin if (codex_bin and runner is not None) else find_codex_binary(codex_bin)
    consult_id = _mk_consult_id()
    t0 = time.monotonic()

    status = "COMPLETED"
    verdict = "ERROR"
    raw_verdict = "ERROR"
    response_text = ""
    session_id = str(resume_session_id or "").strip()
    usage: dict[str, int] = {}
    error_msg = ""
    blocking_issues: list[dict[str, str]] = []
    minor_notes: list[dict[str, str]] = []
    issue_resolutions: list[dict[str, str]] = []
    structured_json = False
    downgraded_reason = ""
    summary = ""

    with tempfile.TemporaryDirectory() as td:
        last_msg_path = Path(td) / "last_message.txt"
        cmd = build_codex_command(
            codex_bin=resolved_bin,
            model=model,
            effort=effort,
            workdir=wd,
            output_file=last_msg_path,
            resume_session_id=session_id,
            enable_web_search=enable_web_search,
        )
        live_log_path = (Path(save_dir) / f"{consult_id}_live.log") if save_dir is not None else None
        try:
            if runner is not None:
                proc = runner(
                    cmd,
                    input=prompt,
                    cwd=str(wd),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=clean_timeout,
                    shell=False,
                )
            else:
                proc = _run_codex_streaming(
                    cmd,
                    prompt=prompt,
                    cwd=str(wd),
                    timeout=clean_timeout,
                    live_log_path=live_log_path,
                    stream_to_stdout=True,
                )
            parsed = parse_codex_jsonl(proc.stdout or "")
            if parsed["session_id"]:
                session_id = parsed["session_id"]
            usage = parsed["usage"]
            file_msg = last_msg_path.read_text(encoding="utf-8", errors="replace").strip() if last_msg_path.is_file() else ""
            response_text = file_msg or parsed["text"]
            if proc.returncode != 0 or parsed.get("turn_failed"):
                status = "FAILED"
                verdict = "ERROR"
                raw_verdict = "ERROR"
                err_tail = "; ".join(parsed["errors"]) or (proc.stderr or "").strip()[:400]
                prefix = f"CODEX_EXIT_{proc.returncode}" if proc.returncode != 0 else "CODEX_TURN_FAILED"
                error_msg = f"{prefix}: {err_tail}"
                summary = error_msg
            elif not response_text:
                status = "FAILED"
                verdict = "ERROR"
                raw_verdict = "ERROR"
                err_extra = f" ({'; '.join(parsed['errors'])})" if parsed["errors"] else ""
                error_msg = f"CODEX_EMPTY_RESPONSE: Codex 未返回有效回复正文{err_extra}"
                summary = error_msg
            else:
                sr = parse_structured_review(
                    clean_kind,
                    eff_mode,
                    response_text,
                    previous_open_issues=previous_open_issues if eff_mode == "GATE_REVIEW" else None,
                )
                verdict = sr["verdict"]
                raw_verdict = sr["raw_verdict"]
                summary = sr["summary"]
                blocking_issues = sr["blocking_issues"]
                minor_notes = sr["minor_notes"]
                issue_resolutions = sr["issue_resolutions"]
                structured_json = sr["structured_json"]
                downgraded_reason = sr["downgraded_reason"]
        except subprocess.TimeoutExpired:
            status = "TIMEOUT"
            verdict = "ERROR"
            raw_verdict = "ERROR"
            error_msg = f"CODEX_TIMEOUT: 超过 {clean_timeout} 秒未完成"
            summary = error_msg
        except (OSError, subprocess.SubprocessError) as exc:
            status = "FAILED"
            verdict = "ERROR"
            raw_verdict = "ERROR"
            error_msg = f"CODEX_EXEC_ERROR: {type(exc).__name__}: {exc}"
            summary = error_msg

    duration_sec = round(time.monotonic() - t0, 2)
    is_gate = eff_mode == "GATE_REVIEW"
    approved = bool(is_gate and status == "COMPLETED" and verdict == "APPROVE")

    record: dict[str, Any] = {
        "consult_id": consult_id,
        "provider": "codex_cli",
        "expert_label": f"外援专家·Codex ({model} / {effort})",
        "model": str(model).strip(),
        "effort": str(effort).strip().lower(),
        "sandbox": "read-only",
        "web_search_enabled": enable_web_search,
        "mode": eff_mode,
        "advisory_only": not is_gate,
        "gate_enforced": is_gate,
        "lifecycle_exempt": True,
        "approved": approved,
        "kind": clean_kind,
        "experiment_id": str(experiment_id or "").strip(),
        "review_round": clean_round,
        "title": clean_title,
        "requested_by": str(requested_by or "唯一科研主管"),
        "workdir": str(wd),
        "attached_files": clean_files,
        "file_hashes": file_hashes,
        "skipped_files": skipped_files,
        "changed_files": list(changed_files or []),
        "prompt": clean_q,
        "full_prompt_bytes": len(prompt.encode("utf-8")),
        "resume_from_session_id": str(resume_session_id or "").strip(),
        "session_id": session_id,
        "status": status,
        "verdict": verdict,
        "raw_verdict": raw_verdict,
        "structured_json": structured_json,
        "downgraded_reason": downgraded_reason,
        "blocking_issues": blocking_issues,
        "minor_notes": minor_notes,
        "issue_resolutions": issue_resolutions,
        "summary": summary,
        "response_body": response_text,
        "error": error_msg,
        "usage": usage,
        "duration_sec": duration_sec,
        "created_at": _now_ts(),
        "report_md_path": "",
        "report_json_path": "",
    }

    if save_dir is not None:
        out_dir = Path(save_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        md_p = out_dir / f"{consult_id}_{eff_mode}_{clean_kind}.md"
        js_p = out_dir / f"{consult_id}_{eff_mode}_{clean_kind}.json"
        md_lines = [
            f"# [{consult_id}] 外援专家{'正式审稿' if is_gate else '自由讨论'}：{clean_title}",
            "",
            f"- **模式 / 类型**：`{eff_mode}` / `{clean_kind}`（只读沙箱 · {'实时联网 web_search' if enable_web_search else '离线'} · 免生命周期换代）",
            f"- **轮次 / 实验组**：`R{record['review_round']}` / `{record['experiment_id'] or 'STAGE'}`",
            f"- **模型 / 思考强度**：`{record['model']}` / `{record['effort']}`",
            f"- **裁定 / 状态**：`{verdict}`（原始 `{raw_verdict}`，状态 `{status}`，耗时 `{duration_sec}s`）",
            f"- **Codex Session ID**：`{session_id or 'N/A'}`",
            f"- **发起方**：{record['requested_by']}",
            f"- **工作目录**：`{wd}`",
            f"- **指纹绑定文件（{len(file_hashes)} 份）**：{', '.join(f'{k}={v[:12]}' for k, v in file_hashes.items()) if file_hashes else '无'}",
            f"- **时间**：{record['created_at']}",
        ]
        if downgraded_reason:
            md_lines.append(f"- **安全降级说明**：{downgraded_reason}")
        if blocking_issues:
            md_lines.extend(["", "## 必改阻塞问题（blocking_issues）"])
            for bi in blocking_issues:
                md_lines.append(f"- **[{bi['id']} · {bi['status']}]** `{bi['location']}` {bi['description']}（验收：{bi['fix_criteria']}）")
        if minor_notes:
            md_lines.extend(["", "## 非阻塞建议（minor_notes）"])
            for mn in minor_notes:
                md_lines.append(f"- **[{mn['id']}]** `{mn['location']}` {mn['note']}")
        md_lines.extend([
            "",
            "## 提问内容",
            clean_q,
            "",
            "## 外援专家回复",
            response_text if response_text else f"（调用未完成：{error_msg}）",
            "",
        ])
        _atomic_write_text(md_p, "\n".join(md_lines))
        record["report_md_path"] = str(md_p)
        record["report_json_path"] = str(js_p)
        _atomic_write_text(js_p, json.dumps(record, ensure_ascii=False, indent=2))

    return record


def main() -> int:
    parser = argparse.ArgumentParser(description="Consult local Codex CLI (gpt-6.3-astra / max) as a read-only external expert.")
    parser.add_argument("--kind", default="IDEA_DISCUSSION", choices=ALLOWED_CONSULT_KINDS)
    parser.add_argument("--mode", default="", choices=("", *ALLOWED_CONSULT_MODES))
    parser.add_argument("--exp-id", default="")
    parser.add_argument("--title", required=True)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--workdir", default=".")
    parser.add_argument("--files", nargs="*", default=[])
    parser.add_argument("--extra-context", default="")
    parser.add_argument("--model", default=DEFAULT_CODEX_MODEL)
    parser.add_argument("--effort", default=DEFAULT_CODEX_EFFORT, choices=ALLOWED_EFFORTS)
    parser.add_argument("--resume", default="", help="Optional Codex thread/session UUID for multi-turn follow-up")
    parser.add_argument("--no-web-search", action="store_true", help="Disable Codex live web search (--search)")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--save-dir", default="")
    args = parser.parse_args()

    rec = run_codex_consultation(
        kind=args.kind,
        mode=args.mode,
        experiment_id=args.exp_id,
        title=args.title,
        question=args.prompt,
        workdir=args.workdir,
        attached_files=args.files,
        extra_context=args.extra_context,
        model=args.model,
        effort=args.effort,
        resume_session_id=args.resume,
        enable_web_search=not args.no_web_search,
        timeout_sec=args.timeout,
        save_dir=args.save_dir or None,
    )
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    return 0 if rec["status"] == "COMPLETED" else 1


if __name__ == "__main__":
    sys.exit(main())
