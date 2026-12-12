"""Fenêtre principale de Renshū et ses écrans."""
from __future__ import annotations

import os
import random
import sys
import time
import traceback
from datetime import datetime

from PySide6.QtCore import QLockFile, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton,
    QScrollArea, QSizePolicy, QSpinBox, QSplitter, QStackedWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget)

from . import core
from .store import SUBJECTS, Store, data_dir, resource
from .theme import QSS, C
from .widgets import (ChapterBars, QuestionView, Ring, Sparkline, card, html_text, kpi, label,
                      repolish)

APP_NAME = "Renshū"


def fmt_time(seconds: int) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def fmt_date(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%d/%m %H:%M")


JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]


def date_fr(d: datetime) -> str:
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


def page_scroll(inner: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.NoFrame)
    sa.setWidget(inner)
    return sa


def button(text: str, name: str | None = None, slot=None, focus: bool = True) -> QPushButton:
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    if not focus:
        b.setFocusPolicy(Qt.NoFocus)
    if slot:
        b.clicked.connect(slot)
    return b


def clear_layout(lay) -> None:
    while lay.count():
        item = lay.takeAt(0)
        if item.widget():
            w = item.widget()
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif item.layout():
            clear_layout(item.layout())


def ask(parent, title: str, text: str, yes: str = "Oui", no: str = "Annuler") -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    y = box.addButton(yes, QMessageBox.AcceptRole)
    box.addButton(no, QMessageBox.RejectRole)
    box.exec()
    return box.clickedButton() is y


def info(parent, title: str, text: str) -> None:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.addButton("OK", QMessageBox.AcceptRole)
    box.exec()


# ============================================================================= session
class Session:
    """Une série de questions en cours (révision ou interro blanche)."""

    def __init__(self, mode: str, questions: list, chapters: list, minutes: int = 0, label: str = "",
                 nav: str = ""):
        self.mode = mode  # "train" | "exam"
        self.nav = nav  # écran du menu à garder en surbrillance ("annales", "series"), sinon train/exam
        self.label = label  # ex. « Déjà tombées » (titre affiché pendant la séance)
        rng = random.Random()
        self.items = [(q, core.shuffled_view(q, rng)) for q in questions]
        self.checked = [set() for _ in questions]
        self.results: list = [None] * len(questions)
        self.chapters = chapters
        self.minutes = minutes
        self.started = time.time()
        self.finished = False
        self.index = 0

    def __len__(self):
        return len(self.items)

    def grade(self, i: int) -> dict:
        self.results[i] = core.grade_question(self.items[i][0], self.checked[i])
        return self.results[i]


