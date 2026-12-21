#!/usr/bin/env python3
"""
心泉科研生态系统 — 一键同步脚本（任意新/旧 Antigravity 会话安全同步最新版代码与前端资产）。
绝不触碰目标工作区的 runtime_state/（保留全部已落盘论文 PDF、在岗子会话与检查点快照）。
"""
from __future__ import annotations

import argparse
import hashlib
import os
import pathlib
import re
import shutil

CORE_FILES = [
    "models.py",
    "paper_fetcher.py",
    "handoff_auditor.py",
    "external_expert.py",
    "live_runtime.py",
    "assets/dashboard_shell.html",
    "assets/dashboard_graph.js",
    "assets/dashboard_tabs.js",
    "assets/dashboard_interaction.js",
    "references/subagent_specs.json",
]
EXTRA_SYNC_FILES = [
    "scripts/run_external_slot_async.py",
    "scripts/live_context_watcher.py",
]


def sha256_prefix(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12]


def verify_source_against_skill_md(repo_root: pathlib.Path) -> None:
    skill_md = repo_root / "SKILL.md"
    if not skill_md.is_file():
        raise RuntimeError(f"SKILL_MANIFEST_MISSING: 未找到 {skill_md}，拒绝跳过源文件完整性预检！")
    rows = re.findall(
        r"\|\s*`([^`]+)`\s*\|[^|]+\|\s*(\d+)\s*\|\s*`([0-9a-f]{12})`\s*\|",
        skill_md.read_text(encoding="utf-8"),
    )
    manifest: dict[str, tuple[int, str]] = {}
    for rel, sz, sha in rows:
        if rel in manifest:
            raise RuntimeError(f"SKILL_MANIFEST_DUPLICATE: SKILL.md 中 {rel} 存在重复校验行！")
        manifest[rel] = (int(sz), sha)
    missing = [rel for rel in CORE_FILES if rel not in manifest]
    if missing:
        raise RuntimeError(
            f"SKILL_MANIFEST_INCOMPLETE: SKILL.md 缺少核心文件校验项 {missing}！"
        )
    for rel in CORE_FILES:
        src = repo_root / rel
        exp_sz, exp_sha = manifest[rel]
        raw = src.read_bytes()
        act_sha = hashlib.sha256(raw).hexdigest()[:12]
        if len(raw) != exp_sz or act_sha != exp_sha:
            raise RuntimeError(
                f"SKILL_MANIFEST_MISMATCH: {rel} 源文件 ({len(raw)} B, {act_sha}) 与 SKILL.md 声明 ({exp_sz} B, {exp_sha}) 不一致！"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync Xinquan Research Ecosystem framework files into a workspace.")
    parser.add_argument(
        "--target",
        default="/home/antigravity/xinquan_research_ecosystem",
        help="Target workspace runtime directory (default: /home/antigravity/xinquan_research_ecosystem)",
    )
    parser.add_argument(
        "--skip-manifest-check",
        action="store_true",
        help="Skip verifying source files against SKILL.md SHA-256 table before syncing",
    )
    args = parser.parse_args()

    repo_root = pathlib.Path(__file__).resolve().parent.parent
    if not args.skip_manifest_check:
        verify_source_against_skill_md(repo_root)

    target_root = pathlib.Path(args.target).resolve()
    (target_root / "assets").mkdir(parents=True, exist_ok=True)
    (target_root / "references").mkdir(parents=True, exist_ok=True)
    (target_root / "scripts").mkdir(parents=True, exist_ok=True)

    sync_list = list(CORE_FILES) + [rel for rel in EXTRA_SYNC_FILES if (repo_root / rel).is_file()]
    for rel in sync_list:
        src = repo_root / rel
        dst = target_root / rel
        tmp = dst.with_name(f".{dst.name}.{os.getpid()}.{os.urandom(4).hex()}.tmp")
        try:
            shutil.copy2(src, tmp)
            os.replace(tmp, dst)
        except Exception:
            if tmp.exists():
                try:
                    tmp.unlink()
                except Exception:
                    pass
            raise
        if hashlib.sha256(src.read_bytes()).hexdigest() != hashlib.sha256(dst.read_bytes()).hexdigest():
            raise RuntimeError(f"SYNC_HASH_MISMATCH: {rel} 同步后 SHA-256 校验失败！")
        print(f"[SYNCED] {rel:34s} {dst.stat().st_size:6d} B  sha256={sha256_prefix(dst)}")

    print(f"\nSYNC_COMPLETE -> {target_root} (runtime_state/ untouched)")


if __name__ == "__main__":
    main()
