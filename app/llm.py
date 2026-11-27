"""Gemini REST client with top-3 model fallback and structured interview/spec prompts."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.config import GEMINI_API_KEY, GEMINI_MODELS
from app.database import merge_checklist

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class LLMError(RuntimeError):
    """Raised when all configured Gemini models fail."""


def _extract_json(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


async def _call_gemini_json(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.3,
) -> tuple[dict[str, Any], str]:
    if not GEMINI_API_KEY:
        raise LLMError("GEMINI_API_KEY is not configured in .env")

    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
        },
    }

    errors: list[str] = []
    async with httpx.AsyncClient(timeout=45.0) as client:
        for model in GEMINI_MODELS:
            url = f"{GEMINI_BASE_URL}/{model}:generateContent"
            try:
                resp = await client.post(
                    url,
                    params={"key": GEMINI_API_KEY},
                    json=payload,
                )
            except httpx.RequestError as exc:
                errors.append(f"{model}: network error ({exc})")
                continue

            if resp.status_code in RETRYABLE_STATUS_CODES:
                errors.append(f"{model}: HTTP {resp.status_code}")
                continue

            if resp.status_code >= 400:
                errors.append(f"{model}: HTTP {resp.status_code} {resp.text[:200]}")
                continue

            try:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                parsed = _extract_json(text)
                return parsed, model
            except (KeyError, IndexError, json.JSONDecodeError) as exc:
                errors.append(f"{model}: invalid JSON response ({exc})")
                continue

    raise LLMError("All Gemini models failed: " + "; ".join(errors))


def _format_transcript(messages: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for m in messages:
        speaker = "Interviewer" if m["role"] == "assistant" else "Client"
        lines.append(f"{speaker}: {m['content']}")
    return "\n".join(lines)


INTERVIEW_SYSTEM_PROMPT = """You are SpecTalk, a calm, sharp, friendly software discovery interviewer.
Your job is to interview a client about the software they want built, and maintain a checklist of 6 required developer topics:
1. "problem": Problem & Goal (what problem it solves, why build it)
2. "users": Users & Roles (who will use it, and whether they need different permissions/access levels)
3. "features": Main Features (core workflows, key screens/actions)
4. "data": Data to Store (what records, fields, files, or history the system must save)
5. "integrations": Integrations (login/SSO, payments, email/SMS, calendars, existing tools, or "none needed")
6. "deadline_budget": Deadline & Budget (target launch date, timeline, budget range or constraints)

STRICT RULES:
- Extract everything the client ALREADY answered from their description and immediately mark those checklist items "complete" (or "needs_clarification" if a critical detail is missing). Never ask about something they already clearly explained.
- Ask ONLY ONE short, focused question at a time about the NEXT remaining incomplete item. Never bundle multiple questions.
- Keep your reply brief and natural (1-2 short sentences max). Do not recite long summaries of what they just said.
- Keep the interview efficient: mark an item "complete" once a developer has enough practical detail to start designing it. Only mark "needs_clarification" and ask a follow-up when a key requirement is genuinely vague (e.g., "users will log in" without saying who the users are or their roles).
- When all 6 items are "complete", set "is_ready_for_spec": true and tell the client in 1 short sentence that you have everything needed and they can click "Generate Spec" to review and download it.

Return ONLY valid JSON matching this exact schema:
{
  "reply": "string (your single next question or closing message)",
  "session_title": "string (short 3-6 word project name once known, or empty string)",
  "checklist": {
    "problem": {"status": "pending|needs_clarification|complete", "summary": "string", "notes": "string"},
    "users": {"status": "pending|needs_clarification|complete", "summary": "string", "notes": "string"},
    "features": {"status": "pending|needs_clarification|complete", "summary": "string", "notes": "string"},
    "data": {"status": "pending|needs_clarification|complete", "summary": "string", "notes": "string"},
    "integrations": {"status": "pending|needs_clarification|complete", "summary": "string", "notes": "string"},
    "deadline_budget": {"status": "pending|needs_clarification|complete", "summary": "string", "notes": "string"}
  },
  "is_ready_for_spec": false
}"""


async def run_interview_turn(
    messages: list[dict[str, Any]],
    current_checklist: dict[str, Any],
) -> tuple[dict[str, Any], str]:
    """Run one discovery interview turn and return (structured_result, model_used)."""
    user_prompt = (
        f"CURRENT CHECKLIST STATE:\n{json.dumps(current_checklist, indent=2)}\n\n"
        f"CONVERSATION TRANSCRIPT:\n{_format_transcript(messages)}\n\n"
        "Update the checklist based on everything the client has said so far, and respond with your next single question."
    )
    raw, model_used = await _call_gemini_json(INTERVIEW_SYSTEM_PROMPT, user_prompt, temperature=0.3)

    checklist = merge_checklist(raw.get("checklist"))
    all_complete = all(item["status"] == "complete" for item in checklist.values())
    is_ready = bool(raw.get("is_ready_for_spec")) or all_complete

    result = {
        "reply": str(raw.get("reply") or "Could you tell me a bit more about what you'd like built?").strip(),
        "session_title": str(raw.get("session_title") or "").strip(),
        "checklist": checklist,
        "is_ready_for_spec": is_ready,
    }
    return result, model_used


SPEC_SYSTEM_PROMPT = """You are a senior solutions architect turning a client discovery interview into a clean, developer-ready Software Requirements Specification.
Be concrete, honest, and practical. Never invent requirements that weren't discussed; if something is still unclear or was skipped, list it under "open_questions".

Return ONLY valid JSON matching this exact schema:
{
  "project_title": "string",
  "summary": "string (2-4 sentence executive overview of the problem, target users, and solution)",
  "user_roles": [
    {"role": "string", "description": "string", "permissions": ["string"]}
  ],
  "feature_list": [
    {"name": "string", "description": "string", "priority": "Must-have|Should-have|Nice-to-have"}
  ],
  "data_fields": [
    {"entity": "string", "fields": ["string"], "notes": "string"}
  ],
  "integrations": [
    {"name": "string", "purpose": "string"}
  ],
  "timeline_and_budget": {
    "deadline": "string",
    "budget": "string",
    "constraints": "string"
  },
  "open_questions": ["string"],
  "priorities": {
    "mvp_scope": ["string"],
    "phase_2": ["string"]
  }
}"""


async def generate_requirements_spec(
    messages: list[dict[str, Any]],
    checklist: dict[str, Any],
) -> tuple[dict[str, Any], str]:
    """Generate the final structured requirements document."""
    user_prompt = (
        f"CHECKLIST SUMMARY:\n{json.dumps(checklist, indent=2)}\n\n"
        f"FULL DISCOVERY TRANSCRIPT:\n{_format_transcript(messages)}\n\n"
        "Generate the complete, developer-ready requirements specification JSON."
    )
    raw, model_used = await _call_gemini_json(SPEC_SYSTEM_PROMPT, user_prompt, temperature=0.2)
    return raw, model_used
