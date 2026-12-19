#!/usr/bin/env python3
"""
心泉科研生态系统 — 一键同步脚本（任意新/旧 Antigravity 会话安全同步最新版代码与前端资产）。
绝不触碰目标工作区的 runtime_state/（保留全部已落盘论文 PDF、在岗子会话与检查点快照）。
"""
from __future__ import annotations

import argparse
import hashlib
import pathlib
import shutil

CORE_FILES = [
    "models.py",
    "paper_fetcher.py",
    "handoff_auditor.py",
    "live_runtime.py",
    "assets/dashboard_shell.html",
    "assets/dashboard_graph.js",
    "assets/dashboard_tabs.js",
    "assets/dashboard_interaction.js",
    "references/subagent_specs.json",
]


def sha256_prefix(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12]


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync Xinquan Research Ecosystem framework files into a workspace.")
    parser.add_argument(
        "--target",
        default="/home/antigravity/xinquan_research_ecosystem",
        help="Target workspace runtime directory (default: /home/antigravity/xinquan_research_ecosystem)",
    )
    args = parser.parse_args()

    repo_root = pathlib.Path(__file__).resolve().parent.parent
    target_root = pathlib.Path(args.target).resolve()
    (target_root / "assets").mkdir(parents=True, exist_ok=True)
    (target_root / "references").mkdir(parents=True, exist_ok=True)

    for rel in CORE_FILES:
        src = repo_root / rel
        dst = target_root / rel
        shutil.copy2(src, dst)
        assert sha256_prefix(src) == sha256_prefix(dst)
        print(f"[SYNCED] {rel:34s} {dst.stat().st_size:6d} B  sha256={sha256_prefix(dst)}")

    print(f"\nSYNC_COMPLETE -> {target_root} (runtime_state/ untouched)")


if __name__ == "__main__":
    main()
