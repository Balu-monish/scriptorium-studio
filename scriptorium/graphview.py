"""Relationship graph (W6.6) drawn with Qt's graphics view; no web view or JavaScript."""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen, QWheelEvent
from PyQt6.QtWidgets import QGraphicsEllipseItem, QGraphicsScene, QGraphicsTextItem, QGraphicsView, QWidget

from scriptorium.index import LoreIndex
from scriptorium.views import Edge, graph

KEY_ROLE = 0
NODE = 14
COLOURS = {
    "character": "#4e79a7", "place": "#59a14f", "faction": "#e15759", "system": "#b07aa1", "event": "#f28e2b",
}
FORCE_LIMIT = 150  # above this many pages, keep the circle layout (the force layout is O(n²))


def layout(nodes: list[str], edges: list[Edge], size: float = 600.0, rounds: int = 120) -> dict[str, QPointF]:
    """Deterministic force layout: start on a circle, pull linked pages, push all apart."""
    n = len(nodes)
    if n == 0:
        return {}
    pos = {
        k: [size / 2 * math.cos(2 * math.pi * i / n), size / 2 * math.sin(2 * math.pi * i / n)]
        for i, k in enumerate(nodes)
    }
    if n <= FORCE_LIMIT:
        k = size / math.sqrt(n)
        temp = size / 10
        links = [(e.a, e.b) for e in edges if e.a in pos and e.b in pos and e.a != e.b]
        for _ in range(rounds):
            move = {key: [0.0, 0.0] for key in nodes}
            for i, a in enumerate(nodes):
                pa = pos[a]
                for b in nodes[i + 1:]:
                    pb = pos[b]
                    dx, dy = pa[0] - pb[0], pa[1] - pb[1]
                    d2 = dx * dx + dy * dy or 0.01
                    f = k * k / d2
                    move[a][0] += dx * f
                    move[a][1] += dy * f
                    move[b][0] -= dx * f
                    move[b][1] -= dy * f
            for a, b in links:
                pa, pb = pos[a], pos[b]
                dx, dy = pa[0] - pb[0], pa[1] - pb[1]
                d = math.hypot(dx, dy) or 0.01
                f = d / k
                move[a][0] -= dx * f
                move[a][1] -= dy * f
                move[b][0] += dx * f
                move[b][1] += dy * f
            for key in nodes:
                mx, my = move[key]
                d = math.hypot(mx, my) or 0.01
                step = min(d, temp)
                pos[key][0] += mx / d * step
                pos[key][1] += my / d * step
            temp *= 0.96
    return {key: QPointF(x, y) for key, (x, y) in pos.items()}


class GraphView(QGraphicsView):
    """Pages as dots coloured by type, edges labelled. Double-click a page to open it."""

    pageChosen = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.nodes: dict[str, QGraphicsEllipseItem] = {}
        self.edges: list[Edge] = []

    def setIndex(self, index: LoreIndex | None) -> None:
        scene = self.scene()
        assert scene is not None
        scene.clear()
        self.nodes = {}
        self.edges = []
        if index is None:
            return
        nodes, edges = graph(index)
        self.edges = edges
        pos = layout(nodes, edges)
        pen = QPen(QColor("#999999"))
        for e in edges:
            a, b = pos[e.a], pos[e.b]
            scene.addLine(a.x(), a.y(), b.x(), b.y(), pen)
            label = scene.addText(e.label)
            if label is not None:
                label.setDefaultTextColor(QColor("#777777"))
                label.setPos((a + b) / 2)
                label.setScale(0.8)
        for key in nodes:
            page = index.pages[key]
            p = pos[key]
            dot = QGraphicsEllipseItem(p.x() - NODE / 2, p.y() - NODE / 2, NODE, NODE)
            dot.setBrush(QBrush(QColor(COLOURS.get(page.type, "#888888"))))
            dot.setPen(QPen(Qt.PenStyle.NoPen))
            dot.setData(KEY_ROLE, key)
            dot.setToolTip(f"{page.name} · {page.type}")
            dot.setZValue(1)
            name = QGraphicsTextItem(page.name, dot)  # child, so a double-click on the name opens it too
            name.setPos(p.x() + NODE / 2, p.y() - NODE)
            scene.addItem(dot)
            self.nodes[key] = dot
        self.fitInView(scene.itemsBoundingRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 (Qt override)
        item = self.itemAt(event.position().toPoint())
        while item is not None and item.data(KEY_ROLE) is None:
            item = item.parentItem()
        if item is not None:
            self.pageChosen.emit(str(item.data(KEY_ROLE)))
            return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event: QWheelEvent | None) -> None:  # noqa: N802 (Qt override)
        if event is None:
            return
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)
