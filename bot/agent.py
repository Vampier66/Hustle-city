"""Claude-Anbindung: Gesprächsschleife mit Streaming, eigenen Tools und Websuche."""

from __future__ import annotations

import json
import os
from typing import Any, Iterator

import anthropic

import storage
from prompts import SYSTEM_PROMPT

MODEL = os.environ.get("KANTENWERK_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("KANTENWERK_EFFORT", "high")  # low | medium | high | xhigh | max
MAX_TOOL_ROUNDS = 25

_client: anthropic.Anthropic | None = None


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client

# ---------------------------------------------------------------------------
# Tool-Definitionen
# ---------------------------------------------------------------------------

def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "name": name,
        "description": description,
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }


CUSTOM_TOOLS = [
    _tool(
        "get_overview",
        "Liest den aktuellen Stand: Firmenprofil, alle Aufgaben der Roadmap und die Titel gespeicherter Notizen.",
        {},
        [],
    ),
    _tool(
        "update_profile",
        "Speichert oder überschreibt ein Feld im Firmenprofil von Kantenwerk. Fasse die bekannten Infos "
        "zum Feld vollständig zusammen (bestehenden Inhalt einbeziehen, nicht nur das Neue).",
        {
            "field": {"type": "string", "enum": list(storage.PROFILE_FIELDS)},
            "value": {"type": "string", "description": "Vollständiger Inhalt des Feldes"},
        },
        ["field", "value"],
    ),
    _tool(
        "add_task",
        "Legt eine konkrete Aufgabe in der Wachstums-Roadmap an.",
        {
            "title": {"type": "string", "description": "Kurze, klare Handlung, z. B. 'Google-Unternehmensprofil anlegen'"},
            "category": {"type": "string", "description": "z. B. Marketing, Vertrieb, Finanzen, Prozesse, Personal, Produkt"},
            "priority": {"type": "string", "enum": list(storage.TASK_PRIORITIES)},
            "due": {"type": "string", "description": "Termin als JJJJ-MM-TT oder leerer String"},
            "details": {"type": "string", "description": "Wie genau, warum, erwartetes Ergebnis"},
        },
        ["title", "category", "priority", "due", "details"],
    ),
    _tool(
        "list_tasks",
        "Listet alle Aufgaben der Roadmap mit ID, Status, Priorität und Termin.",
        {},
        [],
    ),
    _tool(
        "update_task",
        "Ändert Status, Priorität oder Termin einer Aufgabe oder löscht sie.",
        {
            "task_id": {"type": "string"},
            "status": {"type": "string", "enum": list(storage.TASK_STATUSES)},
            "priority": {"type": "string", "enum": list(storage.TASK_PRIORITIES)},
            "due": {"type": "string", "description": "JJJJ-MM-TT, leerer String entfernt den Termin"},
            "delete": {"type": "boolean"},
        },
        ["task_id"],
    ),
    _tool(
        "save_note",
        "Speichert ein wichtiges Ergebnis dauerhaft: Strategie, Recherche, Kalkulation, Marketingtext usw.",
        {
            "title": {"type": "string"},
            "content": {"type": "string", "description": "Inhalt in Markdown"},
        },
        ["title", "content"],
    ),
    _tool(
        "read_note",
        "Liest den vollständigen Inhalt einer gespeicherten Notiz.",
        {"note_id": {"type": "string"}},
        ["note_id"],
    ),
]

SERVER_TOOLS = [{"type": "web_search_20260318", "name": "web_search", "max_uses": 8}]

_SCHEMAS = {t["name"]: t["input_schema"] for t in CUSTOM_TOOLS}
_JSON_TYPES = {"string": str, "boolean": bool}

TOOL_LABELS = {
    "get_overview": "Lese aktuellen Stand",
    "update_profile": "Aktualisiere Firmenprofil",
    "add_task": "Lege Aufgabe an",
    "list_tasks": "Prüfe Roadmap",
    "update_task": "Aktualisiere Aufgabe",
    "save_note": "Speichere Notiz",
    "read_note": "Lese Notiz",
    "web_search": "Recherchiere im Web",
}