# ============================================================================= pages
class Page(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.store: Store = win.store
        self.setObjectName("page")

    def refresh(self):
        pass


def header(title: str, subtitle: str = "") -> QVBoxLayout:
    lay = QVBoxLayout()
    lay.setSpacing(2)
    lay.addWidget(label(title, "h1"))
    if subtitle:
        lay.addWidget(label(subtitle, "muted", wrap=True))
    return lay


# ----------------------------------------------------------------------------- accueil
class DashboardPage(Page):
    def __init__(self, win):
        super().__init__(win)
        inner = QWidget()
        inner.setObjectName("page")
        self.lay = QVBoxLayout(inner)
        self.lay.setContentsMargins(32, 28, 32, 28)
        self.lay.setSpacing(18)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(page_scroll(inner))

    def refresh(self):
        clear_layout(self.lay)
        s = self.store
        summ = core.summary(s.questions, s.stats)
        hour = datetime.now().hour
        hello = "Bonsoir" if hour >= 18 or hour < 5 else "Bonjour"
        self.lay.addLayout(header(f"{hello} 👋", f"{s.db.get('course', '')} · {date_fr(datetime.now())}"))

        # chiffres clés
        exams = [h for h in s.history if h["mode"] == "exam"]
        row = QHBoxLayout()
        row.setSpacing(12)
        for value, cap, col in (
            (f"{summ['seen']}/{summ['total']}", "questions vues", None),
            (str(summ["mastered"]), "maîtrisées (boîte 4+)", C["ok"]),
            (str(summ["to_review"]), "à revoir aujourd'hui", C["warn"] if summ["to_review"] else None),
            (core.fmt_note(exams[-1]["on20"]) + "/20" if exams else "—", "dernière interro blanche",
             (C["ok"] if exams and exams[-1]["on20"] >= 10 else C["bad"]) if exams else None),
        ):
            f, _ = kpi(value, cap, col)
            row.addWidget(f, 1)
        self.lay.addLayout(row)

        # actions
        pool = [q for q in s.questions if core.priority(s.stats.get(q["id"])) <= 1]
        actions = QHBoxLayout()
        actions.setSpacing(10)
        b1 = button(f"⟲  Réviser ce qui est à revoir ({len(pool)})", "primary",
                    lambda: self.win.start_session("train", core.pick(pool, s.stats, 10), []))
        b1.setEnabled(bool(pool))
        if not pool:
            b1.setToolTip("Rien à revoir pour l'instant : fais une révision ou une interro blanche.")
        actions.addWidget(b1)
        n = s.settings["train_count"]
        actions.addWidget(button(f"▶  Révision rapide ({n} questions)", None,
                                 lambda: self.win.start_session("train", core.pick(s.questions, s.stats, n), [])))
        actions.addWidget(button("⏱  Lancer une interro blanche", None, lambda: self.win.go("exam")))
        actions.addStretch(1)
        self.lay.addLayout(actions)

        # chapitres + notes
        grid = QHBoxLayout()
        grid.setSpacing(14)
        f, lay = card()
        lay.addWidget(label("Réussite par chapitre", "h2"))
        lay.addWidget(label("Clique sur un chapitre pour le réviser.", "muted"))
        bars = ChapterBars()
        stats = core.chapter_stats(s.questions, s.stats)
        bars.set_rows([(code, s.chapters.get(code, code), st["rate"], st["seen"], st["questions"])
                       for code, st in sorted(stats.items())])
        bars.clicked.connect(self._train_chapter)
        lay.addWidget(bars)
        lay.addStretch(1)
        grid.addWidget(f, 3)

        right = QVBoxLayout()
        right.setSpacing(14)
        f2, lay2 = card()
        lay2.addWidget(label("Notes aux interros blanches", "h2"))
        spark = Sparkline()
        spark.set_values([h["on20"] for h in exams])
        lay2.addWidget(spark)
        right.addWidget(f2)
        f3, lay3 = card()
        lay3.addWidget(label("Tes pièges", "h2"))
        weak = core.weakest(s.questions, s.stats, 4)
        if not weak:
            lay3.addWidget(label("Aucune erreur enregistrée pour l'instant.", "muted"))
        for q in weak:
            c = s.stats[q["id"]]
            t = label(f"<span style='color:{C['bad']}; font-family:Consolas'>{c['wrong']}✗/{c['seen']}</span>"
                      f"&nbsp;&nbsp;{html_text(core.strip_html(q['stem'])[:90])}", rich=True, wrap=True)
            lay3.addWidget(t)
        right.addWidget(f3)
        right.addStretch(1)
        grid.addLayout(right, 2)
        self.lay.addLayout(grid)

        # dernières séances
        f4, lay4 = card()
        lay4.addWidget(label("Dernières séances", "h2"))
        if not s.history:
            lay4.addWidget(label("Aucune séance pour l'instant. Lance une révision rapide pour commencer.", "muted"))
        for h in reversed(s.history[-5:]):
            kind = "Interro blanche" if h["mode"] == "exam" else "Révision"
            if h.get("label"):
                kind += f" · {html_text(h['label'])}"
            color = C["ok"] if h["on20"] >= 10 else C["bad"]
            lay4.addWidget(label(
                f"<span style='font-family:Consolas; color:{C['muted']}'>{fmt_date(h['date'])}</span>&nbsp;&nbsp;"
                f"{kind} · {h['ok']}/{h['count']} justes · "
                f"<b style='color:{color}'>{core.fmt_note(h['on20'])}/20</b>"
                f"<span style='color:{C['muted']}'> · {fmt_time(h['seconds'])}</span>", rich=True))
        self.lay.addWidget(f4)
        self.lay.addStretch(1)

    def _train_chapter(self, code):
        pool = core.filter_questions(self.store.questions, [code])
        self.win.start_session("train", core.pick(pool, self.store.stats, self.store.settings["train_count"]), [code])


# ----------------------------------------------------------------------- configuration
class SetupPage(Page):
    """Choix des chapitres et du nombre de questions (révision ou interro blanche)."""

    def __init__(self, win, mode: str):
        super().__init__(win)
        self.mode = mode
        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 28, 32, 28)
        lay.setSpacing(16)
        if mode == "exam":
            lay.addLayout(header("Interro blanche",
                                 "Comme le jour J : temps limité, aucune correction avant la fin, note sur 20."))
        else:
            lay.addLayout(header("Réviser",
                                 "Correction après chaque question, avec l'explication de chaque case. "
                                 "Les questions que tu rates reviennent en priorité."))
        f, cl = card()
        top = QHBoxLayout()
        top.addWidget(label("Chapitres", "h2"))
        top.addStretch(1)
        top.addWidget(button("Tout", "ghost", lambda: self._all(True)))
        top.addWidget(button("Aucun", "ghost", lambda: self._all(False)))
        cl.addLayout(top)
        self.chap_box = QGridLayout()
        self.chap_box.setHorizontalSpacing(24)
        self.chap_box.setVerticalSpacing(8)
        cl.addLayout(self.chap_box)
        lay.addWidget(f)

        f2, ol = card()
        ol.addWidget(label("Options", "h2"))
        form = QGridLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        self.count = QSpinBox()
        self.count.setRange(1, 500)
        form.addWidget(label("Nombre de questions"), 0, 0)
        form.addWidget(self.count, 0, 1)
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 300)
        self.minutes.setSuffix(" min")
        if mode == "exam":
            form.addWidget(label("Durée"), 1, 0)
            form.addWidget(self.minutes, 1, 1)
        self.annales = QCheckBox("Annales seulement (questions déjà tombées)")
        form.addWidget(self.annales, 2, 0, 1, 2)
        self.prio = QCheckBox("Priorité aux questions ratées et à revoir")
        self.prio.setChecked(True)
        form.addWidget(self.prio, 3, 0, 1, 2)
        form.setColumnStretch(2, 1)
        ol.addLayout(form)
        lay.addWidget(f2)
        for w in (self.annales,):
            w.toggled.connect(self._update)

        bottom = QHBoxLayout()
        self.avail = label("", "mono")
        bottom.addWidget(self.avail)
        bottom.addStretch(1)
        self.go_btn = button("Commencer l'interro  ⏱" if mode == "exam" else "Commencer  ▶", "primary", self._start)
        bottom.addWidget(self.go_btn)
        lay.addLayout(bottom)
        lay.addStretch(1)
        self.checks: dict[str, QCheckBox] = {}

    def refresh(self):
        clear_layout(self.chap_box)
        old = {k: c.isChecked() for k, c in self.checks.items()}
        self.checks = {}
        counts: dict[str, int] = {}
        for q in self.store.questions:
            counts[q["chapter"]] = counts.get(q["chapter"], 0) + 1
        for i, (code, name) in enumerate(sorted(self.store.chapters.items())):
            cb = QCheckBox(f"{code} · {name}  ({counts.get(code, 0)})")
            cb.setChecked(old.get(code, True))
            cb.toggled.connect(self._update)
            self.checks[code] = cb
            self.chap_box.addWidget(cb, i // 2, i % 2)
        st = self.store.settings
        if self.mode == "exam":
            self.count.setValue(st["exam_count"])
            self.minutes.setValue(st["exam_minutes"])
        else:
            self.count.setValue(st["train_count"])
        self._update()

    def _all(self, on):
        for c in self.checks.values():
            c.setChecked(on)

    def _pool(self):
        chapters = [k for k, c in self.checks.items() if c.isChecked()]
        return chapters, core.filter_questions(self.store.questions, chapters, self.annales.isChecked())

    def _update(self):
        chapters, pool = self._pool()
        self.avail.setText(f"{len(pool)} question(s) disponible(s)")
        self.go_btn.setEnabled(bool(pool) and bool(chapters))

    def _start(self):
        chapters, pool = self._pool()
        n = min(self.count.value(), len(pool))
        st = self.store.settings
        if self.mode == "exam":
            st["exam_count"], st["exam_minutes"] = self.count.value(), self.minutes.value()
        else:
            st["train_count"] = self.count.value()
        self.store.save_progress()
        qs = core.pick(pool, self.store.stats, n, prioritize=self.prio.isChecked())
        self.win.start_session(self.mode, qs, chapters, self.minutes.value() if self.mode == "exam" else 0)


# ----------------------------------------------------------------------------- séance
class SessionPage(Page):
    finished = Signal()

    def __init__(self, win):
        super().__init__(win)
        self.session: Session | None = None
        self.setFocusPolicy(Qt.StrongFocus)
        root = QHBoxLayout(self)
        root.setContentsMargins(32, 22, 24, 22)
        root.setSpacing(20)

        main = QVBoxLayout()
        main.setSpacing(12)
        top = QHBoxLayout()
        self.title = label("", "h2")
        top.addWidget(self.title)
        top.addStretch(1)
        self.counter = label("", "mono")
        top.addWidget(self.counter)
        self.timer_lbl = label("", "timer")
        top.addWidget(self.timer_lbl)
        main.addLayout(top)
        self.bar = QFrame()
        self.bar.setFixedHeight(3)
        self.bar_fill = QFrame(self.bar)
        self.bar_fill.setStyleSheet(f"background: {C['accent']};")
        self.bar.setStyleSheet(f"background: {C['line']};")
        main.addWidget(self.bar)

        self.view = QuestionView()
        self.view.changed.connect(self._changed)
        inner = QWidget()
        inner.setObjectName("page")
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 6, 12, 6)
        il.addWidget(self.view)
        self.scroll = page_scroll(inner)
        main.addWidget(self.scroll, 1)

        bottom = QHBoxLayout()
        self.keys = label("", "mono")
        bottom.addWidget(self.keys)
        bottom.addStretch(1)
        self.prev_btn = button("←  Précédente", None, self._prev, focus=False)
        self.next_btn = button("Suivante  →", None, self._next, focus=False)
        self.main_btn = button("", "primary", self._main_action, focus=False)
        for b in (self.prev_btn, self.next_btn, self.main_btn):
            bottom.addWidget(b)
        main.addLayout(bottom)
        root.addLayout(main, 1)

        # panneau latéral (examen) : grille des questions
        self.side, sl = card(margins=(14, 14, 14, 14))
        self.side.setFixedWidth(250)
        sl.addWidget(label("Copie", "h2"))
        self.side_info = label("", "muted", wrap=True)
        sl.addWidget(self.side_info)
        self.grid = QGridLayout()
        self.grid.setSpacing(6)
        sl.addLayout(self.grid)
        sl.addStretch(1)
        self.submit_btn = button("Rendre la copie", "primary", self._submit, focus=False)
        sl.addWidget(self.submit_btn)
        root.addWidget(self.side)
        self.cells: list[QPushButton] = []

        self.clock = QTimer(self)
        self.clock.setInterval(1000)
        self.clock.timeout.connect(self._tick)

        ctx = Qt.WidgetWithChildrenShortcut
        for i, key in enumerate("ABCDEFGH"):
            sc = QShortcut(QKeySequence(key), self, context=ctx)
            sc.activated.connect(lambda i=i: self.view.toggle_position(i))
        for key in (Qt.Key_Return, Qt.Key_Enter):
            QShortcut(QKeySequence(key), self, context=ctx).activated.connect(self._main_action_key)
        QShortcut(QKeySequence(Qt.Key_Right), self, context=ctx).activated.connect(self._next)
        QShortcut(QKeySequence(Qt.Key_Left), self, context=ctx).activated.connect(self._prev)

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self._update_bar()

    # ------------------------------------------------------------ démarrage
    def start(self, session: Session):
        self.session = session
        exam = session.mode == "exam"
        title = "Interro blanche" if exam else "Révision"
        self.title.setText(f"{title} · {session.label}" if session.label else title)
        self.side.setVisible(exam)
        self.prev_btn.setVisible(exam)
        self.next_btn.setVisible(exam)
        self.timer_lbl.setVisible(exam)
        self.keys.setText("A–H : cocher   ⏎ : " + ("question suivante" if exam else "valider / suivante")
                          + ("   ← → : naviguer" if exam else ""))
        clear_layout(self.grid)
        self.cells = []
        if exam:
            for i in range(len(session)):
                c = button(str(i + 1), "cell", lambda _=False, i=i: self._goto(i), focus=False)
                self.grid.addWidget(c, i // 5, i % 5)
                self.cells.append(c)
            self.remaining = session.minutes * 60
            self.end_at = time.time() + self.remaining
            self.clock.start()
            self._tick()
        self._show(0)
        self.setFocus()

    # ------------------------------------------------------------ affichage
    def _show(self, i: int):
        s = self.session
        s.index = i
        q, order = s.items[i]
        self.view.show_question(q, order, s.checked[i], self.store.chapters.get(q["chapter"], ""))
        if s.mode == "train" and s.results[i] is not None:
            self.view.show_correction(s.results[i])
        self.counter.setText(f"Question {i + 1} / {len(s)}")
        self.scroll.verticalScrollBar().setValue(0)
        self._update_buttons()
        self._update_bar()
        self.setFocus()

    def _update_bar(self):
        s = self.session
        if not s:
            return
        done = sum(1 for r in s.results if r is not None) if s.mode == "train" else sum(1 for c in s.checked if c)
        self.bar_fill.setGeometry(0, 0, int(self.bar.width() * done / max(1, len(s))), 3)

    def _update_buttons(self):
        s = self.session
        i = s.index
        if s.mode == "train":
            if s.results[i] is None:
                self.main_btn.setText("Valider  ⏎")
            elif i + 1 < len(s):
                self.main_btn.setText("Question suivante  →")
            else:
                self.main_btn.setText("Voir le résultat  ⏎")
            ok = sum(1 for r in s.results if r and r["ok"])
            done = sum(1 for r in s.results if r)
            self.side_info.setText("")
            self.counter.setText(f"Question {i + 1} / {len(s)}   ·   {ok}/{done} justes")
        else:
            self.main_btn.setVisible(False)
            self.prev_btn.setEnabled(i > 0)
            self.next_btn.setEnabled(i + 1 < len(s))
            answered = 0
            for k, c in enumerate(self.cells):
                c.setProperty("answered", bool(s.checked[k]))
                c.setProperty("current", k == i)
                answered += bool(s.checked[k])
                repolish(c)
            self.side_info.setText(f"{answered}/{len(s)} question(s) avec au moins une case cochée.\n"
                                   "Une question sans case cochée compte comme « aucune bonne réponse ».")
        if s.mode == "train":
            self.main_btn.setVisible(True)

    def _changed(self):
        if self.session and self.session.mode == "exam":
            self._update_buttons()
            self._update_bar()

    # ------------------------------------------------------------ actions
    def _main_action_key(self):
        if self.session and self.session.mode == "exam":
            self._next()
        else:
            self._main_action()

    def _main_action(self):
        s = self.session
        if not s or s.finished or s.mode != "train":
            return
        i = s.index
        if s.results[i] is None:
            r = s.grade(i)
            self.store.record_answer(s.items[i][0]["id"], r["ok"])
            self.store.save_progress()
            self.view.show_correction(r)
            self._update_buttons()
            self._update_bar()
        elif i + 1 < len(s):
            self._show(i + 1)
        else:
            self._finish()

    def _goto(self, i):
        if self.session:
            self._show(i)

    def _next(self):
        s = self.session
        if s and s.mode == "exam" and s.index + 1 < len(s):
            self._show(s.index + 1)

    def _prev(self):
        s = self.session
        if s and s.mode == "exam" and s.index > 0:
            self._show(s.index - 1)

    def _tick(self):
        left = int(round(self.end_at - time.time()))
        self.timer_lbl.setText("⏱ " + fmt_time(left))
        level = "low" if left <= 60 else "warn" if left <= 300 else ""
        if self.timer_lbl.property("level") != level:
            self.timer_lbl.setProperty("level", level)
            repolish(self.timer_lbl)
        if left <= 0:
            self.clock.stop()
            info(self, "Temps écoulé", "Le temps est écoulé : ta copie est ramassée.")
            self._finish()

    def _submit(self):
        s = self.session
        empty = sum(1 for c in s.checked if not c)
        msg = "Rendre la copie maintenant ?"
        if empty:
            msg += f"\n\n{empty} question(s) sans aucune case cochée."
        if ask(self, "Rendre la copie", msg, "Rendre la copie", "Continuer"):
            self._finish()

    def _finish(self):
        s = self.session
        if not s or s.finished:
            return
        self.clock.stop()
        s.finished = True
        if s.mode == "exam":
            for i in range(len(s)):
                r = s.grade(i)
                self.store.record_answer(s.items[i][0]["id"], r["ok"])
        results = [r if r is not None else s.grade(i) for i, r in enumerate(s.results)]
        seconds = time.time() - s.started
        self.store.record_session(s.mode, results, s.chapters, seconds, s.label)
        self.win.show_results(s, seconds)

    def abandon(self):
        self.clock.stop()
        self.session = None


# ----------------------------------------------------------------------------- résultat
class ResultPage(Page):
    def __init__(self, win):
        super().__init__(win)
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 24, 32, 24)
        root.setSpacing(14)
        top = QHBoxLayout()
        top.setSpacing(24)
        self.note = label("", "big")
        top.addWidget(self.note)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.verdict = label("", "h2", wrap=True)
        self.detail = label("", "muted", wrap=True)
        col.addStretch(1)
        col.addWidget(self.verdict)
        col.addWidget(self.detail)
        col.addStretch(1)
        top.addLayout(col, 1)
        btns = QVBoxLayout()
        self.redo_btn = button("⟲  Réviser mes erreurs", "primary", self._redo)
        btns.addWidget(self.redo_btn)
        btns.addWidget(button("Retour à l'accueil", None, lambda: self.win.go("home")))
        top.addLayout(btns)
        root.addLayout(top)

        split = QSplitter(Qt.Horizontal)
        self.list = QListWidget()
        self.list.setMinimumWidth(260)
        self.list.currentRowChanged.connect(self._select)
        split.addWidget(self.list)
        self.view = QuestionView()
        inner = QWidget()
        inner.setObjectName("page")
        il = QVBoxLayout(inner)
        il.setContentsMargins(18, 4, 12, 4)
        il.addWidget(self.view)
        split.addWidget(page_scroll(inner))
        split.setStretchFactor(1, 1)
        split.setSizes([300, 800])
        root.addWidget(split, 1)
        self.session: Session | None = None

    def show_session(self, s: Session, seconds: float):
        self.session = s
        results = [r for r in s.results]
        sc = core.score_quiz(results, self.store.scheme())
        on20 = sc["on20"]
        color = C["ok"] if on20 >= 10 else C["bad"]
        self.note.setText(f"{core.fmt_note(on20)}<span style='font-size:18pt; color:{C['muted']}'>/20</span>")
        self.note.setTextFormat(Qt.RichText)
        self.note.setStyleSheet(f"color: {color};")
        if on20 >= 16:
            v = "Excellent, c'est maîtrisé."
        elif on20 >= 12:
            v = "Solide. Encore un effort sur les pièges."
        elif on20 >= 10:
            v = "Juste la moyenne : revois tes erreurs."
        else:
            v = "À retravailler : les erreurs sont dans ta file de révision."
        self.verdict.setText(("Interro blanche — " if s.mode == "exam" else "Révision — ") + v)
        chap = core.by_chapter([q for q, _ in s.items], s.results)
        parts = []
        for ch, ok, n in chap:
            col = C["ok"] if ok == n else C["bad"] if ok / n < 0.5 else C["warn"]
            parts.append(f"<span style='color:{col}'>{html_text(ch)} {ok}/{n}</span>")
        self.detail.setTextFormat(Qt.RichText)
        self.detail.setText(
            f"{sc['ok_count']}/{sc['count']} questions entièrement justes · {core.fmt_note(sc['total'])} point(s) "
            f"sur {sc['max']} · durée {fmt_time(seconds)} · barème : {html_text(self.store.scheme()['label'])}"
            + (f"<br>Par chapitre : {' · '.join(parts)}" if len(chap) > 1 else ""))
        self.list.blockSignals(True)
        self.list.clear()
        for i, (q, _) in enumerate(s.items):
            r = s.results[i]
            mark = "✓" if r["ok"] else "✗"
            it = QListWidgetItem(f"{mark}  {i + 1:02d}  {core.strip_html(q['stem'])[:60]}")
            it.setForeground(QColor(C["ok"] if r["ok"] else C["bad"]))
            self.list.addItem(it)
        self.list.blockSignals(False)
        wrong = [i for i, r in enumerate(s.results) if not r["ok"]]
        self.redo_btn.setEnabled(bool(wrong))
        self.redo_btn.setText(f"⟲  Réviser mes erreurs ({len(wrong)})")
        self.list.setCurrentRow(wrong[0] if wrong else 0)

    def _select(self, i):
        s = self.session
        if s is None or i < 0:
            return
        q, order = s.items[i]
        self.view.show_question(q, order, set(s.checked[i]), self.store.chapters.get(q["chapter"], ""),
                                number=f"#{i + 1}")
        self.view.show_correction(s.results[i])

    def _redo(self):
        s = self.session
        qs = [q for (q, _), r in zip(s.items, s.results) if not r["ok"]]
        if qs:
            self.win.start_session("train", qs, s.chapters, label=s.label, nav=s.nav)


