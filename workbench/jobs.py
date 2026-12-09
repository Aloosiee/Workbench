from __future__ import annotations

import time
import traceback

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from .engines.common import Cancelled, Ctx
from .worker import resolve, run_isolated

ISOLATED_PREFIXES = ("workbench.engines.pdf:", "workbench.engines.pdf_compress:")


class JobSignals(QObject):
    progress = Signal(int, int)
    log = Signal(str)
    finished = Signal(object, float)
    failed = Signal(str)
    cancelled = Signal()


class Job(QRunnable):
    def __init__(self, target, *args, isolate=None, **kwargs):
        super().__init__()
        self.target = target
        self.isolate = isolate if isolate is not None else (isinstance(target, str) and target.startswith(ISOLATED_PREFIXES))
        self.args = args
        self.kwargs = kwargs
        self.signals = JobSignals()
        self.ctx = Ctx(on_progress=self.signals.progress.emit, on_log=self.signals.log.emit)
        self.setAutoDelete(True)

    def cancel(self):
        self.ctx.cancelled = True

    def run(self):
        if self.isolate:
            self._run_isolated()
            return
        t0 = time.perf_counter()
        try:
            fn = resolve(self.target) if isinstance(self.target, str) else self.target
            out = fn(*self.args, self.ctx, **self.kwargs)
            self.signals.finished.emit(list(out or []), time.perf_counter() - t0)
        except Cancelled:
            self.signals.cancelled.emit()
        except ValueError as e:
            self.signals.failed.emit(str(e))
        except Exception as e:
            traceback.print_exc()
            self.signals.failed.emit(f"{type(e).__name__}: {e}")

    def _run_isolated(self):
        t0 = time.perf_counter()
        out_dir = self.args[1] if len(self.args) > 1 and isinstance(self.args[1], str) and self.args[1] else None
        try:
            res = run_isolated(self.target, self.args, self.kwargs, on_progress=self.signals.progress.emit,
                               on_log=self.signals.log.emit, cancelled=lambda: self.ctx.cancelled, cleanup_dir=out_dir)
        except Exception as e:
            traceback.print_exc()
            self.signals.failed.emit(f"Couldn't start the worker process: {e}")
            return
        kind = res[0]
        if kind == "done":
            out = res[1]
            self.signals.finished.emit(out if isinstance(out, list) else [out], time.perf_counter() - t0)
        elif kind == "cancelled":
            self.signals.cancelled.emit()
        else:
            self.signals.failed.emit(res[1])


class _CallSignals(QObject):
    done = Signal(object)
    error = Signal(str)


class Call(QRunnable):
    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.signals = _CallSignals()
        self.setAutoDelete(True)

    def run(self):
        try:
            self.signals.done.emit(self.fn(*self.args, **self.kwargs))
        except Exception as e:
            self.signals.error.emit(str(e))


_LIVE = set()


def submit(runnable):
    _LIVE.add(runnable)
    sig = runnable.signals
    for name in ("finished", "failed", "cancelled", "done", "error"):
        s = getattr(sig, name, None)
        if s is not None:
            s.connect(lambda *a, r=runnable: _LIVE.discard(r))
    QThreadPool.globalInstance().start(runnable)
    return runnable


def call(fn, *args, on_done=None, on_error=None, **kwargs):
    c = Call(fn, *args, **kwargs)
    if on_done:
        c.signals.done.connect(on_done)
    if on_error:
        c.signals.error.connect(on_error)
    return submit(c)
