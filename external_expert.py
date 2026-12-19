#!/usr/bin/env python3
"""
心泉科研生态系统 — 外援专家（本地 Codex CLI · gpt-6.3-astra / max）只读独立审稿闸门引擎。

核心定位：
1. 独立外援专家节点（实验方案审核 / 代码审核 / 实验参数配置审核 / Idea 讨论 / 自定义会诊），**不参与 70% 生命周期换代、退场或阶段回退回收**；
2. 强制 `-s read-only` 只读沙箱与 `shell=False` 列表参数调用，绝不篡改工作区；与内部 15 角色审查官并列组成**双独立放行闸门**（未获 `ADVISORY_PASS` 认可前阻断阶段推进，须按意见整改重审！）；
3. 零硬编码本机用户名：按 `explicit > XINQUAN_CODEX_BIN > PATH > ~/.codex/config.toml(CODEX_CLI_PATH) > 本地 Codex App 安装目录` 自动探测 `codex`；
4. 支持多轮续聊（`resume_session_id` 走 `codex exec resume`），并将完整会诊报告原子落盘为 `.md` + `.json`。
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
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

DEFAULT_CODEX_MODEL = "gpt-6.3-astra"
DEFAULT_CODEX_EFFORT = "max"
ALLOWED_CONSULT_KINDS = ("PLAN_REVIEW", "CODE_REVIEW", "CONFIG_REVIEW", "IDEA_DISCUSSION", "CUSTOM")
ALLOWED_EFFORTS = ("low", "medium", "high", "xhigh", "max", "ultra", "persistent")
ALLOWED_EXPERT_VERDICTS = ("ADVISORY_PASS", "ADVISORY_CONCERNS", "ADVISORY_BLOCKER", "DISCUSSION_NOTE", "ERROR")
_SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9._:/-]+$")
_SECRET_NAME_RE = re.compile(
    r"(?:^|/)(?:\.env(?:\..*)?|auth\.json|credentials\.json|id_rsa|id_ed25519|.*\.(?:pem|key|pfx|p12)|\.git/.*)$",
    re.IGNORECASE,
)
_MAX_FILE_BYTES = 180_000
_MAX_TOTAL_ATTACH_BYTES = 360_000

_KIND_GUIDANCE = {
    "PLAN_REVIEW": (
        "你是独立顶会级实验方案审稿外援（只读审核，严禁修改任何文件；你的裁定直接决定是否放行下一阶段）。请重点核查：\n"
        "1. 假设与实验矩阵是否严格单变量、是否存在稻草人基线或超参预算不公平；\n"
        "2. VRAM / FLOPs / MFU / 卡时 / 磁盘预算与快验止损里程碑（Kill Criteria）是否自洽可证伪；\n"
        "3. 多 seed 统计功效、评测口径与潜在泄漏隐患。\n"
        "请在文末独立一行严格输出裁定：VERDICT: ADVISORY_PASS（认可放行）或 VERDICT: ADVISORY_CONCERNS（须修改重审）或 VERDICT: ADVISORY_BLOCKER（致命打回）。"
    ),
    "CODE_REVIEW": (
        "你是独立顶会级科研代码审稿外援（只读审核，严禁修改任何文件；你的裁定直接决定是否放行下一阶段）。请重点核查：\n"
        "1. 数学公式/算法实现一致性、数值稳定性（FP16/BF16 溢出、除零、缩放地板、NaN 风险）；\n"
        "2. 训练/评测隔离、RNG 种子可控性、数据泄漏、边界条件与静默默认值回退；\n"
        "3. 性能瓶颈、内存泄漏与可复现性缺陷（每条发现尽量附 `path:line` 与复现/修复建议）。\n"
        "请在文末独立一行严格输出裁定：VERDICT: ADVISORY_PASS（认可放行）或 VERDICT: ADVISORY_CONCERNS（须修改重审）或 VERDICT: ADVISORY_BLOCKER（致命打回）。"
    ),
    "CONFIG_REVIEW": (
        "你是独立实验参数配置审稿外援（只读审核，严禁修改任何文件；你的裁定直接决定是否放行下一阶段）。请重点核查：\n"
        "1. 学习率/批大小/warmup/权重衰减/精度/梯度裁剪/步数/token 预算是否匹配底座规模与论文口径；\n"
        "2. 对照组与实验组配置 diff 是否存在隐性不公平、调度混杂或漏改参数；\n"
        "3. 硬件拓扑、并发度、检查点频率与评测脚本配置风险。\n"
        "请在文末独立一行严格输出裁定：VERDICT: ADVISORY_PASS（认可放行）或 VERDICT: ADVISORY_CONCERNS（须修改重审）或 VERDICT: ADVISORY_BLOCKER（致命打回）。"
    ),
    "IDEA_DISCUSSION": (
        "你是独立顶会级科研合作讨论外援（只读顾问，严禁修改任何文件）。请：\n"
        "1. 直击核心创新点与最致命反例/撞车风险，不阿谀奉承、不使用模糊吹捧词；\n"
        "2. 提出可证伪的最小验证实验与清晰的 Kill Criteria；\n"
        "3. 若思路存在根本缺陷，直接指出并给出可行的重构方向。\n"
        "请在文末独立一行输出：若为自由讨论写 VERDICT: DISCUSSION_NOTE；若为阶段放行评审则写 VERDICT: ADVISORY_PASS（认可放行）/ VERDICT: ADVISORY_CONCERNS（须修改重审）/ VERDICT: ADVISORY_BLOCKER（致命打回）。"
    ),
    "CUSTOM": (
        "你是独立科研顾问外援（只读模式，严禁修改任何文件）。请严谨、直接、基于证据回答下列问题，避免模糊措辞。\n"
        "请在文末独立一行输出：VERDICT: DISCUSSION_NOTE（若为阶段放行审核必须输出 ADVISORY_PASS / ADVISORY_CONCERNS / ADVISORY_BLOCKER）。"
    ),
}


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


def _load_safe_attachment_excerpts(attached_files: list[str], base_dir: Optional[Path] = None) -> tuple[list[str], list[str]]:
    blocks: list[str] = []
    skipped: list[str] = []
    total_used = 0
    for raw_fp in attached_files:
        fp_str = str(raw_fp or "").strip()
        if not fp_str:
            continue
        p = Path(fp_str)
        if not p.is_absolute() and base_dir is not None:
            p = (base_dir / p).resolve()
        norm_posix = str(p).replace("\\", "/")
        if _SECRET_NAME_RE.search(norm_posix):
            skipped.append(f"{fp_str} (敏感凭据文件已自动拦截)")
            continue
        if not p.is_file():
            skipped.append(f"{fp_str} (文件不存在)")
            continue
        if total_used >= _MAX_TOTAL_ATTACH_BYTES:
            skipped.append(f"{fp_str} (超出总附件上限 {_MAX_TOTAL_ATTACH_BYTES} B)")
            continue
        try:
            raw = p.read_bytes()
        except Exception as exc:
            skipped.append(f"{fp_str} (读取失败: {exc})")
            continue
        if b"\x00" in raw[:2048]:
            skipped.append(f"{fp_str} (二进制文件未内联，请在只读沙箱中按需检查)")
            continue
        limit = min(_MAX_FILE_BYTES, _MAX_TOTAL_ATTACH_BYTES - total_used)
        truncated = len(raw) > limit
        txt = raw[:limit].decode("utf-8", errors="replace")
        total_used += min(len(raw), limit)
        note = " [已截断]" if truncated else ""
        blocks.append(f"### 附件：{p}{note}\n```\n{txt}\n```")
    return blocks, skipped


def build_expert_prompt(
    *,
    kind: str,
    title: str,
    question: str,
    attached_files: Optional[list[str]] = None,
    extra_context: str = "",
    workdir: Optional[Path] = None,
) -> tuple[str, list[str]]:
    clean_kind = str(kind or "CUSTOM").strip().upper()
    if clean_kind not in ALLOWED_CONSULT_KINDS:
        raise ValueError(f"INVALID_CONSULT_KIND: 非法会诊类型 {kind!r}，允许 {ALLOWED_CONSULT_KINDS}")
    blocks, skipped = _load_safe_attachment_excerpts(list(attached_files or []), base_dir=workdir)
    parts = [
        f"# 外援专家会诊单：{clean_kind} — {title.strip()}",
        _KIND_GUIDANCE[clean_kind],
        "## 待审核 / 讨论问题",
        question.strip(),
    ]
    if str(extra_context or "").strip():
        parts.extend(["## 补充背景 / 实验口径", str(extra_context).strip()])
    if blocks:
        parts.extend(["## 已内联参考材料（仅只读核阅）", *blocks])
    if skipped:
        parts.append("## 跳过的附件\n" + "\n".join(f"- {s}" for s in skipped))
    parts.append("请用简洁、严谨、可直接落地的中文输出（代码路径与标识保持原文）。")
    return "\n\n".join(parts), skipped


def parse_codex_jsonl(stdout: str) -> dict[str, Any]:
    """解析 Codex CLI `--json` 输出事件流（兼容 thread.started / item.completed / turn.completed / error）。"""
    session_id = ""
    final_text = ""
    last_agent_msg = ""
    usage: dict[str, int] = {}
    errors: list[str] = []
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
            msg = ev.get("message") or (ev.get("error", {}).get("message") if isinstance(ev.get("error"), dict) else "")
            if msg:
                errors.append(str(msg))
    return {
        "session_id": session_id,
        "text": (final_text or last_agent_msg).strip(),
        "usage": usage,
        "errors": errors,
    }


def infer_advisory_verdict(kind: str, response_text: str) -> str:
    txt = str(response_text or "")
    matches = re.findall(
        r"(?im)^\s*(?:\*\*|`)?VERDICT\s*[:：]\s*(ADVISORY_PASS|ADVISORY_CONCERNS|ADVISORY_BLOCKER|DISCUSSION_NOTE)(?:\*\*|`)?\s*$",
        txt,
    )
    if matches:
        return matches[-1].upper()
    if str(kind or "").upper() in ("IDEA_DISCUSSION", "CUSTOM"):
        return "DISCUSSION_NOTE"
    return "ADVISORY_CONCERNS"


def _summarize_response(text: str, max_chars: int = 180) -> str:
    for line in str(text or "").splitlines():
        s = line.strip().lstrip("#*- ").strip()
        if not s or s.upper().startswith("VERDICT:"):
            continue
        return s[:max_chars]
    return str(text or "").strip()[:max_chars]


def _validate_safe_arg(name: str, val: str) -> str:
    s = str(val or "").strip()
    if not s or s.startswith("-") or not _SAFE_TOKEN_RE.match(s):
        raise ValueError(f"INVALID_{name}: 参数 {name}={val!r} 含非法字符或以 '-' 开头！")
    return s


def build_codex_command(
    *,
    codex_bin: str,
    model: str,
    effort: str,
    workdir: Path,
    output_file: Path,
    resume_session_id: str = "",
) -> list[str]:
    safe_model = _validate_safe_arg("MODEL", model)
    safe_effort = str(effort or "").strip().lower()
    if safe_effort not in ALLOWED_EFFORTS:
        raise ValueError(f"INVALID_EFFORT: 非法思考强度 {effort!r}，允许 {ALLOWED_EFFORTS}")
    if resume_session_id:
        safe_sid = _validate_safe_arg("SESSION_ID", resume_session_id)
        # 注意：`codex exec resume` 不接受 -s / --color / -C，沙箱继承原只读会话，工作目录由 subprocess cwd 指定
        return [
            codex_bin, "exec", "resume",
            "-m", safe_model,
            "-c", f"model_reasoning_effort={safe_effort}",
            "--skip-git-repo-check",
            "--json",
            "-o", str(output_file),
            safe_sid,
            "-",
        ]
    return [
        codex_bin, "exec",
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
    workdir: str | Path = ".",
    attached_files: Optional[list[str]] = None,
    extra_context: str = "",
    requested_by: str = "唯一科研主管",
    model: str = DEFAULT_CODEX_MODEL,
    effort: str = DEFAULT_CODEX_EFFORT,
    resume_session_id: str = "",
    timeout_sec: int = 600,
    codex_bin: str = "",
    save_dir: Optional[str | Path] = None,
    runner: Optional[Callable[..., subprocess.CompletedProcess[str]]] = None,
) -> dict[str, Any]:
    """
    执行一次只读 Codex 外援专家会诊（默认 `gpt-6.3-astra` + `max` 思考强度），
    原子落盘 `.md` + `.json` 并返回结构化会诊记录。
    """
    clean_kind = str(kind or "").strip().upper()
    if clean_kind not in ALLOWED_CONSULT_KINDS:
        raise ValueError(f"INVALID_CONSULT_KIND: 非法会诊类型 {kind!r}，允许 {ALLOWED_CONSULT_KINDS}")
    clean_title = str(title or "").strip()
    clean_q = str(question or "").strip()
    if not clean_title:
        raise ValueError("INVALID_CONSULT_TITLE: 会诊标题不能为空！")
    if not clean_q:
        raise ValueError("INVALID_CONSULT_QUESTION: 会诊问题不能为空！")
    if isinstance(timeout_sec, bool) or int(timeout_sec or 0) <= 0:
        raise ValueError(f"INVALID_TIMEOUT: timeout_sec 必须大于 0（当前 {timeout_sec!r}）！")

    wd = Path(workdir).resolve()
    if not wd.is_dir():
        raise ValueError(f"INVALID_WORKDIR: 工作目录不存在：{wd}")

    prompt, skipped_files = build_expert_prompt(
        kind=clean_kind,
        title=clean_title,
        question=clean_q,
        attached_files=attached_files,
        extra_context=extra_context,
        workdir=wd,
    )
    resolved_bin = codex_bin if (codex_bin and runner is not None) else find_codex_binary(codex_bin)
    consult_id = _mk_consult_id()
    t0 = time.monotonic()

    status = "COMPLETED"
    verdict = "ERROR"
    response_text = ""
    session_id = str(resume_session_id or "").strip()
    usage: dict[str, int] = {}
    error_msg = ""

    with tempfile.TemporaryDirectory() as td:
        last_msg_path = Path(td) / "last_message.txt"
        cmd = build_codex_command(
            codex_bin=resolved_bin,
            model=model,
            effort=effort,
            workdir=wd,
            output_file=last_msg_path,
            resume_session_id=session_id,
        )
        run_fn = runner or subprocess.run
        try:
            proc = run_fn(
                cmd,
                input=prompt,
                cwd=str(wd),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=int(timeout_sec),
                shell=False,
            )
            parsed = parse_codex_jsonl(proc.stdout or "")
            if parsed["session_id"]:
                session_id = parsed["session_id"]
            usage = parsed["usage"]
            file_msg = last_msg_path.read_text(encoding="utf-8", errors="replace").strip() if last_msg_path.is_file() else ""
            response_text = file_msg or parsed["text"]
            if proc.returncode != 0:
                status = "FAILED"
                verdict = "ERROR"
                err_tail = "; ".join(parsed["errors"]) or (proc.stderr or "").strip()[:400]
                error_msg = f"CODEX_EXIT_{proc.returncode}: {err_tail}"
            elif not response_text:
                status = "FAILED"
                verdict = "ERROR"
                error_msg = "CODEX_EMPTY_RESPONSE: Codex 未返回有效回复正文"
            else:
                verdict = infer_advisory_verdict(clean_kind, response_text)
        except subprocess.TimeoutExpired:
            status = "TIMEOUT"
            verdict = "ERROR"
            error_msg = f"CODEX_TIMEOUT: 超过 {int(timeout_sec)} 秒未完成"

    duration_sec = round(time.monotonic() - t0, 2)
    clean_files = [str(f).strip() for f in (attached_files or []) if str(f or "").strip()]
    summary = error_msg if status != "COMPLETED" else _summarize_response(response_text)

    record: dict[str, Any] = {
        "consult_id": consult_id,
        "provider": "codex_cli",
        "expert_label": f"外援专家·Codex ({model} / {effort})",
        "model": str(model).strip(),
        "effort": str(effort).strip().lower(),
        "sandbox": "read-only",
        "advisory_only": False,
        "gate_enforced": True,
        "lifecycle_exempt": True,
        "approved": bool(status == "COMPLETED" and verdict == "ADVISORY_PASS"),
        "kind": clean_kind,
        "title": clean_title,
        "requested_by": str(requested_by or "唯一科研主管"),
        "workdir": str(wd),
        "attached_files": clean_files,
        "skipped_files": skipped_files,
        "prompt": clean_q,
        "full_prompt_bytes": len(prompt.encode("utf-8")),
        "resume_from_session_id": str(resume_session_id or "").strip(),
        "session_id": session_id,
        "status": status,
        "verdict": verdict,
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
        md_p = out_dir / f"{consult_id}_{clean_kind}.md"
        js_p = out_dir / f"{consult_id}_{clean_kind}.json"
        md_body = "\n".join([
            f"# [{consult_id}] 外援专家会诊：{clean_title}",
            "",
            f"- **类型**：`{clean_kind}`（只读沙箱 · 强制外援放行闸门 · 免生命周期换代）",
            f"- **模型 / 思考强度**：`{record['model']}` / `{record['effort']}`",
            f"- **裁定 / 结论**：`{verdict}`（状态 `{status}`，耗时 `{duration_sec}s`）",
            f"- **Codex Session ID**：`{session_id or 'N/A'}`",
            f"- **发起方**：{record['requested_by']}",
            f"- **工作目录**：`{wd}`",
            f"- **参考附件**：{', '.join(clean_files) if clean_files else '无'}",
            f"- **时间**：{record['created_at']}",
            "",
            "## 提问内容",
            clean_q,
            "",
            "## 外援专家回复",
            response_text if response_text else f"（调用未完成：{error_msg}）",
            "",
        ])
        _atomic_write_text(md_p, md_body)
        record["report_md_path"] = str(md_p)
        record["report_json_path"] = str(js_p)
        _atomic_write_text(js_p, json.dumps(record, ensure_ascii=False, indent=2))

    return record


def main() -> int:
    parser = argparse.ArgumentParser(description="Consult local Codex CLI (gpt-6.3-astra / max) as a read-only external expert.")
    parser.add_argument("--kind", default="IDEA_DISCUSSION", choices=ALLOWED_CONSULT_KINDS)
    parser.add_argument("--title", required=True)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--workdir", default=".")
    parser.add_argument("--files", nargs="*", default=[])
    parser.add_argument("--extra-context", default="")
    parser.add_argument("--model", default=DEFAULT_CODEX_MODEL)
    parser.add_argument("--effort", default=DEFAULT_CODEX_EFFORT, choices=ALLOWED_EFFORTS)
    parser.add_argument("--resume", default="", help="Optional Codex thread/session UUID for multi-turn follow-up")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--save-dir", default="")
    args = parser.parse_args()

    rec = run_codex_consultation(
        kind=args.kind,
        title=args.title,
        question=args.prompt,
        workdir=args.workdir,
        attached_files=args.files,
        extra_context=args.extra_context,
        model=args.model,
        effort=args.effort,
        resume_session_id=args.resume,
        timeout_sec=args.timeout,
        save_dir=args.save_dir or None,
    )
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    return 0 if rec["status"] == "COMPLETED" else 1


if __name__ == "__main__":
    sys.exit(main())
