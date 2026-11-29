"""Thème sombre « cockpit » : anthracite, accent bleu électrique, typo terminal pour les chiffres."""

C = {
    "bg": "#0e1117",
    "side": "#090b10",
    "card": "#151a23",
    "card2": "#1b2130",
    "line": "#252d3c",
    "text": "#dbe2ee",
    "muted": "#7f8a9e",
    "faint": "#4a5568",
    "accent": "#3d8bff",
    "accent2": "#69a7ff",
    "ok": "#2ecc71",
    "ok_bg": "#10291c",
    "bad": "#ff5c5c",
    "bad_bg": "#2e1416",
    "warn": "#f5a623",
    "warn_bg": "#2e2210",
}

MONO = "'Cascadia Mono', 'Consolas', monospace"

QSS = f"""
* {{ font-family: 'Segoe UI', sans-serif; font-size: 10.5pt; color: {C['text']}; }}
QMainWindow, QWidget#page, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {C['bg']}; }}
QToolTip {{ background: {C['card2']}; color: {C['text']}; border: 1px solid {C['line']}; padding: 4px; }}

/* ---------- barre latérale ---------- */
QFrame#sidebar {{ background: {C['side']}; border-right: 1px solid {C['line']}; }}
QLabel#brand {{ font-family: {MONO}; font-size: 15pt; font-weight: 700; color: {C['text']}; letter-spacing: 2px; }}
QLabel#brandSub {{ color: {C['faint']}; font-family: {MONO}; font-size: 8.5pt; }}
QPushButton#nav {{ text-align: left; padding: 9px 14px; border: none; border-left: 3px solid transparent;
    background: transparent; color: {C['muted']}; font-size: 10.5pt; }}
QPushButton#nav:hover {{ color: {C['text']}; background: {C['card']}; }}
QPushButton#nav:checked {{ color: {C['text']}; background: {C['card']}; border-left: 3px solid {C['accent']}; font-weight: 600; }}
QLabel#sideStat {{ font-family: {MONO}; color: {C['muted']}; font-size: 9pt; }}

/* ---------- textes ---------- */
QLabel#h1 {{ font-size: 19pt; font-weight: 700; }}
QLabel#h2 {{ font-size: 12.5pt; font-weight: 600; }}
QLabel#muted {{ color: {C['muted']}; }}
QLabel#mono {{ font-family: {MONO}; color: {C['muted']}; }}
QLabel#kpi {{ font-family: {MONO}; font-size: 22pt; font-weight: 700; }}
QLabel#kpiLabel {{ color: {C['muted']}; font-size: 9pt; text-transform: uppercase; }}
QLabel#big {{ font-family: {MONO}; font-size: 44pt; font-weight: 700; }}
QLabel#timer {{ font-family: {MONO}; font-size: 16pt; font-weight: 700; color: {C['accent2']}; }}
QLabel#timer[level="warn"] {{ color: {C['warn']}; }}
QLabel#timer[level="low"] {{ color: {C['bad']}; }}
QLabel#stem {{ font-size: 13.5pt; font-weight: 600; }}
QLabel#note {{ background: {C['card2']}; border-left: 3px solid {C['accent']}; padding: 10px 12px; color: {C['text']}; }}
QLabel#pill {{ font-family: {MONO}; font-size: 8.5pt; color: {C['accent2']}; background: #14233d;
    border-radius: 9px; padding: 2px 9px; }}
QLabel#pillAnnale {{ font-family: {MONO}; font-size: 8.5pt; color: {C['warn']}; background: {C['warn_bg']};
    border-radius: 9px; padding: 2px 9px; }}

/* ---------- cartes ---------- */
QFrame#card {{ background: {C['card']}; border: 1px solid {C['line']}; border-radius: 10px; }}

/* ---------- boutons ---------- */
QPushButton {{ background: {C['card2']}; border: 1px solid {C['line']}; border-radius: 7px; padding: 8px 16px; }}
QPushButton:hover {{ border-color: {C['accent']}; }}
QPushButton:pressed {{ background: {C['line']}; }}
QPushButton:disabled {{ color: {C['faint']}; border-color: {C['line']}; }}
QPushButton#primary {{ background: {C['accent']}; border: 1px solid {C['accent']}; color: white; font-weight: 600; }}
QPushButton#primary:hover {{ background: {C['accent2']}; }}
QPushButton#primary:disabled {{ background: {C['line']}; border-color: {C['line']}; color: {C['faint']}; }}
QPushButton#danger {{ color: {C['bad']}; }}
QPushButton#danger:hover {{ border-color: {C['bad']}; }}
QPushButton#ghost {{ background: transparent; border: none; color: {C['accent2']}; padding: 4px 6px; }}
QPushButton#ghost:hover {{ text-decoration: underline; }}

/* grille de navigation de l'examen */
QPushButton#cell {{ font-family: {MONO}; min-width: 34px; max-width: 34px; min-height: 30px; padding: 0;
    border-radius: 6px; background: {C['card2']}; color: {C['muted']}; }}
QPushButton#cell[answered="true"] {{ background: #14233d; color: {C['accent2']}; border-color: #23426f; }}
QPushButton#cell[current="true"] {{ border: 2px solid {C['accent']}; color: {C['text']}; }}
QPushButton#cell[result="ok"] {{ background: {C['ok_bg']}; color: {C['ok']}; border-color: #1d5a37; }}
QPushButton#cell[result="ko"] {{ background: {C['bad_bg']}; color: {C['bad']}; border-color: #6b2428; }}

/* ---------- propositions ---------- */
QFrame#option {{ background: {C['card']}; border: 1px solid {C['line']}; border-radius: 8px; }}
QFrame#option:hover {{ border-color: {C['faint']}; }}
QFrame#option[checked="true"] {{ border-color: {C['accent']}; background: #121d30; }}
QFrame#option[state="hit"] {{ border: 1px solid {C['ok']}; background: {C['ok_bg']}; }}
QFrame#option[state="miss"] {{ border: 2px dashed {C['ok']}; background: {C['card']}; }}
QFrame#option[state="wrong"] {{ border: 1px solid {C['bad']}; background: {C['bad_bg']}; }}
QFrame#option[state="doubtful"] {{ border: 1px solid {C['warn']}; background: {C['warn_bg']}; }}
QLabel#letter {{ font-family: {MONO}; font-weight: 700; color: {C['muted']}; min-width: 18px; }}
QLabel#box {{ font-family: {MONO}; font-size: 13pt; color: {C['muted']}; min-width: 20px; }}
QLabel#box[checked="true"] {{ color: {C['accent2']}; }}
QLabel#expl {{ color: {C['muted']}; font-size: 9.5pt; }}
QLabel#verdict {{ font-family: {MONO}; font-size: 9pt; font-weight: 700; }}

/* ---------- formulaires ---------- */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {{ background: {C['side']}; border: 1px solid {C['line']};
    border-radius: 6px; padding: 6px 8px; selection-background-color: {C['accent']}; }}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {C['accent']}; }}
QComboBox QAbstractItemView {{ background: {C['card2']}; border: 1px solid {C['line']}; selection-background-color: {C['accent']}; }}
QCheckBox, QRadioButton {{ spacing: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid {C['faint']}; background: {C['side']}; }}
QCheckBox::indicator {{ border-radius: 3px; }}
QRadioButton::indicator {{ border-radius: 9px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: {C['accent']}; border-color: {C['accent']}; }}
QListWidget, QTableWidget {{ background: {C['card']}; border: 1px solid {C['line']}; border-radius: 8px; outline: none; }}
QListWidget::item {{ padding: 7px 8px; border-bottom: 1px solid {C['line']}; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: #14233d; color: {C['text']}; }}
QTableWidget {{ gridline-color: {C['line']}; }}
QHeaderView::section {{ background: {C['card2']}; color: {C['muted']}; border: none; border-bottom: 1px solid {C['line']}; padding: 6px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {C['line']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {C['faint']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{ height: 0; }}
QMessageBox {{ background: {C['card']}; }}
QComboBox#subject {{ background: {C['card2']}; font-weight: 600; padding: 6px 8px; }}
QSplitter::handle {{ background: {C['line']}; width: 1px; }}
"""
