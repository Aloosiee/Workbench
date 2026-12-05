from __future__ import annotations

import importlib
import time
import traceback

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from .engines.common import Cancelled, Ctx


def resolve(path):
    mod, _, attr = path.partition(":")
    return getattr(importlib.import_module(mod), attr)


class JobSignals(QObject):
    progress = Signal(int, int)
    log = Signal(str)
    finished = Signal(list, float)
    failed = Signal(str)
    cancelled = Signal()


class Job(QRunnable):
    def __init__(self, target, *args, **kwargs):
        super().__init__()
        self.target = target
        self.args = args
        self.kwargs = kwargs
        self.signals = JobSignals()
        self.ctx = Ctx(on_progress=self.signals.progress.emit, on_log=self.signals.log.emit)
        self.setAutoDelete(True)

    def cancel(self):
        self.ctx.cancelled = True

    def run(self):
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


class _CallSignals(QObject):
    done = Signal(object)
    error = Signal(str)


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