def _validate(name: str, data: Any) -> str | None:
    """Prüft Tool-Eingaben gegen das Schema (Eingaben werden gestreamt und nicht serverseitig validiert)."""
    schema = _SCHEMAS.get(name)
    if schema is None:
        return f"Unbekanntes Tool '{name}'"
    if not isinstance(data, dict):
        return "Eingabe muss ein Objekt sein"
    props = schema["properties"]
    for key in schema["required"]:
        if key not in data:
            return f"Pflichtfeld '{key}' fehlt"
    for key, value in data.items():
        if key not in props:
            return f"Unbekanntes Feld '{key}'"
        expected = _JSON_TYPES[props[key]["type"]]
        if not isinstance(value, expected):
            return f"Feld '{key}' hat den falschen Typ"
        if "enum" in props[key] and value not in props[key]["enum"]:
            return f"Feld '{key}' muss einer von {props[key]['enum']} sein"
    return None


def overview() -> dict[str, Any]:
    return {
        "profil": storage.get_profile(),
        "profil_felder": storage.PROFILE_FIELDS,
        "aufgaben": storage.list_tasks(),
        "notizen": [{"id": n["id"], "title": n["title"], "created": n["created"]} for n in storage.list_notes()],
    }


def run_tool(name: str, data: dict[str, Any]) -> tuple[str, bool]:
    """Führt ein eigenes Tool aus. Rückgabe: (Ergebnis-Text, ist_fehler)."""
    error = _validate(name, data)
    if error:
        return error, True
    try:
        if name == "get_overview":
            result: Any = overview()
        elif name == "update_profile":
            storage.update_profile(data["field"], data["value"])
            result = {"ok": True, "feld": data["field"]}
        elif name == "add_task":
            result = storage.add_task(data["title"], data["category"], data["priority"],
                                      data["due"] or None, data["details"])
        elif name == "list_tasks":
            result = storage.list_tasks()
        elif name == "update_task":
            result = storage.update_task(data["task_id"], data.get("status"), data.get("priority"),
                                         data.get("due"), data.get("delete", False))
            if result is None:
                return f"Keine Aufgabe mit ID {data['task_id']}", True
        elif name == "save_note":
            note = storage.add_note(data["title"], data["content"])
            result = {"ok": True, "id": note["id"]}
        elif name == "read_note":
            note = next((n for n in storage.list_notes() if n["id"] == data["note_id"]), None)
            if note is None:
                return f"Keine Notiz mit ID {data['note_id']}", True
            result = note
        else:
            return f"Unbekanntes Tool '{name}'", True
    except ValueError as exc:
        return str(exc), True
    return json.dumps(result, ensure_ascii=False), False


# ---------------------------------------------------------------------------
# Gesprächsschleife
# ---------------------------------------------------------------------------

def _first_message(text: str) -> str:
    """Hängt beim ersten Satz eines Gesprächs den aktuellen Stand an, damit der Bot Kontext hat."""
    state = json.dumps(overview(), ensure_ascii=False, indent=1)
    return f"{text}\n\n<aktueller_stand>\n{state}\n</aktueller_stand>"


