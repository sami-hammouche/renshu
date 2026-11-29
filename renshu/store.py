"""Fichiers de Renshū : questions et progression, dans %APPDATA%\\Renshu.

Au premier lancement, les questions fournies avec le logiciel (data/questions.json) sont copiées
dans ce dossier ; ensuite c'est cette copie qui est lue et modifiée par l'éditeur.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

from . import core


def resource(rel: str) -> Path:
    """Chemin d'un fichier livré avec le logiciel (marche aussi dans le .exe)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / rel


def data_dir() -> Path:
    root = os.environ.get("RENSHU_HOME") or os.path.join(os.environ.get("APPDATA") or str(Path.home()), "Renshu")
    p = Path(root)
    p.mkdir(parents=True, exist_ok=True)
    return p


DEFAULT_SETTINGS = {
    "scheme": "tout-ou-rien",
    "exam_count": 20,
    "exam_minutes": 20,
    "train_count": 10,
}


def _write_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# Matières disponibles. Chemins relatifs au dossier de données (%APPDATA%\Renshu) ;
# « bundled » = fichiers livrés avec le logiciel, copiés au premier lancement.
SUBJECTS = [
    {"id": "reseau", "title": "Réseau et sécurité",
     "questions": "questions.json", "progress": "progression.json", "cours": "cours.json",
     "bundled": "data/questions.json", "bundled_cours": "data/cours.json",
     "series": [
         {"title": "Les annales", "desc": "Toutes les questions déjà tombées aux interros.", "annales": True},
         {"title": "Grand QCM : tout le réseau", "desc": "Toutes les questions de la matière.", "all": True},
     ]},
    {"id": "adminsys", "title": "Admin système",
     "questions": "adminsys/questions.json", "progress": "adminsys/progression.json", "cours": "adminsys/cours.json",
     "bundled": "data/adminsys/questions.json", "bundled_cours": "data/adminsys/cours.json",
     "series": [
         {"title": "Partie 1 Windows – le QCM de 25",
          "desc": "Windows avant AD : domaine, SID, NTFS, propriétaire, héritage, copie, partages.",
          "sources": ["QCM Partie 1 – complet"]},
         {"title": "Partie 1 Windows – version longue (25)",
          "desc": "Les mêmes thèmes, avec 6 à 8 propositions par question.",
          "sources": ["QCM Partie 1 – long"]},
         {"title": "Tout Active Directory",
          "desc": "Les 9 leçons d'AD : structure, installation, DNS, noms, comptes, délégation, groupes, TP.",
          "chapter_prefix": "2."},
         {"title": "Grand QCM : Windows + Active Directory",
          "desc": "Toutes les questions de la matière, pour vérifier que tu sais tout.", "all": True},
     ]},
]
SUBJECT_IDS = [m["id"] for m in SUBJECTS]


