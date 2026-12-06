from __future__ import annotations
import traceback
from dataclasses import replace
from PySide6.QtCore import QThread, Signal
from ..pipeline import Params, run, fg_score


class VectorizeThread(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, prep, params: Params, parent=None):
        super().__init__(parent)
        self.prep, self.params = prep, params

    def run(self):
        try:
            self.done.emit(run(self.prep, self.params))
        except Exception:
            self.failed.emit(traceback.format_exc())


class MultiThread(QThread):
    """Aynı görseli birden çok modda işler (karşılaştırma için)."""
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, prep, params: Params, parent=None):
        super().__init__(parent)
        self.prep, self.params = prep, params

    def run(self):
        try:
            out = {}
            score = fg_score(self.prep, self.params)
            for key, mode, prep_kind in (("centerline", "centerline", "otsu"),
                                         ("outline", "outline", "otsu"),
                                         ("auto", "auto", "auto")):
                self.progress.emit(key)
                p = replace(self.params, mode=mode, prep=self.params.prep if self.params.prep != "auto" else prep_kind)
                out[key] = run(self.prep, p, score)
            self.done.emit(out)
        except Exception:
            self.failed.emit(traceback.format_exc())
