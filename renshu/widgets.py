"""Composants réutilisables : carte, chiffre clé, proposition cochable, vue d'une question, graphiques."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget)

from . import core
from .theme import C

LETTERS = "ABCDEFGHIJKLMNOP"

VERDICT = {
    "hit": ("✓ bien cochée", C["ok"]),
    "miss": ("○ oubliée", C["ok"]),
    "wrong": ("✗ cochée à tort", C["bad"]),
    "doubtful": ("~ douteuse (ne compte pas)", C["warn"]),
    "neutral": ("", C["muted"]),
}


def label(text: str = "", name: str | None = None, rich: bool = False, wrap: bool = False) -> QLabel:
    lab = QLabel(text)
    if name:
        lab.setObjectName(name)
    if rich:
        lab.setTextFormat(Qt.RichText)
    else:
        lab.setTextFormat(Qt.PlainText)
    lab.setWordWrap(wrap)
    return lab


def card(layout_cls=QVBoxLayout, margins=(18, 16, 18, 16), spacing=10) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("card")
    lay = layout_cls(f)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return f, lay


def repolish(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


def kpi(value: str, caption: str, color: str | None = None) -> tuple[QFrame, QLabel]:
    f, lay = card(spacing=2)
    v = label(value, "kpi")
    if color:
        v.setStyleSheet(f"color: {color};")
    lay.addWidget(v)
    lay.addWidget(label(caption, "kpiLabel"))
    return f, v


def html_text(s: str) -> str:
    """Texte d'une question pour un QLabel riche (HTML autorisé limité, code en police terminal)."""
    return core.safe_html(s).replace(
        "<code>", f"<span style=\"font-family:'Cascadia Mono','Consolas',monospace; color:{C['accent2']};\">"
    ).replace("</code>", "</span>")


# --------------------------------------------------------------------------- proposition
class OptionRow(QFrame):
    toggled = Signal(int)

    def __init__(self, index: int, position: int, option: dict):
        super().__init__()
        self.index = index
        self.setObjectName("option")
        self.setCursor(Qt.PointingHandCursor)
        self.interactive = True
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.box = label("☐", "box")
        self.letter = label(LETTERS[position], "letter")
        self.text = label(html_text(option.get("text", "")), rich=True, wrap=True)
        self.text.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        top.addWidget(self.box, 0, Qt.AlignTop)
        top.addWidget(self.letter, 0, Qt.AlignTop)
        top.addWidget(self.text, 1)
        lay.addLayout(top)
        self.verdict = label("", "verdict")
        self.expl = label(html_text(option.get("explanation", "")), "expl", rich=True, wrap=True)
        for w in (self.verdict, self.expl):
            w.setContentsMargins(48, 0, 0, 0)
            w.hide()
            lay.addWidget(w)

    def set_checked(self, on: bool) -> None:
        self.box.setText("☑" if on else "☐")
        for w in (self, self.box):
            w.setProperty("checked", on)
            repolish(w)

    def set_state(self, state: str | None, show_expl: bool = True) -> None:
        self.setProperty("state", state or "")
        repolish(self)
        if state is None:
            self.verdict.hide()
            self.expl.hide()
            return
        text, color = VERDICT[state]
        self.verdict.setText(text)
        self.verdict.setStyleSheet(f"color: {color};")
        self.verdict.setVisible(bool(text))
        self.expl.setVisible(show_expl and bool(self.expl.text()))

    def mousePressEvent(self, e):  # noqa: N802
        if self.interactive and e.button() == Qt.LeftButton:
            self.toggled.emit(self.index)
        super().mousePressEvent(e)


