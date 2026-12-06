"""Çizim modeli: Entity (çizim parçası) ve Document (adlandırılmış geri al / yinele geçmişi)."""
from __future__ import annotations
import itertools
from dataclasses import dataclass
import numpy as np

_uid = itertools.count(1)


@dataclass
class Entity:
    """Tek bir çizim parçası. pts: (N,2) mm cinsinden, Y aşağı (görüntü yönü)."""
    pts: np.ndarray
    closed: bool = False
    uid: int = 0
    curve: bool = False
    anchors: np.ndarray | None = None
    hin: np.ndarray | None = None
    hout: np.ndarray | None = None
    ntype: np.ndarray | None = None

    def __post_init__(self):
        self.pts = np.asarray(self.pts, dtype=float).reshape(-1, 2)
        if not self.uid:
            self.uid = next(_uid)

    def copy(self) -> "Entity":
        c = Entity(self.pts.copy(), self.closed, self.uid, self.curve)
        for k in ("anchors", "hin", "hout", "ntype"):
            v = getattr(self, k)
            setattr(c, k, None if v is None else v.copy())
        return c

    @property
    def length(self) -> float:
        p = self.pts
        if len(p) < 2:
            return 0.0
        l = float(np.sum(np.hypot(*np.diff(p, axis=0).T)))
        if self.closed:
            l += float(np.hypot(*(p[0] - p[-1])))
        return l

    def coords_closed(self) -> np.ndarray:
        if self.closed and len(self.pts) > 1:
            return np.vstack([self.pts, self.pts[:1]])
        return self.pts


def new_uid() -> int:
    return next(_uid)


class Document:
    """Çizim + adlandırılmış geri al/yinele geçmişi.
    checkpoint(etiket) her değişiklikten ÖNCE çağrılır; etiket kullanıcıya gösterilir."""

    MAX_HISTORY = 100

    def __init__(self):
        self.entities: list[Entity] = []
        self.work_w = 450.0
        self.work_h = 450.0
        self.image_rect = (0.0, 0.0, 450.0, 450.0)
        self.modified = False
        self._undo: list[tuple[str, list[Entity]]] = []
        self._redo: list[tuple[str, list[Entity]]] = []

    def snapshot(self):
        return [e.copy() for e in self.entities]

    def set_entities(self, ents, reset_history=True):
        self.entities = list(ents)
        self.modified = bool(self.entities)
        if reset_history:
            self._undo.clear()
            self._redo.clear()

    def checkpoint(self, label: str = "Değişiklik"):
        self._undo.append((label, self.snapshot()))
        if len(self._undo) > self.MAX_HISTORY:
            self._undo.pop(0)
        self._redo.clear()
        self.modified = True

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)

    @property
    def undo_label(self) -> str:
        return self._undo[-1][0] if self._undo else ""

    @property
    def redo_label(self) -> str:
        return self._redo[-1][0] if self._redo else ""

    def undo(self):
        if not self._undo:
            return False
        label, snap = self._undo.pop()
        self._redo.append((label, self.snapshot()))
        self.entities = snap
        self.modified = True
        return True

    def redo(self):
        if not self._redo:
            return False
        label, snap = self._redo.pop()
        self._undo.append((label, self.snapshot()))
        self.entities = snap
        self.modified = True
        return True

    def by_uid(self, uid):
        for e in self.entities:
            if e.uid == uid:
                return e
        return None

    def delete(self, uids, label: str = "Sil"):
        uids = set(uids)
        self.checkpoint(label)
        self.entities = [e for e in self.entities if e.uid not in uids]

    def stats(self):
        n = len(self.entities)
        nodes = sum(len(e.pts) for e in self.entities)
        length = sum(e.length for e in self.entities)
        closed = sum(1 for e in self.entities if e.closed)
        return dict(parca=n, dugum=nodes, uzunluk=length, kapali=closed, acik=n - closed)
