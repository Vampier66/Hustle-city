"""Einfache JSON-Ablage für Firmenprofil, Aufgaben, Notizen und Chatverlauf."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import date
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent / "data"

PROFILE_FIELDS = {
    "branche": "Was macht Kantenwerk? Produkte/Dienstleistungen",
    "zielkunden": "Wer kauft? (B2B/B2C, Region, Kundentyp)",
    "angebot_preise": "Angebot, Preise, Margen",
    "umsatz_kennzahlen": "Umsatz, Auftragsvolumen, Kosten, Kennzahlen",
    "team_ressourcen": "Team, Maschinen, Räume, Budget, Zeit",
    "vertrieb_marketing": "Aktuelle Kanäle für Kundengewinnung",
    "wettbewerb": "Wettbewerber und Abgrenzung (USP)",
    "ziele": "Ziele für die nächsten 12 Monate",
    "herausforderungen": "Größte Engpässe und Probleme",
}

TASK_STATUSES = ("offen", "in_arbeit", "erledigt")
TASK_PRIORITIES = ("hoch", "mittel", "niedrig")

_lock = threading.Lock()


def _path(name: str) -> Path:
    return DATA_DIR / f"{name}.json"


def _load(name: str, default: Any) -> Any:
    p = _path(name)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def _save(name: str, value: Any) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = _path(name).with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_path(name))


# ---------- Firmenprofil ----------

def get_profile() -> dict[str, str]:
    return _load("profile", {})


def update_profile(field: str, value: str) -> dict[str, str]:
    if field not in PROFILE_FIELDS:
        raise ValueError(f"Unbekanntes Feld '{field}'. Erlaubt: {', '.join(PROFILE_FIELDS)}")
    with _lock:
        profile = get_profile()
        profile[field] = value.strip()
        _save("profile", profile)
    return profile


# ---------- Aufgaben / Roadmap ----------

def list_tasks() -> list[dict[str, Any]]:
    return _load("tasks", [])


def add_task(title: str, category: str, priority: str, due: str | None, details: str) -> dict[str, Any]:
    if priority not in TASK_PRIORITIES:
        raise ValueError(f"Priorität muss eine von {TASK_PRIORITIES} sein")
    task = {
        "id": uuid.uuid4().hex[:8],
        "title": title.strip(),
        "category": category.strip(),
        "priority": priority,
        "status": "offen",
        "due": due or None,
        "details": details.strip(),
        "created": date.today().isoformat(),
    }
    with _lock:
        tasks = list_tasks()
        tasks.append(task)
        _save("tasks", tasks)
    return task


def update_task(task_id: str, status: str | None = None, priority: str | None = None,
                due: str | None = None, delete: bool = False) -> dict[str, Any] | None:
    if status is not None and status not in TASK_STATUSES:
        raise ValueError(f"Status muss einer von {TASK_STATUSES} sein")
    if priority is not None and priority not in TASK_PRIORITIES:
        raise ValueError(f"Priorität muss eine von {TASK_PRIORITIES} sein")
    with _lock:
        tasks = list_tasks()
        for i, t in enumerate(tasks):
            if t["id"] == task_id:
                if delete:
                    tasks.pop(i)
                    _save("tasks", tasks)
                    return {"id": task_id, "deleted": True}
                if status is not None:
                    t["status"] = status
                if priority is not None:
                    t["priority"] = priority
                if due is not None:
                    t["due"] = due or None
                _save("tasks", tasks)
                return t
    return None


# ---------- Notizen (Strategien, Ideen, Recherche) ----------

def list_notes() -> list[dict[str, Any]]:
    return _load("notes", [])


def add_note(title: str, content: str) -> dict[str, Any]:
    note = {
        "id": uuid.uuid4().hex[:8],
        "title": title.strip(),
        "content": content.strip(),
        "created": date.today().isoformat(),
    }
    with _lock:
        notes = list_notes()
        notes.append(note)
        _save("notes", notes)
    return note


# ---------- Chatverlauf ----------

def get_history() -> dict[str, Any]:
    return _load("chat", {"messages": [], "container_id": None})


def save_history(messages: list[dict[str, Any]], container_id: str | None) -> None:
    with _lock:
        _save("chat", {"messages": messages, "container_id": container_id})


def reset_history() -> None:
    with _lock:
        _save("chat", {"messages": [], "container_id": None})
