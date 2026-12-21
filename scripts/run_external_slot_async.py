#!/usr/bin/env python3
"""
心泉科研生态系统 — 单槽外援 Codex 异步后台执行器（Stream-on-RedTeam-PASS）。

由主控通过 `run_command(..., WaitMsBeforeAsync=1500)` 非阻塞拉起：
1. 仅以 `record_to_state=False` 执行 Codex CLI（保留实时流式 stdout 与 `_live.log`）；
2. 完工后在跨进程文件锁 `state.json.lock` 下重新加载最新磁盘 `state.json`：
   - 有效裁定（GATE_REVIEW: APPROVE / REVISE / REJECT_FATAL；DISCUSSION: DISCUSSION_NOTE）
     -> `record_external_consult_result(fresh_state, rec, persist=True, run_token=...)` 原子合入并刷新大屏；
   - 网络/风控等 `ERROR`（无有效审稿裁定）
     -> 默认仅清理该槽 RUNNING 态，绝不把脏 ERROR 覆盖掉该槽先前的有效门控状态，
        错误详情落盘 `.err.log` 并返回非零退出码（2）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any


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
            except OSError:
                pass
        raise


def _load_live_runtime(base_dir: Path | None) -> Any:
    candidates = []
    if base_dir is not None:
        candidates.append(base_dir)
    candidates.append(Path(__file__).resolve().parent.parent)
    for cand in candidates:
        if (cand / "live_runtime.py").is_file() and str(cand) not in sys.path:
            sys.path.insert(0, str(cand))
    import live_runtime as lr  # noqa: E402

    if base_dir is not None:
        lr.set_base_dir(base_dir)
    return lr


def _is_valid_consult_record(lr: Any, rec: dict[str, Any]) -> bool:
    status = str(rec.get("status") or "").strip().upper()
    if status != "COMPLETED":
        return False
    mode = str(rec.get("mode") or "GATE_REVIEW").strip().upper()
    cv = lr._canonical_external_verdict(str(rec.get("verdict") or ""))
    if mode == "DISCUSSION":
        return cv == "DISCUSSION_NOTE"
    return cv in ("APPROVE", "REVISE", "REJECT_FATAL")


def run_async_job(
    req_path: Path,
    out_path: Path,
    *,
    artifact_html_path: str = "",
    keep_error_record: bool = False,
    runner: Any = None,
) -> int:
    spec = json.loads(req_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict) or not isinstance(spec.get("req"), dict):
        raise ValueError(f"INVALID_ASYNC_REQ_SPEC: {req_path}")

    base_dir_str = str(spec.get("base_dir") or "").strip()
    base_dir = Path(base_dir_str).resolve() if base_dir_str else None
    lr = _load_live_runtime(base_dir)

    run_token = str(spec.get("run_token") or "").strip()
    eff_html = str(artifact_html_path or spec.get("artifact_html_path") or "").strip()
    req = dict(spec["req"])
    req["workdir"] = Path(str(req.get("workdir") or lr.BASE_DIR))
    req["save_dir"] = Path(str(req.get("save_dir") or (lr.DELIVERABLES_DIR / "external_consults")))
    req["runner"] = runner
    slot = lr._normalize_external_slot(req.get("expert_slot", 1))
    if slot is None:
        raise ValueError(f"INVALID_EXTERNAL_SLOT: {req.get('expert_slot')!r}")
    err_log_path = out_path.with_suffix(".err.log")

    try:
        rec = lr._execute_prepared_external_consult(req)
    except Exception as exc:
        err_text = f"[{run_token}] slot=#{slot} UNHANDLED_EXCEPTION: {exc}\n{traceback.format_exc()}"
        _atomic_write_text(err_log_path, err_text)
        _atomic_write_text(
            out_path,
            json.dumps(
                {
                    "ok": False,
                    "merged_to_state": False,
                    "run_token": run_token,
                    "expert_slot": slot,
                    "status": "FAILED",
                    "verdict": "ERROR",
                    "error": str(exc),
                    "error_log_path": str(err_log_path),
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
        with lr.state_file_lock():
            fresh_state = lr.load_state(auto_sanitize=False)
            lr.clear_external_expert_slot_running(fresh_state, expert_slot=slot, run_token=run_token, persist=True)
            try:
                lr.render_dashboard(fresh_state, artifact_html_path=eff_html or None)
            except Exception:
                pass
        print(err_text, file=sys.stderr, flush=True)
        return 1

    valid = _is_valid_consult_record(lr, rec)
    if valid or keep_error_record:
        with lr.state_file_lock():
            fresh_state = lr.load_state(auto_sanitize=False)
            merged = lr.record_external_consult_result(fresh_state, rec, persist=True, run_token=run_token)
            try:
                lr.render_dashboard(fresh_state, artifact_html_path=eff_html or None)
            except Exception:
                pass
        _atomic_write_text(
            out_path,
            json.dumps(
                {
                    "ok": valid,
                    "merged_to_state": True,
                    "run_token": run_token,
                    "expert_slot": slot,
                    "consult_id": merged.get("consult_id", ""),
                    "status": merged.get("status", ""),
                    "verdict": merged.get("verdict", ""),
                    "approved": bool(merged.get("approved")),
                    "report_md_path": merged.get("report_md_path", ""),
                    "live_log_path": merged.get("live_log_path", ""),
                    "error": merged.get("error", ""),
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
        return 0 if valid else 2

    # 无有效审稿裁定（网络异常 / 超时 / 内容风控误报等）：仅清 RUNNING，不污染原有效门控状态！
    err_detail = (
        f"[{run_token}] slot=#{slot} consult_id={rec.get('consult_id', '')} "
        f"status={rec.get('status', '')} verdict={rec.get('verdict', '')}\n"
        f"error={rec.get('error', '')}\n"
        f"summary={rec.get('summary', '')}\n"
        f"live_log_path={rec.get('live_log_path', '')}\n"
        f"report_md_path={rec.get('report_md_path', '')}\n"
    )
    _atomic_write_text(err_log_path, err_detail)
    with lr.state_file_lock():
        fresh_state = lr.load_state(auto_sanitize=False)
        lr.clear_external_expert_slot_running(fresh_state, expert_slot=slot, run_token=run_token, persist=True)
        try:
            lr.render_dashboard(fresh_state, artifact_html_path=eff_html or None)
        except Exception:
            pass
    _atomic_write_text(
        out_path,
        json.dumps(
            {
                "ok": False,
                "merged_to_state": False,
                "run_token": run_token,
                "expert_slot": slot,
                "consult_id": rec.get("consult_id", ""),
                "status": rec.get("status", ""),
                "verdict": rec.get("verdict", ""),
                "error": rec.get("error", "") or rec.get("summary", ""),
                "error_log_path": str(err_log_path),
                "live_log_path": rec.get("live_log_path", ""),
                "report_md_path": rec.get("report_md_path", ""),
            },
            ensure_ascii=False,
            indent=2,
        ),
    )
    print(
        f"[ASYNC_SLOT_ERROR] slot=#{slot} token={run_token} 未写入脏 ERROR（保留原有效门控），详情见: {err_log_path}",
        file=sys.stderr,
        flush=True,
    )
    return 2


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(description="Run a single external Codex slot asynchronously and merge atomically under state.json.lock.")
    parser.add_argument("--req", required=True, help="Path to <run_token>.req.json prepared by prepare_and_mark_slot_async()")
    parser.add_argument("--out", required=True, help="Path to <run_token>.out.json summary output")
    parser.add_argument("--artifact-html", default="", help="Optional dashboard HTML artifact path to refresh")
    parser.add_argument("--keep-error-record", action="store_true", help="Merge ERROR record into state instead of preserving prior gate status")
    args = parser.parse_args()
    rc = run_async_job(
        Path(args.req).resolve(),
        Path(args.out).resolve(),
        artifact_html_path=args.artifact_html,
        keep_error_record=args.keep_error_record,
    )
    raise SystemExit(rc)


if __name__ == "__main__":
    main()
