"""Webserver für den Kantenwerk-Wachstumsbot.

Start:  uvicorn app:app --port 8000   (im Ordner bot/)
Dann im Browser http://localhost:8000 öffnen.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import agent
import storage

STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Kantenwerk Wachstumsbot")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class ChatRequest(BaseModel):
    message: str


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/state")
def state() -> dict:
    return {
        "profile": storage.get_profile(),
        "profile_fields": storage.PROFILE_FIELDS,
        "tasks": storage.list_tasks(),
        "notes": storage.list_notes(),
    }


@app.get("/api/history")
def history() -> list[dict]:
    """Nur die sichtbaren Texte des bisherigen Gesprächs für die Oberfläche."""
    out: list[dict] = []
    for msg in storage.get_history()["messages"]:
        content = msg["content"]
        if msg["role"] == "user":
            if isinstance(content, str):
                out.append({"role": "user", "text": content.split("\n\n<aktueller_stand>")[0]})
        else:
            text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
            if text.strip():
                if out and out[-1]["role"] == "assistant":
                    out[-1]["text"] += "\n\n" + text
                else:
                    out.append({"role": "assistant", "text": text})
    return out


@app.post("/api/chat")
def chat(req: ChatRequest) -> StreamingResponse:
    def events():
        for event in agent.chat(req.message.strip()):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")


@app.post("/api/reset")
def reset() -> dict:
    storage.reset_history()
    return {"ok": True}


class TaskUpdate(BaseModel):
    status: str


@app.post("/api/tasks/{task_id}")
def set_task_status(task_id: str, body: TaskUpdate) -> dict:
    task = storage.update_task(task_id, status=body.status)
    return task or {"error": "not found"}
