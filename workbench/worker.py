from __future__ import annotations

import importlib
import multiprocessing as mp
import time
from pathlib import Path


def resolve(path):
    mod, _, attr = path.partition(":")
    return getattr(importlib.import_module(mod), attr)


def _child(target, args, kwargs, conn, cancel_evt):
    from .engines.common import Cancelled, Ctx

    last = [0.0]

    def progress(d, t):
        now = time.monotonic()
        if now - last[0] >= 0.05 or d >= t:
            last[0] = now
            conn.send(("progress", int(d), int(t)))

    ctx = Ctx(on_progress=progress, on_log=lambda m: conn.send(("log", str(m))), cancel_flag=cancel_evt.is_set)
    try:
        out = resolve(target)(*args, ctx, **kwargs)
        conn.send(("done", list(out or []) if not isinstance(out, dict) else out))
    except Cancelled:
        conn.send(("cancelled",))
    except ValueError as e:
        conn.send(("failed", str(e)))
    except MemoryError:
        conn.send(("failed", "Ran out of memory while processing this file."))
    except Exception as e:
        import traceback

        traceback.print_exc()
        conn.send(("failed", f"{type(e).__name__}: {e}"))
    finally:
        conn.close()


def run_isolated(target, args=(), kwargs=None, on_progress=None, on_log=None, cancelled=lambda: False, cleanup_dir=None, grace=2.0):
    ctx = mp.get_context("spawn")
    recv, send = ctx.Pipe(duplex=False)
    evt = ctx.Event()
    started = time.time()
    proc = ctx.Process(target=_child, args=(target, tuple(args), dict(kwargs or {}), send, evt), daemon=True)
    proc.start()
    send.close()
    kill_at = None
    try:
        while True:
            if cancelled() and not evt.is_set():
                evt.set()
                kill_at = time.monotonic() + grace
            if kill_at and time.monotonic() > kill_at:
                proc.kill()
                proc.join(5)
                _remove_partials(cleanup_dir, started)
                return ("cancelled",)
            if recv.poll(0.1):
                try:
                    msg = recv.recv()
                except EOFError:
                    msg = None
                if msg is None:
                    proc.join(5)
                    return ("failed", f"The worker process stopped unexpectedly (exit code {proc.exitcode}). The file may be too large or damaged.")
                kind = msg[0]
                if kind == "progress":
                    on_progress and on_progress(msg[1], msg[2])
                elif kind == "log":
                    on_log and on_log(msg[1])
                else:
                    proc.join(5)
                    if kind == "cancelled":
                        _remove_partials(cleanup_dir, started)
                    return msg
            elif not proc.is_alive() and not recv.poll():
                return ("failed", f"The worker process stopped unexpectedly (exit code {proc.exitcode}). The file may be too large or damaged.")
    finally:
        recv.close()
        if proc.is_alive():
            proc.kill()


def _remove_partials(folder, since):
    if not folder:
        return
    try:
        for p in Path(folder).glob("*.wbpart"):
            if p.stat().st_mtime >= since - 1:
                p.unlink(missing_ok=True)
    except OSError:
        pass