def _read_progress(path: Path) -> dict:
    """Lit un fichier de progression ; s'il est illisible, il est mis de côté et on repart de zéro."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        backup = path.with_name(f"{path.stem}-illisible-{int(time.time())}.json")
        shutil.copyfile(path, backup)
        return {}


class Store:
    def __init__(self, folder: Path | None = None, subject: str | None = None):
        self.folder = folder or data_dir()
        self.settings_path = self.folder / "progression.json"   # réglages communs à toutes les matières
        prog = _read_progress(self.settings_path)
        self.settings: dict = {**DEFAULT_SETTINGS, **prog.get("settings", {})}
        if self.settings["scheme"] not in core.SCHEMES:
            self.settings["scheme"] = "tout-ou-rien"
        self.load_subject(subject or self.settings.get("subject") or "reseau", _main=prog)

    # ------------------------------------------------------------ matières
    def load_subject(self, subject: str, _main: dict | None = None) -> None:
        """Charge les questions et la progression d'une matière (les réglages ne changent pas)."""
        if subject not in SUBJECT_IDS:
            subject = "reseau"
        self.subject = next(m for m in SUBJECTS if m["id"] == subject)
        self.questions_path = self.folder / self.subject["questions"]
        self.progress_path = self.folder / self.subject["progress"]
        self.questions_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.questions_path.exists():
            shutil.copyfile(resource(self.subject["bundled"]), self.questions_path)
        db = core.normalize_db(json.loads(self.questions_path.read_text(encoding="utf-8")))
        if self.progress_path == self.settings_path and _main is not None:
            prog = _main
        else:
            prog = _read_progress(self.progress_path)
        self.db = db
        self.stats: dict = prog.get("stats", {})
        self.history: list = prog.get("history", [])
        self.settings["subject"] = subject

    def switch_subject(self, subject: str) -> None:
        self.save_progress()
        self.load_subject(subject)
        self.save_progress()

    # ------------------------------------------------------------ accès
    @property
    def questions(self) -> list:
        return self.db["questions"]

    @property
    def chapters(self) -> dict:
        return self.db["chapters"]

    def scheme(self) -> dict:
        return core.SCHEMES[self.settings["scheme"]]

    def fiches(self) -> dict:
        """Fiches de cours par chapitre : %APPDATA%\\Renshu\\cours.json s'il existe (version perso), sinon celles
        fournies avec le logiciel. Un fichier illisible est ignoré (on retombe sur les fiches fournies)."""
        for path in (self.folder / self.subject["cours"], resource(self.subject["bundled_cours"])):
            if path.exists():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    return data.get("fiches", {}) if isinstance(data, dict) else {}
                except (ValueError, OSError):
                    continue
        return {}

    def question(self, qid: str) -> dict | None:
        return next((q for q in self.questions if q["id"] == qid), None)

    # -------------------------------------------------------- sauvegardes
    KEEP_BACKUPS = 15

    def backup_questions(self, reason: str = "auto") -> Path | None:
        """Copie questions.json dans sauvegardes/ (les 15 plus récentes sont gardées)."""
        if not self.questions_path.exists():
            return None
        folder = self.folder / "sauvegardes"
        folder.mkdir(exist_ok=True)
        stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        prefix = self._backup_prefix()
        dest = folder / f"{prefix}questions_{stamp}_{reason}.json"
        n = 1
        while dest.exists():
            n += 1
            dest = folder / f"{prefix}questions_{stamp}_{reason}_{n}.json"
        shutil.copyfile(self.questions_path, dest)
        old = sorted(folder.glob(f"{prefix}questions_*.json"), key=lambda p: p.stat().st_mtime)
        for p in old[:-self.KEEP_BACKUPS]:
            p.unlink(missing_ok=True)
        return dest

    def _backup_prefix(self) -> str:
        return "" if self.subject["id"] == "reseau" else f"{self.subject['id']}_"

    def daily_backup(self) -> Path | None:
        """Une sauvegarde par jour au démarrage."""
        today = time.strftime("%Y-%m-%d")
        if list((self.folder / "sauvegardes").glob(f"{self._backup_prefix()}questions_{today}_*.json")):
            return None
        return self.backup_questions("jour")

    # ---------------------------------------------------------- écriture
    def save_questions(self) -> None:
        _write_json(self.questions_path, self.db)

    def save_progress(self) -> None:
        mine = {"stats": self.stats, "history": self.history[-500:]}
        if self.progress_path == self.settings_path:
            _write_json(self.settings_path, {**mine, "settings": self.settings})
            return
        _write_json(self.progress_path, mine)
        main = _read_progress(self.settings_path)   # garde la progression de l'autre matière
        main["settings"] = self.settings
        _write_json(self.settings_path, main)

    def record_answer(self, qid: str, ok: bool) -> None:
        self.stats[qid] = core.review(self.stats.get(qid), ok)

    def series(self) -> list:
        """QCM prêts de la matière : [(définition, questions)]."""
        return [(sp, core.series_questions(self.questions, sp)) for sp in self.subject.get("series", [])]

    def record_session(self, mode: str, results: list, chapters: list, seconds: int, label: str = "") -> dict:
        sc = core.score_quiz(results, self.scheme())
        entry = {"date": time.time(), "mode": mode, "chapters": chapters, "count": sc["count"],
                 "ok": sc["ok_count"], "on20": sc["on20"], "seconds": int(seconds),
                 "scheme": self.settings["scheme"]}
        if label:
            entry["label"] = label
        self.history.append(entry)
        self.save_progress()
        return entry

    def reset_progress(self) -> None:
        self.stats = {}
        self.history = []
        self.save_progress()

    # ------------------------------------------------------ import/export
    def import_file(self, path: str, replace: bool = False) -> int:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        core.normalize_db(raw)  # refuse un fichier invalide AVANT toute sauvegarde ou modification
        self.backup_questions("avant-import")
        if replace:
            self.db = core.normalize_db(raw)
            n = len(self.db["questions"])
        else:
            self.db, n = core.merge_db(self.db, raw)
        self.save_questions()
        return n

    def export_file(self, path: str) -> None:
        _write_json(Path(path), self.db)