# ----------------------------------------------------------------------------- cours
class CoursPage(Page):
    """Une fiche de cours à lire par chapitre, avec accès direct à l'entraînement du chapitre."""

    def __init__(self, win):
        super().__init__(win)
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 28, 32, 22)
        root.setSpacing(14)
        root.addLayout(header("Cours", "L'essentiel à savoir, chapitre par chapitre. "
                                       "★ = déjà tombé à une interro."))
        split = QSplitter(Qt.Horizontal)
        self.list = QListWidget()
        self.list.setMinimumWidth(250)
        self.list.currentRowChanged.connect(self._select)
        split.addWidget(self.list)
        inner = QWidget()
        inner.setObjectName("page")
        self.lay = QVBoxLayout(inner)
        self.lay.setContentsMargins(20, 0, 14, 10)
        self.lay.setSpacing(14)
        self.scroll = page_scroll(inner)
        split.addWidget(self.scroll)
        split.setStretchFactor(1, 1)
        split.setSizes([270, 870])
        root.addWidget(split, 1)
        self.codes: list = []
        self.data: dict = {}

    def refresh(self):
        self.data = self.store.fiches()
        keep = self.codes[self.list.currentRow()] if 0 <= self.list.currentRow() < len(self.codes) else None
        self.codes = sorted(set(self.store.chapters) | set(self.data))
        self.list.blockSignals(True)
        self.list.clear()
        for code in self.codes:
            it = QListWidgetItem(f"{code} · {self.store.chapters.get(code, code)}")
            if code not in self.data:
                it.setForeground(QColor(C["faint"]))
                it.setToolTip("Pas encore de fiche pour ce chapitre.")
            self.list.addItem(it)
        self.list.blockSignals(False)
        if self.codes:
            self.list.setCurrentRow(self.codes.index(keep) if keep in self.codes else 0)
            self._select(self.list.currentRow())

    def _select(self, row: int):
        if row < 0 or row >= len(self.codes):
            return
        code = self.codes[row]
        clear_layout(self.lay)
        fiche = self.data.get(code) or {}
        pool = core.filter_questions(self.store.questions, [code])
        ann = core.annales(self.store.questions, [code])

        self.lay.addWidget(label(f"{code} · {self.store.chapters.get(code, code)}", "h1", wrap=True))
        if fiche.get("intro"):
            self.lay.addWidget(label(fiche["intro"], "muted", wrap=True))
        acts = QHBoxLayout()
        acts.setSpacing(10)
        b1 = button(f"▶  M'entraîner sur ce chapitre ({len(pool)})", "primary",
                    lambda: self.win.start_session(
                        "train", core.pick(pool, self.store.stats, self.store.settings["train_count"]), [code]))
        b1.setEnabled(bool(pool))
        acts.addWidget(b1)
        b2 = button(f"★  Ses questions déjà tombées ({len(ann)})", None,
                    lambda: self.win.pages["annales"].show_chapter(code))
        b2.setEnabled(bool(ann))
        acts.addWidget(b2)
        acts.addStretch(1)
        self.lay.addLayout(acts)

        sections = fiche.get("sections") or []
        if not sections:
            self.lay.addWidget(label("Pas encore de fiche pour ce chapitre. Tu peux en écrire une dans le fichier "
                                     "cours.json (Réglages → Ouvrir le dossier).", "muted", wrap=True))
        for sec in sections:
            f, cl = card()
            cl.setSpacing(9)
            cl.addWidget(label(html_text(sec.get("title", "")), "h2", rich=True, wrap=True))
            for pt in sec.get("points") or []:
                star = (f"&nbsp;&nbsp;<span style='color:{C['warn']}; font-size:9pt'>★ déjà tombé</span>"
                        if pt.get("annale") else "")
                cl.addWidget(label(f"<span style='color:{C['accent']}'>▸</span>&nbsp; {html_text(pt.get('text', ''))}"
                                   f"{star}", rich=True, wrap=True))
            self.lay.addWidget(f)
        self.lay.addStretch(1)
        self.scroll.verticalScrollBar().setValue(0)


