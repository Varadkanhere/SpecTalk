"""FastAPI application for SpecTalk conversational requirements collector."""

from __future__ import annotations

import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import database as db
from app.config import GEMINI_MODELS
from app.exporter import spec_to_markdown, spec_to_pdf
from app.llm import LLMError, generate_requirements_spec, run_interview_turn

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

OPENING_GREETING = (
    "Hi! I'm SpecTalk, your project discovery assistant. "
    "In a sentence or two, what problem are you trying to solve, or what software do you want built?"
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="SpecTalk", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class CreateSessionRequest(BaseModel):
    mode: Literal["text", "voice"] = "text"


class UpdateModeRequest(BaseModel):
    mode: Literal["text", "voice"]


class SendMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=6000)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    return slug or "spectalk-requirements"


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health() -> dict[str, object]:
    return {"status": "ok", "models": GEMINI_MODELS}


@app.get("/api/sessions")
async def list_sessions() -> dict[str, object]:
    return {"sessions": db.list_sessions()}


@app.post("/api/sessions")
async def create_session(req: CreateSessionRequest) -> dict[str, object]:
    session = db.create_session(mode=req.mode)
    db.add_message(session["id"], "assistant", OPENING_GREETING, model_used="system")
    return {
        "session": db.get_session(session["id"]),
        "messages": db.get_messages(session["id"]),
    }


@app.get("/api/sessions/{session_id}")
async def get_session(session_id: str) -> dict[str, object]:
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return {
        "session": session,
        "messages": db.get_messages(session_id),
    }


@app.patch("/api/sessions/{session_id}/mode")
async def switch_mode(session_id: str, req: UpdateModeRequest) -> dict[str, object]:
    session = db.update_session_mode(session_id, req.mode)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"session": session}


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str) -> dict[str, object]:
    if not db.delete_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    return {"deleted": True}


@app.post("/api/sessions/{session_id}/messages")
async def send_message(session_id: str, req: SendMessageRequest) -> dict[str, object]:
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    user_text = req.content.strip()
    if not user_text:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    user_msg = db.add_message(session_id, "user", user_text)
    history = db.get_messages(session_id)

    try:
        turn, model_used = await run_interview_turn(history, session["checklist"])
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    assistant_msg = db.add_message(session_id, "assistant", turn["reply"], model_used=model_used)
    new_status = "ready_for_spec" if turn["is_ready_for_spec"] else "active"
    updated_session = db.update_session_state(
        session_id,
        title=turn["session_title"] or None,
        status=new_status,
        checklist=turn["checklist"],
    )

    return {
        "session": updated_session,
        "user_message": user_msg,
        "assistant_message": assistant_msg,
        "model_used": model_used,
        "is_ready_for_spec": turn["is_ready_for_spec"],
    }


@app.post("/api/sessions/{session_id}/spec")
async def generate_spec(session_id: str) -> dict[str, object]:
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    messages = db.get_messages(session_id)
    if len([m for m in messages if m["role"] == "user"]) == 0:
        raise HTTPException(status_code=400, detail="Have at least one exchange before generating a spec.")

    try:
        spec, model_used = await generate_requirements_spec(messages, session["checklist"])
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    updated_session = db.update_session_state(
        session_id,
        title=spec.get("project_title") or session["title"],
        status="completed",
        spec=spec,
    )
    return {
        "session": updated_session,
        "spec": spec,
        "model_used": model_used,
    }


@app.get("/api/sessions/{session_id}/export/markdown")
async def export_markdown(session_id: str) -> Response:
    session = db.get_session(session_id)
    if not session or not session.get("spec"):
        raise HTTPException(status_code=404, detail="Generated spec not found for this session")

    md = spec_to_markdown(session["spec"])
    filename = f"{_slugify(session['spec'].get('project_title') or session['title'])}.md"
    return Response(
        content=md.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/sessions/{session_id}/export/pdf")
async def export_pdf(session_id: str) -> Response:
    session = db.get_session(session_id)
    if not session or not session.get("spec"):
        raise HTTPException(status_code=404, detail="Generated spec not found for this session")

    pdf_bytes = spec_to_pdf(session["spec"])
    filename = f"{_slugify(session['spec'].get('project_title') or session['title'])}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