# --------------------------------------------------------------------------- question
class QuestionView(QWidget):
    """Énoncé + propositions. checked = indices d'origine des cases cochées."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(10)
        self.meta = QHBoxLayout()
        self.meta.setSpacing(6)
        self.lay.addLayout(self.meta)
        self.stem = label("", "stem", rich=True, wrap=True)
        self.lay.addWidget(self.stem)
        self.hint = label("♣ zéro, une ou plusieurs bonnes réponses", "mono")
        self.lay.addWidget(self.hint)
        self.opts_box = QVBoxLayout()
        self.opts_box.setSpacing(8)
        self.lay.addLayout(self.opts_box)
        self.note = label("", "note", rich=True, wrap=True)
        self.note.hide()
        self.lay.addWidget(self.note)
        self.lay.addStretch(1)
        self.rows: list[OptionRow] = []
        self.checked: set[int] = set()
        self.locked = False

    def show_question(self, q: dict, order: list[int], checked: set[int], chapter_name: str = "",
                      number: str = "") -> None:
        self.q = q
        self.checked = checked
        self.locked = False
        while self.meta.count():
            w = self.meta.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        if number:
            self.meta.addWidget(label(number, "mono"))
        self.meta.addWidget(label(f"{q['chapter']} · {chapter_name}" if chapter_name else q["chapter"], "pill"))
        if q.get("is_annale"):
            self.meta.addWidget(label("annale", "pillAnnale"))
        if q.get("source"):
            self.meta.addWidget(label(q["source"], "mono"))
        self.meta.addStretch(1)
        self.stem.setText("♣ " + html_text(q["stem"]))
        for r in self.rows:
            r.hide()
            r.setParent(None)
            r.deleteLater()
        self.rows = []
        for pos, idx in enumerate(order):
            row = OptionRow(idx, pos, q["options"][idx])
            row.toggled.connect(self.toggle)
            row.set_checked(idx in checked)
            self.opts_box.addWidget(row)
            self.rows.append(row)
        self.note.hide()

    def toggle(self, idx: int) -> None:
        if self.locked:
            return
        if idx in self.checked:
            self.checked.discard(idx)
        else:
            self.checked.add(idx)
        for r in self.rows:
            if r.index == idx:
                r.set_checked(idx in self.checked)
        self.changed.emit()

    def toggle_position(self, pos: int) -> None:
        if 0 <= pos < len(self.rows):
            self.toggle(self.rows[pos].index)

    def show_correction(self, result: dict) -> None:
        self.locked = True
        for r in self.rows:
            r.interactive = False
            r.setCursor(Qt.ArrowCursor)
            st = result["statuses"][r.index]
            r.set_state(st)
        if self.q.get("note"):
            self.note.setText("<b>À retenir</b> — " + html_text(self.q["note"]))
            self.note.show()


# --------------------------------------------------------------------------- graphiques
class ChapterBars(QWidget):
    """Une barre de réussite par chapitre. rows = [(code, nom, taux 0..1 ou None, vues, total)]."""
    clicked = Signal(str)

    def __init__(self):
        super().__init__()
        self.rows: list = []
        self.setMinimumHeight(40)
        self.setCursor(Qt.PointingHandCursor)

    def set_rows(self, rows) -> None:
        self.rows = rows
        self.setMinimumHeight(max(40, 34 * len(rows)))
        self.update()

    def _row_at(self, y):
        i = int(y // 34)
        return self.rows[i][0] if 0 <= i < len(self.rows) else None

    def mousePressEvent(self, e):  # noqa: N802
        code = self._row_at(e.position().y())
        if code:
            self.clicked.emit(code)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        name_w = min(260, int(w * 0.42))
        bar_x = name_w + 10
        bar_w = max(40, w - bar_x - 70)
        f = QFont("Segoe UI", 9)
        mono = QFont("Consolas", 9)
        for i, (code, name, rate, seen, total) in enumerate(self.rows):
            y = i * 34
            p.setFont(f)
            p.setPen(QColor(C["text"]))
            text = p.fontMetrics().elidedText(f"{code}  {name}", Qt.ElideRight, name_w)
            p.drawText(QRectF(0, y, name_w, 26), Qt.AlignVCenter | Qt.AlignLeft, text)
            track = QRectF(bar_x, y + 9, bar_w, 8)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["line"]))
            p.drawRoundedRect(track, 4, 4)
            if rate is not None:
                color = C["ok"] if rate >= 0.75 else C["warn"] if rate >= 0.5 else C["bad"]
                p.setBrush(QColor(color))
                p.drawRoundedRect(QRectF(bar_x, y + 9, max(8, bar_w * rate), 8), 4, 4)
                txt = f"{round(rate * 100)}%"
            else:
                txt = "—"
            p.setFont(mono)
            p.setPen(QColor(C["muted"]))
            p.drawText(QRectF(bar_x + bar_w + 8, y, 62, 26), Qt.AlignVCenter | Qt.AlignLeft, txt)
            p.setPen(QColor(C["faint"]))
            p.drawText(QRectF(bar_x, y + 17, bar_w, 16), Qt.AlignLeft | Qt.AlignVCenter, f"{seen}/{total} vues")
        p.end()


class Sparkline(QWidget):
    """Courbe des dernières notes sur 20."""

    def __init__(self):
        super().__init__()
        self.values: list[float] = []
        self.setMinimumHeight(110)

    def set_values(self, values) -> None:
        self.values = list(values)[-12:]
        self.update()

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        pad_l, pad_r, pad_t, pad_b = 28, 10, 10, 18
        gw, gh = w - pad_l - pad_r, h - pad_t - pad_b
        p.setFont(QFont("Consolas", 8))
        for v in (0, 10, 20):
            y = pad_t + gh * (1 - v / 20)
            p.setPen(QPen(QColor(C["line"]), 1, Qt.DashLine if v == 10 else Qt.SolidLine))
            p.drawLine(pad_l, int(y), w - pad_r, int(y))
            p.setPen(QColor(C["faint"]))
            p.drawText(QRectF(0, y - 8, pad_l - 6, 16), Qt.AlignRight | Qt.AlignVCenter, str(v))
        if not self.values:
            p.setPen(QColor(C["muted"]))
            p.setFont(QFont("Segoe UI", 9))
            p.drawText(QRectF(pad_l, pad_t, gw, gh), Qt.AlignCenter, "Pas encore d'interro blanche")
            p.end()
            return
        n = len(self.values)
        pts = [(pad_l + (gw * i / (n - 1) if n > 1 else gw / 2), pad_t + gh * (1 - v / 20))
               for i, v in enumerate(self.values)]
        path = QPainterPath()
        path.moveTo(*pts[0])
        for x, y in pts[1:]:
            path.lineTo(x, y)
        fill = QPainterPath(path)
        fill.lineTo(pts[-1][0], pad_t + gh)
        fill.lineTo(pts[0][0], pad_t + gh)
        fill.closeSubpath()
        col = QColor(C["accent"])
        col.setAlpha(40)
        p.fillPath(fill, col)
        p.setPen(QPen(QColor(C["accent"]), 2))
        p.drawPath(path)
        p.setBrush(QColor(C["bg"]))
        for (x, y), v in zip(pts, self.values):
            p.setPen(QPen(QColor(C["ok"] if v >= 10 else C["bad"]), 2))
            p.drawEllipse(QRectF(x - 3.5, y - 3.5, 7, 7))
        p.end()


class Ring(QWidget):
    """Anneau de progression (taux de maîtrise)."""

    def __init__(self, size: int = 64):
        super().__init__()
        self.value = 0.0
        self.caption = ""
        self.setFixedSize(size, size)

    def set_value(self, v: float, caption: str) -> None:
        self.value = max(0.0, min(1.0, v))
        self.caption = caption
        self.update()

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(5, 5, self.width() - 10, self.height() - 10)
        p.setPen(QPen(QColor(C["line"]), 6))
        p.drawArc(r, 0, 360 * 16)
        p.setPen(QPen(QColor(C["accent"]), 6, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 90 * 16, -int(360 * 16 * self.value))
        p.setPen(QColor(C["text"]))
        p.setFont(QFont("Consolas", 9, QFont.Bold))
        p.drawText(self.rect(), Qt.AlignCenter, self.caption)
        p.end()