# ----------------------------------------------------------------------------- QCM prêts
class SeriesPage(Page):
    """QCM tout prêts de la matière (ex. « le QCM de 25 », « Tout AD », « Grand QCM »)."""

    def __init__(self, win):
        super().__init__(win)
        inner = QWidget()
        inner.setObjectName("page")
        self.lay = QVBoxLayout(inner)
        self.lay.setContentsMargins(32, 28, 32, 28)
        self.lay.setSpacing(14)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(page_scroll(inner))

    def refresh(self):
        clear_layout(self.lay)
        self.lay.addLayout(header("QCM prêts",
                                  "Des séries toutes faites. « M'entraîner » : correction après chaque question. "
                                  "« En interro » : chronométré (1 min par question), correction à la fin. "
                                  "L'ordre des questions et des cases change à chaque fois."))
        series = self.store.series()
        if not series:
            self.lay.addWidget(label("Pas de QCM prêt pour cette matière.", "muted"))
        for spec, qs in series:
            f, cl = card()
            top = QHBoxLayout()
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(label(spec["title"], "h2", wrap=True))
            col.addWidget(label(spec.get("desc", ""), "muted", wrap=True))
            last = next((h for h in reversed(self.store.history) if h.get("label") == spec["title"]), None)
            if last:
                color = C["ok"] if last["on20"] >= 10 else C["bad"]
                kind = "interro" if last["mode"] == "exam" else "entraînement"
                col.addWidget(label(f"Dernière fois ({kind}, {fmt_date(last['date'])}) : "
                                    f"<b style='color:{color}'>{core.fmt_note(last['on20'])}/20</b> · "
                                    f"{last['ok']}/{last['count']} justes", "mono", rich=True))
            top.addLayout(col, 1)
            top.addWidget(label(f"{len(qs)} questions", "mono"))
            cl.addLayout(top)
            btns = QHBoxLayout()
            b1 = button("▶  M'entraîner", "primary", lambda _=False, sp=spec, q=qs: self._start("train", sp, q))
            b2 = button("⏱  En interro", None, lambda _=False, sp=spec, q=qs: self._start("exam", sp, q))
            for b in (b1, b2):
                b.setEnabled(bool(qs))
                btns.addWidget(b)
            btns.addStretch(1)
            cl.addLayout(btns)
            self.lay.addWidget(f)
        self.lay.addStretch(1)

    def _start(self, mode: str, spec: dict, qs: list):
        qs = random.sample(qs, len(qs))
        chapters = sorted({q["chapter"] for q in qs})
        self.win.start_session(mode, qs, chapters, len(qs) if mode == "exam" else 0, label=spec["title"],
                               nav="series")


# ----------------------------------------------------------------------------- déjà tombées
class AnnalesPage(Page):
    """Toutes les questions déjà tombées aux interros, en QCM : une par une, ou toutes à la suite."""

    def __init__(self, win):
        super().__init__(win)
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 28, 32, 22)
        root.setSpacing(14)
        root.addLayout(header("Questions déjà tombées",
                              "Toutes les questions des annales, classées par chapitre. Clique sur une question "
                              "pour y répondre, ou fais-les toutes à la suite."))

        top = QHBoxLayout()
        top.setSpacing(10)
        self.chapter = QComboBox()
        self.chapter.setMinimumWidth(280)
        self.chapter.currentIndexChanged.connect(self._fill)
        top.addWidget(self.chapter)
        self.score_lbl = label("", "mono")
        top.addWidget(self.score_lbl)
        top.addStretch(1)
        self.series_btn = button("", "primary", lambda: self._series("train"))
        self.exam_btn = button("", None, lambda: self._series("exam"))
        top.addWidget(self.series_btn)
        top.addWidget(self.exam_btn)
        root.addLayout(top)

        split = QSplitter(Qt.Horizontal)
        self.list = QListWidget()
        self.list.setMinimumWidth(300)
        self.list.currentRowChanged.connect(self._select)
        split.addWidget(self.list)

        right = QWidget()
        right.setObjectName("page")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(18, 0, 0, 0)
        rl.setSpacing(10)
        self.view = QuestionView()
        self.view.changed.connect(self._changed)
        inner = QWidget()
        inner.setObjectName("page")
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 4, 12, 4)
        il.addWidget(self.view)
        self.scroll = page_scroll(inner)
        rl.addWidget(self.scroll, 1)
        bottom = QHBoxLayout()
        self.keys = label("A–H : cocher   ⏎ : vérifier / suivante", "mono")
        bottom.addWidget(self.keys)
        bottom.addStretch(1)
        self.retry_btn = button("⟲  Recommencer", None, self._retry, focus=False)
        self.check_btn = button("", "primary", self._main_action, focus=False)
        bottom.addWidget(self.retry_btn)
        bottom.addWidget(self.check_btn)
        rl.addLayout(bottom)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([340, 800])
        root.addWidget(split, 1)

        self.empty = label("Aucune question n'est marquée « annale ». Dans l'écran Questions, coche "
                           "« Annale (déjà tombée) » sur les questions concernées.", "muted", wrap=True)
        root.addWidget(self.empty)

        self.questions: list = []   # questions affichées (ordre de la liste, sans les titres)
        self.rows: list = []        # ligne de la liste -> index dans self.questions (None = titre)
        self.orders: dict = {}      # id -> ordre des propositions (mélangé une fois par visite)
        self.checked: dict = {}     # id -> cases cochées
        self.results: dict = {}     # id -> correction de cet essai
        self.current = None

        ctx = Qt.WidgetWithChildrenShortcut
        for i, key in enumerate("ABCDEFGH"):
            QShortcut(QKeySequence(key), self, context=ctx).activated.connect(
                lambda i=i: self.view.toggle_position(i) if self.current is not None else None)
        for key in (Qt.Key_Return, Qt.Key_Enter):
            QShortcut(QKeySequence(key), self, context=ctx).activated.connect(self._main_action)

    # ------------------------------------------------------------ remplissage
    def refresh(self):
        all_ann = core.annales(self.store.questions)
        counts: dict = {}
        for q in all_ann:
            counts[q["chapter"]] = counts.get(q["chapter"], 0) + 1
        keep = self.chapter.currentData()
        self.chapter.blockSignals(True)
        self.chapter.clear()
        self.chapter.addItem(f"Tous les chapitres  ({len(all_ann)})", None)
        for code in sorted(counts):
            self.chapter.addItem(f"{code} · {self.store.chapters.get(code, code)}  ({counts[code]})", code)
        i = self.chapter.findData(keep)
        self.chapter.setCurrentIndex(i if i >= 0 else 0)
        self.chapter.blockSignals(False)
        self.orders, self.checked, self.results = {}, {}, {}
        self._fill()

    def _fill(self, *_):
        code = self.chapter.currentData()
        self.questions = core.annales(self.store.questions, [code] if code else None)
        n = len(self.questions)
        has = bool(n)
        self.empty.setVisible(not has)
        for w in (self.list, self.view, self.check_btn, self.retry_btn, self.keys):
            w.setVisible(has)
        self.series_btn.setText(f"▶  Tout faire à la suite ({n})")
        self.exam_btn.setText("⏱  En interro blanche")
        self.series_btn.setEnabled(has)
        self.exam_btn.setEnabled(has)
        self.list.blockSignals(True)
        self.list.clear()
        self.rows = []
        last_ch = None
        first = None
        for k, q in enumerate(self.questions):
            if q["chapter"] != last_ch:
                last_ch = q["chapter"]
                t = QListWidgetItem(f"{q['chapter']} · {self.store.chapters.get(q['chapter'], '')}".upper())
                t.setFlags(Qt.NoItemFlags)
                t.setForeground(QColor(C["accent2"]))
                f = t.font()
                f.setBold(True)
                t.setFont(f)
                self.list.addItem(t)
                self.rows.append(None)
            self.list.addItem(QListWidgetItem())
            self.rows.append(k)
            if first is None:
                first = len(self.rows) - 1
        for row, k in enumerate(self.rows):
            if k is not None:
                self._paint_row(row)
        self.list.blockSignals(False)
        self._update_score()
        self.current = None
        if first is not None:
            self.list.setCurrentRow(first)

    def _paint_row(self, row: int):
        q = self.questions[self.rows[row]]
        st = core.last_status(self.store.stats.get(q["id"]))
        mark, color = {"ok": ("✓", C["ok"]), "ko": ("✗", C["bad"])}.get(st, ("·", C["muted"]))
        src = f"   [{q['source']}]" if q.get("source") and q["source"] != "Annale" else ""
        it = self.list.item(row)
        it.setText(f"{mark}  {core.strip_html(q['stem'])[:70]}{src}")
        it.setForeground(QColor(color))
        it.setToolTip(core.strip_html(q["stem"]))

    def _update_score(self):
        sts = [core.last_status(self.store.stats.get(q["id"])) for q in self.questions]
        ok = sts.count("ok")
        tried = sum(1 for s in sts if s)
        self.score_lbl.setText(f"✓ {ok}/{len(self.questions)} justes")
        self.score_lbl.setToolTip(f"Au dernier essai : {ok} juste(s), {tried - ok} fausse(s), "
                                  f"{len(self.questions) - tried} jamais tentée(s).")

    # ------------------------------------------------------------ une question
    def _select(self, row: int):
        if row < 0 or row >= len(self.rows) or self.rows[row] is None:
            return
        k = self.rows[row]
        q = self.questions[k]
        self.current = k
        qid = q["id"]
        if qid not in self.orders:
            self.orders[qid] = core.shuffled_view(q, random.Random())
            self.checked[qid] = set()
        self.view.show_question(q, self.orders[qid], self.checked[qid], self.store.chapters.get(q["chapter"], ""),
                                number=f"{k + 1}/{len(self.questions)}")
        if qid in self.results:
            self.view.show_correction(self.results[qid])
        self.scroll.verticalScrollBar().setValue(0)
        self._update_buttons()
        self.setFocus()

    def _update_buttons(self):
        if self.current is None:
            return
        done = self.questions[self.current]["id"] in self.results
        last = self.current + 1 >= len(self.questions)
        self.check_btn.setText("Vérifier  ⏎" if not done else ("Terminé" if last else "Question suivante  →"))
        self.check_btn.setEnabled(not (done and last))
        self.retry_btn.setEnabled(done)

    def _changed(self):
        pass

    def _main_action(self):
        if self.current is None or not self.questions:
            return
        q = self.questions[self.current]
        qid = q["id"]
        if qid not in self.results:
            r = core.grade_question(q, self.checked[qid])
            self.results[qid] = r
            self.store.record_answer(qid, r["ok"])
            self.store.save_progress()
            self.view.show_correction(r)
            self._paint_row(self.rows.index(self.current))
            self._update_score()
            self._update_buttons()
            self.win.refresh_side()
        elif self.current + 1 < len(self.questions):
            self.list.setCurrentRow(self.rows.index(self.current + 1))

    def _retry(self):
        if self.current is None:
            return
        qid = self.questions[self.current]["id"]
        self.results.pop(qid, None)
        self.checked[qid] = set()
        self.orders[qid] = core.shuffled_view(self.questions[self.current], random.Random())
        self._select(self.list.currentRow())

    def show_chapter(self, code: str):
        """Ouvre l'écran directement sur un chapitre (depuis le Cours)."""
        self.win.go("annales")
        i = self.chapter.findData(code)
        if i >= 0:
            self.chapter.setCurrentIndex(i)

    # ------------------------------------------------------------ série complète
    def _series(self, mode: str):
        if not self.questions:
            return
        code = self.chapter.currentData()
        chapters = [code] if code else sorted({q["chapter"] for q in self.questions})
        minutes = max(1, len(self.questions)) if mode == "exam" else 0
        self.win.start_session(mode, list(self.questions), chapters, minutes, label="Déjà tombées", nav="annales")