def chat(user_text: str) -> Iterator[dict[str, Any]]:
    """Verarbeitet eine Nutzernachricht und liefert Ereignisse für die Oberfläche."""
    history = storage.get_history()
    messages: list[dict[str, Any]] = history["messages"]
    container_id: str | None = history.get("container_id")

    content = _first_message(user_text) if not messages else user_text
    messages.append({"role": "user", "content": content})

    json_retries = 0
    rounds = 0
    try:
        while rounds < MAX_TOOL_ROUNDS:
            rounds += 1
            params: dict[str, Any] = dict(
                model=MODEL,
                max_tokens=64000,
                system=SYSTEM_PROMPT,
                messages=messages,
                tools=CUSTOM_TOOLS + SERVER_TOOLS,
                thinking={"type": "adaptive"},
                output_config={"effort": EFFORT},
                cache_control={"type": "ephemeral"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            if container_id:
                params["container"] = container_id

            try:
                with get_client().beta.messages.stream(**params) as stream:
                    for event in stream:
                        if event.type == "content_block_start":
                            block = event.content_block
                            if block.type == "thinking":
                                yield {"type": "status", "text": "Denke nach …"}
                            elif block.type in ("tool_use", "server_tool_use"):
                                yield {"type": "status", "text": TOOL_LABELS.get(block.name, block.name) + " …"}
                        elif event.type == "text":
                            yield {"type": "text", "text": event.text}
                    response = stream.get_final_message()
                json_retries = 0
            except ValueError:
                # Tool-Eingabe war kein gültiges JSON -> Runde neu anfragen (begrenzt)
                json_retries += 1
                if json_retries > 2:
                    raise
                continue

            if getattr(response, "container", None):
                container_id = response.container.id

            messages.append({"role": "assistant", "content": [b.to_dict() for b in response.content]})

            if response.stop_reason == "pause_turn":
                continue
            if response.stop_reason == "refusal":
                yield {"type": "text", "text": "\n\n_Diese Anfrage kann ich leider nicht beantworten._"}
                break

            tool_uses = [b for b in response.content if b.type == "tool_use"]
            if not tool_uses:
                break
            if response.stop_reason == "max_tokens":
                # abgeschnittene Tool-Eingabe nicht ausführen
                results = [{"type": "tool_result", "tool_use_id": b.id, "is_error": True,
                            "content": "Eingabe wurde abgeschnitten (max_tokens). Bitte kürzer erneut versuchen."}
                           for b in tool_uses]
            else:
                results = []
                for b in tool_uses:
                    text, is_error = run_tool(b.name, b.input)
                    results.append({"type": "tool_result", "tool_use_id": b.id, "content": text, "is_error": is_error})
                    if not is_error and b.name in ("update_profile", "add_task", "update_task", "save_note"):
                        yield {"type": "state_changed"}
            messages.append({"role": "user", "content": results})
            yield {"type": "text", "text": "\n\n"}
        else:
            yield {"type": "text", "text": "\n\n_(Zu viele Arbeitsschritte in einer Runde – frag gern nach, dann mache ich weiter.)_"}
    except anthropic.AuthenticationError:
        yield {"type": "error", "text": "Keine gültigen Zugangsdaten. Führe `ant auth login` aus oder setze ANTHROPIC_API_KEY."}
    except anthropic.RateLimitError:
        yield {"type": "error", "text": "Rate-Limit erreicht. Bitte kurz warten und erneut versuchen."}
    except anthropic.APIStatusError as exc:
        yield {"type": "error", "text": f"API-Fehler ({exc.status_code}): {exc.message}"}
    except anthropic.APIConnectionError:
        yield {"type": "error", "text": "Keine Verbindung zur Claude-API. Internetverbindung prüfen."}
    finally:
        _save_consistent(messages, container_id)

    yield {"type": "done"}


def _save_consistent(messages: list[dict[str, Any]], container_id: str | None) -> None:
    """Speichert den Verlauf so, dass er immer mit einer gültigen Runde endet."""
    # Endet der Verlauf mit offenen Tool-Aufrufen oder einer unbeantworteten Nachricht,
    # wird er bis zur letzten vollständigen Assistant-Antwort gekürzt.
    while messages:
        last = messages[-1]
        if last["role"] == "assistant":
            has_open_tool = any(isinstance(b, dict) and b.get("type") == "tool_use" for b in last["content"])
            if not has_open_tool:
                break
        messages.pop()
    storage.save_history(messages, container_id)
