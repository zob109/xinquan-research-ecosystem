#!/usr/bin/env python3
"""
Zero-flicker near-real-time live context telemetry daemon for Xinquan Research Ecosystem.

- STRICTLY READ-ONLY: NEVER writes `state.json`, NEVER creates `state.json.lock`, and NEVER rewrites
  `xinquan_research_ecosystem.html` during polling (zero hard-reload flicker, zero WinError 5 lock conflicts).
- Serves live transcript token telemetry over localhost HTTP (`http://127.0.0.1:<port>/live_ctx.json`)
  with CORS enabled so the dashboard SVG patches progress rings, % badges, and token text IN PLACE
  every 2.5 seconds with smooth CSS transitions and zero scroll/zoom reset.
- Supports multi-workspace concurrency via `--workspace` (alias `--base-dir`) and `--port` (0 = OS free port;
  if the requested port is already occupied by another workspace, automatically binds an OS free port)
  and records the active URL in `runtime_state/live_context_watcher.endpoint` for `render_dashboard()` discovery.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


DEFAULT_PORT = 18765
STALL_THRESHOLD_SEC = 600


class _WatcherHTTPServer(ThreadingHTTPServer):
    # On Windows, SO_REUSEADDR can silently allow two processes to bind the same port.
    allow_reuse_address = os.name != "nt"


class _TelemetryStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._payload_bytes: bytes = b'{"ts":0,"agents":{}}'
        self.connected_logged = False

    def set_payload(self, body: bytes) -> None:
        with self._lock:
            self._payload_bytes = body

    def get_payload(self) -> bytes:
        with self._lock:
            return self._payload_bytes


def _stat_sig(path_str: str) -> tuple[int, int] | None:
    if not path_str:
        return None
    try:
        st = os.stat(path_str)
        return (int(st.st_mtime_ns), int(st.st_size))
    except OSError:
        return None


def _read_agent_rows(state_path: Path, lr: Any) -> list[dict[str, Any]]:
    """Read active agents strictly read-only (never acquires/creates state.json.lock)."""
    raw: Any = None
    for attempt in range(2):
        try:
            raw = json.loads(state_path.read_text(encoding="utf-8"))
            break
        except FileNotFoundError:
            return []
        except (OSError, json.JSONDecodeError):
            if attempt == 0:
                time.sleep(0.02)
            else:
                return []
    if not isinstance(raw, dict):
        return []
    out: list[dict[str, Any]] = []
    for ag in raw.get("agents", []):
        if not isinstance(ag, dict):
            continue
        if ag.get("status") in ("ARCHIVED", "FROZEN_KILLED") or ag.get("live_state") in ("killed", "archived"):
            continue
        aid = str(ag.get("agent_id") or "").strip()
        cid = str(ag.get("conversation_id") or "").strip()
        tpath = str(ag.get("transcript_uri") or "").strip()
        if not tpath and cid:
            tpath = str(lr.resolve_transcript_path(cid) or "").strip()
        if aid:
            out.append({
                "agent_id": aid,
                "conversation_id": cid,
                "transcript_uri": tpath,
                "model": str(ag.get("model") or ""),
                "context_limit_tokens": lr._safe_nonneg_int(ag.get("context_limit_tokens"), 0) or 512000,
                "context_used_tokens": lr._safe_nonneg_int(ag.get("context_used_tokens"), 0),
                "context_pct": float(ag.get("context_pct") or 0.0),
                "handoff_threshold_pct": lr._safe_float(ag.get("handoff_threshold_pct"), 70.0) or 70.0,
                "status": str(ag.get("status") or "ACTIVE"),
                "live_state": str(ag.get("live_state") or "idle"),
            })
    return out


def _stat_mtime_sec(path_str: str) -> float | None:
    if not path_str:
        return None
    try:
        return float(os.stat(path_str).st_mtime)
    except OSError:
        return None


def build_telemetry_payload(
    rows: list[dict[str, Any]],
    lr: Any,
    *,
    now_ts: float | None = None,
    stall_threshold_sec: int = STALL_THRESHOLD_SEC,
    reharvest: bool = True,
) -> tuple[bytes, bool, list[str]]:
    curr_now = time.time() if now_ts is None else float(now_ts)
    thr_sec = max(1, int(stall_threshold_sec))
    agents_map: dict[str, dict[str, Any]] = {}
    changes: list[str] = []

    for r in rows:
        aid = r["agent_id"]
        lim = r["context_limit_tokens"] or lr.resolve_context_limit_tokens(r["model"])
        used = r["context_used_tokens"]
        pct = r["context_pct"]
        status = r["status"]
        tpath = r["transcript_uri"]
        if reharvest and tpath:
            hv = lr.harvest_transcript(tpath, lim)
            if hv.get("found"):
                new_lim = hv.get("context_limit_tokens", lim)
                new_used = lr._safe_nonneg_int(hv.get("estimated_tokens"), used)
                new_pct = float(hv.get("context_pct") or pct)
                if new_pct >= r["handoff_threshold_pct"] and status == "ACTIVE":
                    status = "HANDOFF_REQUIRED"
                if new_used != used or abs(new_pct - pct) >= 0.05:
                    changes.append(f"{aid}: {used}->{new_used} ({pct:.1f}%->{new_pct:.1f}%)")
                    r["context_used_tokens"] = new_used
                    r["context_pct"] = new_pct
                    r["context_limit_tokens"] = new_lim
                    r["status"] = status
                lim, used, pct = new_lim, new_used, new_pct
        mtime_sec = _stat_mtime_sec(tpath)
        idle_sec: int | None = max(0, int(curr_now - mtime_sec)) if mtime_sec is not None else None
        stalled = bool(r["live_state"] == "running" and idle_sec is not None and idle_sec >= thr_sec)
        prev_stalled = bool(r.get("_last_stalled", False))
        if stalled != prev_stalled:
            r["_last_stalled"] = stalled
            if stalled:
                changes.append(f"{aid}: STALLED idle={idle_sec}s")
            else:
                changes.append(f"{aid}: RESUMED")
        agents_map[aid] = {
            "context_used_tokens": used,
            "context_limit_tokens": lim,
            "context_pct": round(pct, 1),
            "status": status,
            "live_state": r["live_state"],
            "idle_sec": idle_sec,
            "stalled": stalled,
        }

    payload = json.dumps({"ts": curr_now, "agents": agents_map}, ensure_ascii=False).encode("utf-8")
    return payload, bool(changes), changes


def _make_handler(store: _TelemetryStore, *, quiet: bool = False) -> type[BaseHTTPRequestHandler]:
    class _LiveCtxHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path.split("?", 1)[0] not in ("/live_ctx.json", "/health"):
                self.send_response(404)
                self.end_headers()
                return
            body = store.get_payload()
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, OSError):
                return
            if not quiet and not store.connected_logged:
                store.connected_logged = True
                print(
                    f"[LiveCtx {time.strftime('%H:%M:%S')}] dashboard browser connected via HTTP GET {self.path} (zero-flicker READ-ONLY mode active!)",
                    flush=True,
                )

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "*")
            self.end_headers()

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    return _LiveCtxHandler


def _bind_server(requested_port: int, handler_cls: type[BaseHTTPRequestHandler], *, fallback_free_port: bool = True) -> tuple[_WatcherHTTPServer, int]:
    req_port = int(requested_port)
    if req_port < 0 or req_port > 65535:
        raise ValueError(f"INVALID_PORT: port 必须在 0..65535 之间（当前 {requested_port!r}）")
    try:
        httpd = _WatcherHTTPServer(("127.0.0.1", req_port), handler_cls)
    except OSError:
        if not fallback_free_port or req_port == 0:
            raise
        httpd = _WatcherHTTPServer(("127.0.0.1", 0), handler_cls)
    return httpd, int(httpd.server_address[1])


def start_watcher_server(
    base_dir: Path | str,
    lr: Any,
    *,
    port: int = DEFAULT_PORT,
    fallback_free_port: bool = True,
    write_discovery_files: bool = True,
    quiet: bool = False,
) -> tuple[_WatcherHTTPServer, threading.Thread, _TelemetryStore, str, str]:
    """Start the read-only localhost HTTP telemetry server; returns (httpd, thread, store, endpoint_url, my_token)."""
    resolved_base = Path(base_dir).resolve()
    state_path = resolved_base / "runtime_state" / "state.json"
    store = _TelemetryStore()
    rows = _read_agent_rows(state_path, lr)
    payload, _, _ = build_telemetry_payload(rows, lr)
    store.set_payload(payload)

    handler_cls = _make_handler(store, quiet=quiet)
    httpd, bound_port = _bind_server(port, handler_cls, fallback_free_port=fallback_free_port)
    endpoint_url = f"http://127.0.0.1:{bound_port}/live_ctx.json"
    my_token = f"{os.getpid()}:{time.time_ns()}"
    if write_discovery_files:
        rt_dir = state_path.parent
        rt_dir.mkdir(parents=True, exist_ok=True)
        try:
            (rt_dir / "live_context_watcher.pid").write_text(my_token, encoding="utf-8")
            (rt_dir / "live_context_watcher.endpoint").write_text(endpoint_url, encoding="utf-8")
        except OSError:
            pass
    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    srv_thread.start()
    return httpd, srv_thread, store, endpoint_url, my_token


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    ap = argparse.ArgumentParser(description="Zero-flicker READ-ONLY localhost live context telemetry server")
    ap.add_argument("--workspace", "--base-dir", dest="base_dir", default=str(Path(__file__).resolve().parent.parent),
                    help="Target workspace runtime directory containing runtime_state/state.json")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT,
                    help="Preferred localhost port (default 18765; 0 = auto free port)")
    ap.add_argument("--no-port-fallback", action="store_true",
                    help="Fail instead of picking an OS free port when --port is occupied")
    ap.add_argument("--interval", type=float, default=2.5,
                    help="Polling interval in seconds (min 1.0)")
    args = ap.parse_args()

    base_dir = Path(args.base_dir).resolve()
    skill_root = Path(__file__).resolve().parent.parent
    for cand in (base_dir, skill_root):
        if (cand / "live_runtime.py").is_file() and str(cand) not in sys.path:
            sys.path.insert(0, str(cand))
    import live_runtime as lr

    lr.set_base_dir(base_dir)
    state_path = lr.STATE_FILE
    pid_path = state_path.parent / "live_context_watcher.pid"
    endpoint_path = state_path.parent / "live_context_watcher.endpoint"

    httpd, _, store, endpoint_url, my_token = start_watcher_server(
        base_dir,
        lr,
        port=int(args.port),
        fallback_free_port=not args.no_port_fallback,
        write_discovery_files=True,
    )
    print(f"[LiveCtx] zero-flicker READ-ONLY HTTP telemetry server listening at {endpoint_url} (pid={os.getpid()})", flush=True)

    interval = max(1.0, float(args.interval))
    cached_rows = _read_agent_rows(state_path, lr)
    last_state_sig = _stat_sig(str(state_path))
    last_sigs: dict[str, tuple[int, int] | None] = {r["agent_id"]: _stat_sig(r["transcript_uri"]) for r in cached_rows}

    try:
        while True:
            time.sleep(interval)
            try:
                if pid_path.exists() and pid_path.read_text(encoding="utf-8").strip() != my_token:
                    print(f"[LiveCtx] superseded; shutting down pid={os.getpid()}", flush=True)
                    return 0
            except OSError:
                pass

            try:
                st_sig = _stat_sig(str(state_path))
                state_changed = st_sig != last_state_sig
                if state_changed:
                    cached_rows = _read_agent_rows(state_path, lr)
                    last_state_sig = st_sig

                dirty = state_changed
                for r in cached_rows:
                    if not r["transcript_uri"] and r.get("conversation_id"):
                        resolved_tp = str(lr.resolve_transcript_path(r["conversation_id"]) or "").strip()
                        if resolved_tp:
                            r["transcript_uri"] = resolved_tp
                    sig = _stat_sig(r["transcript_uri"])
                    if sig != last_sigs.get(r["agent_id"]):
                        dirty = True
                        last_sigs[r["agent_id"]] = sig

                if not dirty:
                    # 即使 transcript.jsonl 未新增写入，也要持续刷新 idle_sec / stalled 看门狗状态（100% 纯只读！）
                    if any(r.get("live_state") == "running" and r.get("transcript_uri") for r in cached_rows):
                        payload, changed, changes = build_telemetry_payload(cached_rows, lr, reharvest=False)
                        store.set_payload(payload)
                        if changed:
                            print(f"[LiveCtx {time.strftime('%H:%M:%S')}] " + "; ".join(changes), flush=True)
                    continue

                payload, changed, changes = build_telemetry_payload(cached_rows, lr, reharvest=True)
                store.set_payload(payload)
                if changed:
                    print(f"[LiveCtx {time.strftime('%H:%M:%S')}] " + "; ".join(changes), flush=True)
            except Exception as exc:
                print(f"[LiveCtx {time.strftime('%H:%M:%S')}] transient error: {exc}", flush=True)
    except KeyboardInterrupt:
        return 0
    finally:
        httpd.shutdown()
        httpd.server_close()
        try:
            if pid_path.exists() and pid_path.read_text(encoding="utf-8").strip() == my_token:
                pid_path.unlink()
                if endpoint_path.exists() and endpoint_path.read_text(encoding="utf-8").strip() == endpoint_url:
                    endpoint_path.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