# ----------------------------------------------------------------------------- statistiques
class StatsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        inner = QWidget()
        inner.setObjectName("page")
        self.lay = QVBoxLayout(inner)
        self.lay.setContentsMargins(32, 28, 32, 28)
        self.lay.setSpacing(16)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(page_scroll(inner))

    @staticmethod
    def _table(headers, rows, stretch_col=0) -> QTableWidget:
        t = QTableWidget(len(rows), len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionMode(QAbstractItemView.NoSelection)
        t.setFocusPolicy(Qt.NoFocus)
        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                color = None
                if isinstance(val, tuple):
                    val, color = val
                it = QTableWidgetItem(str(val))
                if color:
                    it.setForeground(QColor(color))
                t.setItem(r, c, it)
        h = t.horizontalHeader()
        for c in range(len(headers)):
            h.setSectionResizeMode(c, QHeaderView.Stretch if c == stretch_col else QHeaderView.ResizeToContents)
        t.setMinimumHeight(min(420, 34 + 30 * max(1, len(rows))))
        return t

    def refresh(self):
        clear_layout(self.lay)
        s = self.store
        summ = core.summary(s.questions, s.stats)
        self.lay.addLayout(header("Statistiques", "Ta progression question par question, enregistrée sur ce PC."))

        f, lay = card()
        lay.addWidget(label("Boîtes de révision (Leitner)", "h2"))
        lay.addWidget(label("Une bonne réponse fait monter la question d'une boîte, une erreur la renvoie en boîte 1. "
                            "Plus la boîte est haute, plus la question revient tard.", "muted", wrap=True))
        boxes = QHBoxLayout()
        names = ["jamais vues", "boîte 1", "boîte 2", "boîte 3", "boîte 4", "boîte 5"]
        for i, n in enumerate(summ["boxes"]):
            col = C["bad"] if i == 1 else C["ok"] if i >= 4 else None
            k, _ = kpi(str(n), names[i], col)
            boxes.addWidget(k)
        lay.addLayout(boxes)
        self.lay.addWidget(f)

        stats = core.chapter_stats(s.questions, s.stats)
        rows = []
        for code, st in sorted(stats.items()):
            rate = st["rate"]
            rate_txt = (f"{round(rate * 100)} %", C["ok"] if rate >= .75 else C["warn"] if rate >= .5 else C["bad"]) \
                if rate is not None else "—"
            rows.append((f"{code} · {s.chapters.get(code, code)}", st["questions"], st["seen"], st["answers"], rate_txt))
        f2, lay2 = card()
        lay2.addWidget(label("Par chapitre", "h2"))
        lay2.addWidget(self._table(["Chapitre", "Questions", "Vues", "Réponses", "Réussite"], rows))
        self.lay.addWidget(f2)

        f3, lay3 = card()
        lay3.addWidget(label("Questions les plus ratées", "h2"))
        weak = core.weakest(s.questions, s.stats, 10)
        if weak:
            lay3.addWidget(self._table(
                ["Question", "Chapitre", "Erreurs", "Vue"],
                [(core.strip_html(q["stem"])[:100], q["chapter"], (s.stats[q["id"]]["wrong"], C["bad"]),
                  s.stats[q["id"]]["seen"]) for q in weak]))
        else:
            lay3.addWidget(label("Aucune erreur enregistrée.", "muted"))
        self.lay.addWidget(f3)

        f4, lay4 = card()
        lay4.addWidget(label("Historique des séances", "h2"))
        if s.history:
            lay4.addWidget(self._table(
                ["Date", "Type", "Questions", "Justes", "Note", "Durée"],
                [(fmt_date(h["date"]), "Interro blanche" if h["mode"] == "exam" else "Révision", h["count"], h["ok"],
                  (core.fmt_note(h["on20"]) + "/20", C["ok"] if h["on20"] >= 10 else C["bad"]), fmt_time(h["seconds"]))
                 for h in reversed(s.history[-50:])], stretch_col=1))
        else:
            lay4.addWidget(label("Aucune séance pour l'instant.", "muted"))
        self.lay.addWidget(f4)
        self.lay.addStretch(1)


# ----------------------------------------------------------------------------- éditeur
class OptionEditor(QFrame):
    removed = Signal(object)
    edited = Signal()

    def __init__(self, opt: dict, n: int):
        super().__init__()
        self.setObjectName("card")
        lay = QGridLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setHorizontalSpacing(10)
        lay.setVerticalSpacing(6)
        self.num = label("", "letter")
        lay.addWidget(self.num, 0, 0)
        self.text = QLineEdit(opt.get("text", ""))
        self.text.setPlaceholderText("Proposition")
        lay.addWidget(self.text, 0, 1)
        self.correct = QCheckBox("Juste")
        self.correct.setChecked(bool(opt.get("correct")))
        self.doubtful = QCheckBox("Douteuse")
        self.doubtful.setChecked(bool(opt.get("doubtful")))
        self.doubtful.setToolTip("Discutable : ne compte ni pour ni contre.")
        lay.addWidget(self.correct, 0, 2)
        lay.addWidget(self.doubtful, 0, 3)
        lay.addWidget(button("✕", "ghost", lambda: self.removed.emit(self)), 0, 4)
        self.expl = QLineEdit(opt.get("explanation", ""))
        self.expl.setPlaceholderText("Explication (pourquoi c'est vrai ou faux)")
        lay.addWidget(self.expl, 1, 1, 1, 4)
        lay.setColumnStretch(1, 1)
        self.set_number(n)
        for w in (self.text, self.expl):
            w.textEdited.connect(self.edited)
        for w in (self.correct, self.doubtful):
            w.toggled.connect(self.edited)
        self._extra = {k: v for k, v in opt.items() if k not in ("text", "correct", "doubtful", "explanation")}

    def set_number(self, n):
        self.num.setText("ABCDEFGHIJKLMNOP"[n] if n < 16 else str(n + 1))

    def value(self) -> dict:
        return {**self._extra, "text": self.text.text().strip(), "correct": self.correct.isChecked(),
                "doubtful": self.doubtful.isChecked(), "explanation": self.expl.text().strip()}


class QuestionsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        root = QHBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(8)
        left.addWidget(label("Questions", "h1"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔎  Rechercher…")
        self.search.textChanged.connect(self._fill_list)
        left.addWidget(self.search)
        self.filter = QComboBox()
        self.filter.currentIndexChanged.connect(self._fill_list)
        left.addWidget(self.filter)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._pick)
        left.addWidget(self.list, 1)
        self.count_lbl = label("", "mono")
        left.addWidget(self.count_lbl)
        row = QHBoxLayout()
        row.addWidget(button("＋ Nouvelle", "primary", self._new))
        row.addWidget(button("Importer…", None, self._import))
        row.addWidget(button("Exporter…", None, self._export))
        left.addLayout(row)
        lw = QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(360)
        root.addWidget(lw)

        # formulaire
        form_w = QWidget()
        form_w.setObjectName("page")
        self.form = QVBoxLayout(form_w)
        self.form.setContentsMargins(4, 0, 12, 0)
        self.form.setSpacing(10)
        head = QHBoxLayout()
        self.id_lbl = label("", "pill")
        head.addWidget(self.id_lbl)
        self.dirty_lbl = label("", "mono")
        head.addWidget(self.dirty_lbl)
        head.addStretch(1)
        self.save_btn = button("Enregistrer", "primary", self._save)
        head.addWidget(self.save_btn)
        head.addWidget(button("Dupliquer", None, self._duplicate))
        head.addWidget(button("Supprimer", "danger", self._delete))
        self.form.addLayout(head)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.chapter = QComboBox()
        grid.addWidget(label("Chapitre"), 0, 0)
        ch_row = QHBoxLayout()
        ch_row.addWidget(self.chapter, 1)
        ch_row.addWidget(button("Nouveau chapitre…", "ghost", self._new_chapter))
        grid.addLayout(ch_row, 0, 1)
        self.source = QLineEdit()
        self.source.setPlaceholderText("ex. Annale 2024, Cours, TP…")
        grid.addWidget(label("Source"), 1, 0)
        grid.addWidget(self.source, 1, 1)
        self.annale = QCheckBox("Question d'annale (déjà tombée)")
        grid.addWidget(self.annale, 2, 1)
        grid.setColumnStretch(1, 1)
        self.form.addLayout(grid)
        self.form.addWidget(label("Énoncé", "h2"))
        self.stem = QPlainTextEdit()
        self.stem.setFixedHeight(70)
        self.form.addWidget(self.stem)
        self.form.addWidget(label("HTML autorisé : <code> <b> <i> <sup> <sub>", "mono"))
        self.form.addWidget(label("Propositions", "h2"))
        self.opts = QVBoxLayout()
        self.opts.setSpacing(8)
        self.form.addLayout(self.opts)
        self.form.addWidget(button("＋ Ajouter une proposition", "ghost", lambda: self._add_option({})),
                            0, Qt.AlignLeft)
        self.form.addWidget(label("À retenir (affiché après la correction)", "h2"))
        self.note = QPlainTextEdit()
        self.note.setFixedHeight(60)
        self.form.addWidget(self.note)
        self.form.addStretch(1)
        root.addWidget(page_scroll(form_w), 1)

        for w in (self.source,):
            w.textEdited.connect(self._mark_dirty)
        for w in (self.stem, self.note):
            w.textChanged.connect(self._mark_dirty)
        self.annale.toggled.connect(self._mark_dirty)
        self.chapter.currentIndexChanged.connect(self._mark_dirty)
        self.current: dict | None = None
        self.dirty = False
        self.loading = False
        self.opt_editors: list[OptionEditor] = []

    # -------------------------------------------------------------- liste
    def refresh(self):
        self.filter.blockSignals(True)
        cur = self.filter.currentData()
        self.filter.clear()
        self.filter.addItem("Tous les chapitres", None)
        for code, name in sorted(self.store.chapters.items()):
            self.filter.addItem(f"{code} · {name}", code)
        i = self.filter.findData(cur)
        self.filter.setCurrentIndex(max(0, i))
        self.filter.blockSignals(False)
        self._fill_chapters()
        self._fill_list()
        if self.current is None and self.store.questions:
            self.list.setCurrentRow(0)

    def _fill_chapters(self):
        self.chapter.blockSignals(True)
        cur = self.chapter.currentData()
        self.chapter.clear()
        for code, name in sorted(self.store.chapters.items()):
            self.chapter.addItem(f"{code} · {name}", code)
        i = self.chapter.findData(cur)
        if i >= 0:
            self.chapter.setCurrentIndex(i)
        self.chapter.blockSignals(False)

    def _fill_list(self):
        text = self.search.text().strip().lower()
        ch = self.filter.currentData()
        self.list.blockSignals(True)
        self.list.clear()
        shown = 0
        for q in self.store.questions:
            if ch and q["chapter"] != ch:
                continue
            blob = (q["stem"] + " " + " ".join(o["text"] for o in q["options"])).lower()
            if text and text not in blob:
                continue
            it = QListWidgetItem(f"{q['id']}  ·  {q['chapter']}\n{core.strip_html(q['stem'])[:80]}")
            it.setData(Qt.UserRole, q["id"])
            self.list.addItem(it)
            shown += 1
            if self.current and q["id"] == self.current["id"]:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        self.count_lbl.setText(f"{shown} / {len(self.store.questions)} question(s)")

    def _pick(self, item, previous):
        if item is None:
            return
        qid = item.data(Qt.UserRole)
        if self.current and qid == self.current["id"]:
            return
        if not self._confirm_leave():
            self.list.blockSignals(True)
            self.list.setCurrentItem(previous)
            self.list.blockSignals(False)
            return
        q = self.store.question(qid)
        if q:
            self._load(q)

    def _confirm_leave(self) -> bool:
        if not self.dirty:
            return True
        box = QMessageBox(self)
        box.setWindowTitle("Modifications non enregistrées")
        box.setText("La question en cours a été modifiée.")
        save = box.addButton("Enregistrer", QMessageBox.AcceptRole)
        drop = box.addButton("Abandonner les changements", QMessageBox.DestructiveRole)
        box.addButton("Annuler", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is save:
            return self._save()
        return box.clickedButton() is drop

    # -------------------------------------------------------------- formulaire
    def _load(self, q: dict, is_new: bool = False):
        self.loading = True
        self.current = q
        self.is_new = is_new
        self.id_lbl.setText(q["id"] + ("  (nouvelle)" if is_new else ""))
        i = self.chapter.findData(q["chapter"])
        self.chapter.setCurrentIndex(max(0, i))
        self.source.setText(q.get("source", ""))
        self.annale.setChecked(bool(q.get("is_annale")))
        self.stem.setPlainText(q.get("stem", ""))
        self.note.setPlainText(q.get("note", ""))
        for e in self.opt_editors:
            e.setParent(None)
            e.deleteLater()
        self.opt_editors = []
        for o in q["options"]:
            self._add_option(o, mark=False)
        self.loading = False
        self._set_dirty(is_new)

    def _add_option(self, opt: dict, mark: bool = True):
        e = OptionEditor(opt, len(self.opt_editors))
        e.removed.connect(self._remove_option)
        e.edited.connect(self._mark_dirty)
        self.opts.addWidget(e)
        self.opt_editors.append(e)
        if mark:
            self._mark_dirty()
            e.text.setFocus()

    def _remove_option(self, e):
        self.opt_editors.remove(e)
        e.setParent(None)
        e.deleteLater()
        for n, x in enumerate(self.opt_editors):
            x.set_number(n)
        self._mark_dirty()

    def _mark_dirty(self, *_):
        if not self.loading and self.current is not None:
            self._set_dirty(True)

    def _set_dirty(self, on: bool):
        self.dirty = on
        self.dirty_lbl.setText("● modifiée" if on else "")
        self.dirty_lbl.setStyleSheet(f"color: {C['warn']};" if on else "")

    def _collect(self) -> dict | None:
        stem = self.stem.toPlainText().strip()
        opts = [e.value() for e in self.opt_editors]
        opts = [o for o in opts if o["text"]]
        if not stem:
            info(self, "Question incomplète", "L'énoncé est vide.")
            return None
        if not opts:
            info(self, "Question incomplète", "Ajoute au moins une proposition.")
            return None
        if not self.chapter.currentData():
            info(self, "Question incomplète", "Choisis un chapitre (ou crée-en un).")
            return None
        q = dict(self.current)
        q.update({"chapter": self.chapter.currentData(), "source": self.source.text().strip(),
                  "is_annale": self.annale.isChecked(), "stem": stem, "note": self.note.toPlainText().strip(),
                  "options": opts})
        return q

    def _save(self) -> bool:
        if self.current is None:
            return True
        q = self._collect()
        if q is None:
            return False
        qs = self.store.questions
        idx = next((i for i, x in enumerate(qs) if x["id"] == q["id"]), None)
        if idx is None:
            qs.append(q)
        else:
            qs[idx] = q
        self.store.save_questions()
        self.current = q
        self.is_new = False
        self.id_lbl.setText(q["id"])
        self._set_dirty(False)
        self._fill_list()
        self.win.status(f"Question {q['id']} enregistrée.")
        return True

    def _new(self):
        if not self._confirm_leave():
            return
        ch = self.filter.currentData() or self.chapter.currentData() or next(iter(sorted(self.store.chapters)), "divers")
        q = {"id": core.next_id(self.store.questions), "chapter": ch, "source": "", "is_annale": False,
             "stem": "", "note": "", "options": [core.blank_option() for _ in range(4)]}
        self.list.clearSelection()
        self._load(q, is_new=True)
        self.stem.setFocus()

    def _duplicate(self):
        if self.current is None or not self._confirm_leave():
            return
        q = {**self.current, "id": core.next_id(self.store.questions),
             "options": [dict(o) for o in self.current["options"]]}
        self._load(q, is_new=True)

    def _delete(self):
        q = self.current
        if q is None:
            return
        if not ask(self, "Supprimer", f"Supprimer la question {q['id']} ?\n\n"
                                      "(une copie de sauvegarde de tes questions est faite avant)", "Supprimer"):
            return
        self.store.backup_questions("avant-suppression")
        self.store.db["questions"] = [x for x in self.store.questions if x["id"] != q["id"]]
        self.store.stats.pop(q["id"], None)
        self.store.save_questions()
        self.store.save_progress()
        self.current = None
        self._set_dirty(False)
        self._fill_list()
        if self.list.count():
            self.list.setCurrentRow(0)

    def _new_chapter(self):
        code, ok = QInputDialog.getText(self, "Nouveau chapitre", "Code du chapitre (ex. 08) :")
        code = code.strip()
        if not ok or not code:
            return
        name, ok = QInputDialog.getText(self, "Nouveau chapitre", f"Nom du chapitre {code} :")
        if not ok:
            return
        self.store.chapters[code] = name.strip() or code
        self.store.save_questions()
        self.refresh()
        self.chapter.setCurrentIndex(self.chapter.findData(code))

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(self, "Importer des questions", "", "Questions (*.json)")
        if not path:
            return
        box = QMessageBox(self)
        box.setWindowTitle("Importer")
        box.setText("Ajouter ces questions aux tiennes, ou remplacer toute la base ?")
        add = box.addButton("Ajouter", QMessageBox.AcceptRole)
        rep = box.addButton("Tout remplacer", QMessageBox.DestructiveRole)
        box.addButton("Annuler", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() not in (add, rep):
            return
        try:
            n = self.store.import_file(path, replace=box.clickedButton() is rep)
        except (ValueError, OSError) as e:
            info(self, "Import impossible", str(e))
            return
        self.current = None
        self.refresh()
        info(self, "Import terminé", f"{n} question(s) importée(s).")

    def _export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Exporter les questions", "questions.json", "Questions (*.json)")
        if path:
            self.store.export_file(path)
            self.win.status(f"Questions exportées dans {path}")


# ----------------------------------------------------------------------------- export PDF
class ExportPage(Page):
    """Sujet et corrigé papier au format du prof, en PDF."""

    def __init__(self, win):
        super().__init__(win)
        inner = QWidget()
        inner.setObjectName("page")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(32, 28, 32, 28)
        lay.setSpacing(16)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(page_scroll(inner))
        lay.addLayout(header("Exporter et partager",
                             "Un sujet à imprimer au format de ton prof et son corrigé en PDF, ou un QCM interactif "
                             "en un seul fichier .html à envoyer à tes camarades (il s'ouvre dans n'importe quel "
                             "navigateur, sans compte ni installation)."))

        f, cl = card()
        top = QHBoxLayout()
        top.addWidget(label("Chapitres", "h2"))
        top.addStretch(1)
        top.addWidget(button("Tout", "ghost", lambda: self._all(True)))
        top.addWidget(button("Aucun", "ghost", lambda: self._all(False)))
        cl.addLayout(top)
        self.chap_box = QGridLayout()
        self.chap_box.setHorizontalSpacing(24)
        self.chap_box.setVerticalSpacing(8)
        cl.addLayout(self.chap_box)
        self.annales = QCheckBox("Annales seulement (questions déjà tombées)")
        self.annales.toggled.connect(self._update)
        cl.addWidget(self.annales)
        lay.addWidget(f)

        f2, ol = card()
        ol.addWidget(label("Copie", "h2"))
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(10)
        self.title = QLineEdit("Interro blanche")
        g.addWidget(label("Titre"), 0, 0)
        g.addWidget(self.title, 0, 1, 1, 2)
        self.head = QLineEdit("L3I informatique")
        g.addWidget(label("En-tête (à gauche)"), 1, 0)
        g.addWidget(self.head, 1, 1, 1, 2)
        self.count = QSpinBox()
        self.count.setRange(0, 500)
        self.count.setSpecialValueText("toutes")
        self.count.setValue(20)
        self.count.valueChanged.connect(self._update)
        g.addWidget(label("Nombre de questions"), 2, 0)
        g.addWidget(self.count, 2, 1)
        self.seed = QSpinBox()
        self.seed.setRange(1, 999999)
        self.seed.setValue(random.randint(1, 9999))
        self.seed.setToolTip("Le même numéro redonne exactement le même sujet (questions et ordre des cases).")
        g.addWidget(label("Numéro de tirage"), 3, 0)
        g.addWidget(self.seed, 3, 1)
        g.addWidget(button("⟳ Nouveau tirage", "ghost", lambda: self.seed.setValue(random.randint(1, 999999))), 3, 2)
        g.setColumnStretch(3, 1)
        ol.addLayout(g)
        row = QHBoxLayout()
        self.want_sujet = QCheckBox("Sujet")
        self.want_sujet.setChecked(True)
        self.want_corrige = QCheckBox("Corrigé (cases barrées + explications)")
        self.want_corrige.setChecked(True)
        self.want_html = QCheckBox("QCM interactif à partager (.html)")
        self.want_html.setToolTip("Un seul fichier à envoyer (Discord, mail, clé USB…) : on coche, on corrige, "
                                  "avec les explications. Les questions et les cases sont mélangées à chaque ouverture.")
        for c in (self.want_sujet, self.want_corrige, self.want_html):
            c.toggled.connect(self._update)
            row.addWidget(c)
        row.addStretch(1)
        ol.addLayout(row)
        lay.addWidget(f2)

        bottom = QHBoxLayout()
        self.avail = label("", "mono")
        bottom.addWidget(self.avail)
        bottom.addStretch(1)
        self.go_btn = button("⎙  Créer les fichiers…", "primary", self._export)
        bottom.addWidget(self.go_btn)
        lay.addLayout(bottom)
        lay.addStretch(1)
        self.checks: dict[str, QCheckBox] = {}

    def refresh(self):
        clear_layout(self.chap_box)
        old = {k: c.isChecked() for k, c in self.checks.items()}
        self.checks = {}
        counts: dict[str, int] = {}
        for q in self.store.questions:
            counts[q["chapter"]] = counts.get(q["chapter"], 0) + 1
        for i, (code, name) in enumerate(sorted(self.store.chapters.items())):
            cb = QCheckBox(f"{code} · {name}  ({counts.get(code, 0)})")
            cb.setChecked(old.get(code, True))
            cb.toggled.connect(self._update)
            self.checks[code] = cb
            self.chap_box.addWidget(cb, i // 2, i % 2)
        self._update()

    def _all(self, on):
        for c in self.checks.values():
            c.setChecked(on)

    def _pool(self):
        chapters = [k for k, c in self.checks.items() if c.isChecked()]
        return core.filter_questions(self.store.questions, chapters, self.annales.isChecked()) if chapters else []

    def _update(self):
        pool = self._pool()
        n = len(pool) if not self.count.value() else min(self.count.value(), len(pool))
        self.avail.setText(f"{n} question(s) dans le sujet · {len(pool)} disponible(s)")
        self.go_btn.setEnabled(bool(pool) and any(c.isChecked() for c in
                                                  (self.want_sujet, self.want_corrige, self.want_html)))

    def _export(self):
        from . import paper, share  # chargés seulement ici
        folder = QFileDialog.getExistingDirectory(self, "Dossier où enregistrer les fichiers",
                                                  os.path.join(os.path.expanduser("~"), "Documents"))
        if not folder:
            return
        title = self.title.text().strip() or "QCM"
        pset = paper.paper_set(self._pool(), self.count.value(), self.seed.value())
        base = paper.safe_filename(title)
        made = []
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            for corrige, wanted, suffix in ((False, self.want_sujet.isChecked(), "Sujet"),
                                            (True, self.want_corrige.isChecked(), "Corrigé")):
                if not wanted:
                    continue
                path = os.path.join(folder, f"{base} - {suffix}.pdf")
                pages = paper.write_pdf(path, pset, title, self.head.text().strip(), corrige)
                made.append(f"• {os.path.basename(path)} ({pages} page{'s' if pages > 1 else ''})")
            if self.want_html.isChecked():
                path = os.path.join(folder, f"{base} - QCM interactif.html")
                share.write_standalone(path, [q for q, _ in pset], title, self.store.db.get("course", ""))
                made.append(f"• {os.path.basename(path)} (à envoyer tel quel)")
        except OSError as e:
            QApplication.restoreOverrideCursor()
            info(self, "Export impossible", f"Le fichier n'a pas pu être écrit (est-il ouvert dans un autre "
                                            f"logiciel ?)\n\n{e}")
            return
        finally:
            if QApplication.overrideCursor():
                QApplication.restoreOverrideCursor()
        if ask(self, "Fichiers créés", f"{len(pset)} questions, tirage n°{self.seed.value()} :\n\n" + "\n".join(made),
               "Ouvrir le dossier", "Fermer"):
            os.startfile(folder)  # noqa: S606 (Windows)


# ----------------------------------------------------------------------------- réglages
class SettingsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 28, 32, 28)
        lay.setSpacing(16)
        lay.addLayout(header("Réglages"))
        f, cl = card()
        cl.addWidget(label("Barème", "h2"))
        cl.addWidget(label("Utilisé pour la note sur 20 des révisions et des interros blanches.", "muted"))
        self.group = QButtonGroup(self)
        self.radios = {}
        for key, sch in core.SCHEMES.items():
            r = QRadioButton(sch["label"])
            self.group.addButton(r)
            self.radios[key] = r
            r.toggled.connect(lambda on, key=key: on and self._set_scheme(key))
            cl.addWidget(r)
        lay.addWidget(f)

        f2, dl = card()
        dl.addWidget(label("Mes données", "h2"))
        self.path_lbl = label("", "mono", wrap=True)
        self.path_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        dl.addWidget(self.path_lbl)
        row = QHBoxLayout()
        row.addWidget(button("Ouvrir le dossier", None, self._open_folder))
        row.addWidget(button("Remettre la progression à zéro", "danger", self._reset))
        row.addStretch(1)
        dl.addLayout(row)
        lay.addWidget(f2)

        f3, al = card()
        al.addWidget(label("Raccourcis clavier", "h2"))
        al.addWidget(label("Pendant une question : A à H pour cocher, Entrée pour valider ou passer à la suivante. "
                           "Pendant une interro blanche : flèches ← → pour naviguer.", "muted", wrap=True))
        lay.addWidget(f3)
        lay.addStretch(1)

    def refresh(self):
        self.radios[self.store.settings["scheme"]].setChecked(True)
        self.path_lbl.setText(str(self.store.folder))

    def _set_scheme(self, key):
        if self.store.settings["scheme"] != key:
            self.store.settings["scheme"] = key
            self.store.save_progress()
            self.win.status("Barème enregistré.")

    def _open_folder(self):
        os.startfile(str(self.store.folder))  # noqa: S606 (Windows)

    def _reset(self):
        if ask(self, "Remettre à zéro", "Effacer toute ta progression (révision espacée et historique) ?\n"
                                        "Tes questions ne sont pas touchées.", "Effacer"):
            self.store.reset_progress()
            self.win.status("Progression remise à zéro.")
            self.win.refresh_side()


# ============================================================================= fenêtre
NAV = [("home", "⌂   Accueil"), ("cours", "❏   Cours"), ("train", "▶   Réviser"), ("exam", "⏱   Interro blanche"),
       ("series", "◈   QCM prêts"), ("annales", "★   Déjà tombées"), ("stats", "▤   Statistiques"), ("questions", "✎   Questions"), ("export", "⎙   Exporter / partager"),
       ("settings", "⚙   Réglages")]


def app_icon() -> QIcon:
    path = resource("assets/renshu.ico")
    if path.exists():
        return QIcon(str(path))
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(C["accent"]))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 12, 12)
    p.setPen(QColor("white"))
    p.setFont(QFont("Segoe UI", 28, QFont.Bold))
    p.drawText(pm.rect(), Qt.AlignCenter, "練")
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.setWindowTitle(f"{APP_NAME} — révision QCM")
        self.setWindowIcon(app_icon())
        self.resize(1240, 800)
        self.setMinimumSize(980, 640)

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(220)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 22, 0, 18)
        sl.setSpacing(2)
        brand = label("◆ RENSHŪ", "brand")
        brand.setContentsMargins(20, 0, 0, 0)
        sl.addWidget(brand)
        sub = label("練習 · révision QCM", "brandSub")
        sub.setContentsMargins(22, 0, 0, 12)
        sl.addWidget(sub)
        subj = QVBoxLayout()
        subj.setContentsMargins(14, 0, 14, 14)
        subj.setSpacing(4)
        subj.addWidget(label("MATIÈRE", "kpiLabel"))
        self.subject_box = QComboBox()
        self.subject_box.setObjectName("subject")
        for m in SUBJECTS:
            self.subject_box.addItem(m["title"], m["id"])
        self.subject_box.setCurrentIndex(self.subject_box.findData(store.subject["id"]))
        self.subject_box.currentIndexChanged.connect(self._subject_changed)
        subj.addWidget(self.subject_box)
        sl.addLayout(subj)
        self.nav_buttons = {}
        group = QButtonGroup(self)
        for key, text in NAV:
            b = button(text, "nav", lambda _=False, key=key: self.go(key), focus=False)
            b.setCheckable(True)
            group.addButton(b)
            sl.addWidget(b)
            self.nav_buttons[key] = b
        sl.addStretch(1)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(18, 0, 14, 0)
        self.ring = Ring(58)
        bottom.addWidget(self.ring)
        self.side_stat = label("", "sideStat", wrap=True)
        bottom.addWidget(self.side_stat, 1)
        sl.addLayout(bottom)
        root.addWidget(side)

        self.stack = QStackedWidget()
        self.pages = {
            "home": DashboardPage(self),
            "cours": CoursPage(self),
            "train": SetupPage(self, "train"),
            "exam": SetupPage(self, "exam"),
            "series": SeriesPage(self),
            "annales": AnnalesPage(self),
            "stats": StatsPage(self),
            "questions": QuestionsPage(self),
            "export": ExportPage(self),
            "settings": SettingsPage(self),
            "session": SessionPage(self),
            "result": ResultPage(self),
        }
        for p in self.pages.values():
            self.stack.addWidget(p)
        root.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.statusBar().setStyleSheet(f"color: {C['muted']}; background: {C['side']};")
        self.current = None
        self.go("home")

    # ------------------------------------------------------------ navigation
    def _session_running(self) -> bool:
        s = self.pages["session"].session
        return self.current == "session" and s is not None and not s.finished

    def go(self, key: str) -> None:
        if key != "session" and self._session_running():
            s = self.pages["session"].session
            what = "l'interro blanche (elle ne sera pas notée)" if s.mode == "exam" else "la révision en cours"
            if not ask(self, "Quitter", f"Abandonner {what} ?", "Abandonner", "Continuer"):
                self.nav_buttons.get(self._nav_key(), QPushButton()).setChecked(True)
                return
            self.pages["session"].abandon()
        if self.current == "questions" and key != "questions" and not self.pages["questions"]._confirm_leave():
            self.nav_buttons["questions"].setChecked(True)
            return
        self.current = key
        page = self.pages[key]
        page.refresh()
        self.stack.setCurrentWidget(page)
        nk = self._nav_key()
        if nk in self.nav_buttons:
            self.nav_buttons[nk].setChecked(True)
        self.refresh_side()

    def _subject_changed(self, _i: int) -> None:
        new = self.subject_box.currentData()
        if new == self.store.subject["id"]:
            return
        if not self._leave_ok():
            self.subject_box.blockSignals(True)
            self.subject_box.setCurrentIndex(self.subject_box.findData(self.store.subject["id"]))
            self.subject_box.blockSignals(False)
            return
        self.store.switch_subject(new)
        qp = self.pages["questions"]
        qp.current = None
        qp._set_dirty(False)
        try:
            self.store.daily_backup()
        except OSError:
            pass
        self.current = None
        self.go("home")
        self.status(f"Matière : {self.store.subject['title']}")

    def _leave_ok(self) -> bool:
        """Vrai si on peut quitter l'écran actuel (séance abandonnée ou question enregistrée, après confirmation)."""
        if self._session_running():
            s = self.pages["session"].session
            what = "l'interro blanche (elle ne sera pas notée)" if s.mode == "exam" else "la révision en cours"
            if not ask(self, "Changer de matière", f"Abandonner {what} ?", "Abandonner", "Continuer"):
                return False
            self.pages["session"].abandon()
        if self.current == "questions" and not self.pages["questions"]._confirm_leave():
            return False
        return True

    def _nav_key(self) -> str:
        if self.current in ("session", "result"):
            s = self.pages["session"].session or self.pages["result"].session
            if s and s.nav:
                return s.nav
            return "exam" if s and s.mode == "exam" else "train"
        return self.current

    def start_session(self, mode: str, questions: list, chapters: list, minutes: int = 0, label: str = "",
                      nav: str = "") -> None:
        if not questions:
            info(self, "Aucune question", "Aucune question ne correspond à ce choix.")
            return
        if self._session_running():
            self.pages["session"].abandon()
        self.current = "session"
        session = Session(mode, questions, chapters, minutes or self.store.settings["exam_minutes"], label, nav)
        self.pages["session"].start(session)
        self.stack.setCurrentWidget(self.pages["session"])
        self.nav_buttons[self._nav_key()].setChecked(True)

    def show_results(self, session: Session, seconds: float) -> None:
        self.current = "result"
        self.pages["result"].show_session(session, seconds)
        self.stack.setCurrentWidget(self.pages["result"])
        self.refresh_side()

    def refresh_side(self) -> None:
        summ = core.summary(self.store.questions, self.store.stats)
        rate = summ["mastered"] / summ["total"] if summ["total"] else 0
        self.ring.set_value(rate, f"{round(rate * 100)}%")
        self.side_stat.setText(f"{summ['mastered']}/{summ['total']} maîtrisées\n{summ['to_review']} à revoir")

    def status(self, text: str) -> None:
        self.statusBar().showMessage(text, 4000)

    def closeEvent(self, e):  # noqa: N802
        if self._session_running() and self.pages["session"].session.mode == "exam":
            if not ask(self, "Quitter", "Une interro blanche est en cours. Quitter quand même ?", "Quitter", "Rester"):
                e.ignore()
                return
        if self.current == "questions" and not self.pages["questions"]._confirm_leave():
            e.ignore()
            return
        self.store.save_progress()
        e.accept()


def main() -> int:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Renshu.QCM")
        except Exception:  # noqa: BLE001
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    app.setWindowIcon(app_icon())

    # une seule fenêtre à la fois : deux Renshū ouverts écraseraient mutuellement la progression
    lock = QLockFile(str(data_dir() / "renshu.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(None, APP_NAME, "Renshū est déjà ouvert.\n\n"
                                                "Regarde dans la barre des tâches : une seule fenêtre à la fois, "
                                                "pour ne pas mélanger ta progression.")
        return 0
    try:
        store = Store()
    except Exception as e:  # noqa: BLE001
        QMessageBox.critical(None, APP_NAME, f"Impossible de lire les données :\n{e}")
        return 1
    install_error_handler(store.folder)
    try:
        store.daily_backup()
    except OSError:
        pass
    win = MainWindow(store)
    win.show()
    code = app.exec()
    lock.unlock()
    return code


def install_error_handler(folder) -> None:
    """Lancé sans console (pythonw), une erreur passerait inaperçue : on l'écrit dans erreurs.log et on l'affiche."""
    log = folder / "erreurs.log"
    busy = {"on": False}

    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            with open(log, "a", encoding="utf-8") as f:
                f.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} ===\n{text}")
        except OSError:
            pass
        if busy["on"] or QApplication.instance() is None:
            return
        busy["on"] = True
        try:
            box = QMessageBox(QApplication.activeWindow())
            box.setIcon(QMessageBox.Warning)
            box.setWindowTitle("Erreur inattendue")
            box.setText("Une erreur inattendue s'est produite. Tes données sont enregistrées : tu peux continuer.\n\n"
                        f"{exc_type.__name__} : {exc}\n\nDétails dans :\n{log}")
            box.addButton("OK", QMessageBox.AcceptRole)
            box.exec()
        finally:
            busy["on"] = False

    sys.excepthook = hook
