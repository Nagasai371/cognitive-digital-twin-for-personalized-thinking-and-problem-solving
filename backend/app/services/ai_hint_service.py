"""AI-powered hint generation service — friendly, short, state-aware.

Design principles (from a student's perspective):
  1. A hint is ONE sentence. Never a paragraph.
  2. Point at ONE thing. Don't restate the problem.
  3. Sound like a friend leaning over your shoulder, not a textbook.
  4. Match the tone to what the user is doing right now:
     - stuck       → direct + actionable ("Try X.")
     - hesitating  → encouraging + specific ("You're close — what if Y?")
     - exploring   → validating + focused ("Good instinct. Stick with Z for 30s.")
     - debugging   → diagnostic + targeted ("Line N is where it breaks — check W.")
     - thinking    → leave them alone
     - rapid_progress → leave them alone
  5. Progressive disclosure: Level 1 = nudge, Level 2 = specific step,
     Level 3 = concrete pattern (never the full solution).

The AI is asked to produce ONLY the level requested. If the user clicks
"Tell me more", the frontend calls back with level=2 and we regenerate.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import httpx

from app.models.cognitive_profile import CognitiveProfile
from app.models.problem import Problem
from app.services.learning_style_service import LearningStyle, derive_learning_style


logger = logging.getLogger(__name__)

# Hard caps — much tighter than before.
MAX_HINT_CHARS_LEVEL_1 = 140   # ~1 sentence
MAX_HINT_CHARS_LEVEL_2 = 280   # ~2 sentences
MAX_HINT_CHARS_LEVEL_3 = 480   # ~3-4 sentences, includes a code snippet pattern
AI_TIMEOUT_SECONDS = 20


# ---------------------------------------------------------------------------
# Per-state tone instructions
# ---------------------------------------------------------------------------
# Each entry tells the AI how to phrase the hint based on the user's CURRENT
# micro-state. This is what makes the hint feel like it's reacting to the
# moment, not just dumping generic advice.
# ---------------------------------------------------------------------------
_STATE_TONES: dict[str, dict[str, str]] = {
    "stuck": {
        "tone": "direct and warm, like a friend who just noticed you're frozen",
        "instruction": (
            "Give ONE concrete first step they can take in the next 10 seconds. "
            "Do not explain the whole problem. Do not restate what they already know. "
            "Just point at the very next thing to type or check."
        ),
        "example": "Start with: for i, num in enumerate(nums): — that's your loop.",
    },
    "hesitating": {
        "tone": "encouraging, like a friend saying 'you're closer than you think'",
        "instruction": (
            "Acknowledge they're on the right track, then point at ONE specific "
            "thing they could try. Do not list options. Pick one and commit."
        ),
        "example": "You're close — what if you stored each number as you saw it?",
    },
    "exploring": {
        "tone": "validating, like a friend saying 'good instinct, let's focus'",
        "instruction": (
            "Validate that trying things is good, then suggest they commit to ONE "
            "approach for 30 seconds. Do not list every possible approach."
        ),
        "example": "Good instinct trying different things — pick the hash map one and run it.",
    },
    "debugging": {
        "tone": "diagnostic, like a friend helping you find a bug",
        "instruction": (
            "Point at the ONE line or expression most likely wrong, based on the "
            "error message. Suggest a single probe (a print statement, an edge "
            "case to test). Do not fix the bug for them."
        ),
        "example": "Line 4 returns None when the key isn't found — add a print before it.",
    },
    "reflecting": {
        "tone": "celebratory but brief",
        "instruction": (
            "Congratulate them in one short sentence, then offer ONE optional next "
            "step (a faster version, a cleaner refactor). Do not lecture."
        ),
        "example": "Nice — you solved it. Want to try an O(n) version next?",
    },
    "thinking": {
        "tone": "silent",
        "instruction": "Return the single word __NO_HINT__. The user is thinking — do not interrupt.",
        "example": "",
    },
    "rapid_progress": {
        "tone": "silent",
        "instruction": "Return the single word __NO_HINT__. The user is in flow — do not interrupt.",
        "example": "",
    },
    "typing": {
        "tone": "silent",
        "instruction": "Return the single word __NO_HINT__. The user is typing fluently — do not interrupt.",
        "example": "",
    },
    "idle": {
        "tone": "gentle nudge",
        "instruction": (
            "The user has been idle. Give ONE tiny first step to get them moving. "
            "Do not explain anything. Just one sentence with one action."
        ),
        "example": "Try writing the function signature first: def solution(nums, target):",
    },
}

_DEFAULT_TONE = _STATE_TONES["stuck"]


# ---------------------------------------------------------------------------
# Per-level format instructions
# ---------------------------------------------------------------------------
_LEVEL_FORMATS: dict[int, dict[str, Any]] = {
    1: {
        "name": "nudge",
        "max_chars": MAX_HINT_CHARS_LEVEL_1,
        "instruction": (
            "ONE sentence. Maximum 20 words. No code blocks, no markdown, no "
            "explanation. Just a single friendly pointer."
        ),
        "example": "Try storing each number as you see it — that's the key move.",
    },
    2: {
        "name": "specific step",
        "max_chars": MAX_HINT_CHARS_LEVEL_2,
        "instruction": (
            "ONE short paragraph (2-3 sentences max). Give a concrete next step "
            "the user can take right now. You may name a specific data structure "
            "or pattern, but do NOT write more than 10 characters of correct "
            "solution code."
        ),
        "example": (
            "Use a dictionary to remember numbers you've already seen. As you "
            "loop, check if (target - current) is already in the dictionary. "
            "If yes, you've found your pair."
        ),
    },
    3: {
        "name": "concrete pattern",
        "max_chars": MAX_HINT_CHARS_LEVEL_3,
        "instruction": (
            "Show a small code SNIPPET (3-5 lines max) that demonstrates the "
            "PATTERN, not the solution. Use a different variable name than the "
            "problem's. End with one sentence explaining the pattern."
        ),
        "example": (
            "# Pattern: hash map for O(1) lookups\n"
            "seen = {}\n"
            "for x in items:\n"
            "    if target - x in seen:\n"
            "        return [seen[target - x], i]\n"
            "    seen[x] = i\n"
            "This is the 'complement lookup' pattern."
        ),
    },
}


def _build_system_prompt(
    *,
    level: int,
    micro_state: str,
    style: LearningStyle,
    problem: Problem | None,
    user_code: str,
    cursor_line: int | None,
    selected_text: str | None,
    recent_errors: list[dict[str, Any]],
    attempt_count: int,
    time_since_last_edit_s: float,
) -> str:
    """Build the system prompt that instructs the AI how to behave."""
    tone = _STATE_TONES.get(micro_state, _DEFAULT_TONE)
    fmt = _LEVEL_FORMATS.get(level, _LEVEL_FORMATS[1])

    # If the state says "silent", short-circuit — return NO_HINT.
    if tone["tone"] == "silent":
        return "Return the single word: __NO_HINT__"

    # Build the problem context block — keep it short.
    problem_block = ""
    if problem is not None:
        # Truncate description to first 300 chars to keep the prompt tight.
        desc = problem.description.strip()[:300]
        problem_block = (
            f"PROBLEM: {problem.title} ({problem.category}, {problem.difficulty})\n"
            f"{desc}\n"
        )

    # Build the code context — only the relevant slice.
    code_block = ""
    if user_code.strip():
        # If we have a cursor line, show only a 15-line window around it.
        if cursor_line and cursor_line > 0:
            lines = user_code.split("\n")
            start = max(0, cursor_line - 8)
            end = min(len(lines), cursor_line + 7)
            window = "\n".join(
                f"{i+1:>3}{'>' if i+1 == cursor_line else ' '} {lines[i]}"
                for i in range(start, end)
            )
            code_block = f"USER'S CODE (cursor on line marked >):\n{window}\n"
        else:
            snippet = user_code if len(user_code) < 800 else user_code[:800] + "\n# ..."
            code_block = f"USER'S CODE:\n{snippet}\n"

    # Selection block — if the user has highlighted something, the AI should focus on it.
    selection_block = ""
    if selected_text and selected_text.strip():
        sel = selected_text.strip()[:200]
        selection_block = f"USER HAS HIGHLIGHTED THIS:\n{sel}\n"

    # Errors block — only the most recent, classified.
    errors_block = ""
    if recent_errors:
        last_err = recent_errors[0]
        err_msg = (
            last_err.get("error_message")
            or last_err.get("first_error")
            or ""
        ).strip()[:200]
        if err_msg:
            errors_block = f"LATEST ERROR:\n{err_msg}\n"

    # Attempt count + idle time — context the AI can use to calibrate.
    context_block = (
        f"ATTEMPTS SO FAR: {attempt_count}\n"
        f"SECONDS SINCE LAST EDIT: {int(time_since_last_edit_s)}\n"
    )

    style_block = (
        f"LEARNER STYLE: {style.name} — {style.description}"
    )

    return f"""You are a friendly peer mentor, not a teacher. You sound like a smart classmate leaning over to help.

{style_block}

{problem_block}

{code_block}

{selection_block}

{errors_block}

{context_block}

YOUR TONE RIGHT NOW: {tone['tone']}
{tone['instruction']}

FORMAT FOR THIS HINT (level {level} — {fmt['name']}):
{fmt['instruction']}

EXAMPLE of a good hint at this level:
{fmt['example']}

HARD RULES:
  - Maximum {fmt['max_chars']} characters.
  - Plain text only. No markdown headers. No emojis.
  - Never reveal the full solution. Never write more than 10 characters of correct solution code.
  - Address the student as "you", once.
  - If the user has highlighted something, focus your hint on THAT.
  - If there's an error, address the error specifically — don't give generic advice.
  - Sound human. Use contractions ("you're", "try", "let's"). Don't sound like a textbook.

Respond with ONLY the hint text. No preamble."""


def _call_gemini_chat(system_prompt: str) -> str | None:
    """Generate a hint using Gemini without logging secrets or student code."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    model = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite").strip()
    model = model.removeprefix("models/")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": "Give the hint now."}]}],
        "generationConfig": {"temperature": 0.3},
    }
    try:
        response = httpx.post(
            url, headers={"x-goog-api-key": api_key}, json=payload,
            timeout=AI_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        candidates = response.json().get("candidates") or []
        if not candidates:
            return None
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if text.strip():
            logger.info("Gemini generated a hint")
            return text.strip()
    except httpx.HTTPStatusError as exc:
        logger.warning("Gemini request failed: HTTP %s", exc.response.status_code)
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        logger.warning("Gemini request failed: %s", type(exc).__name__)
    return None


def _call_zai_chat(system_prompt: str) -> str | None:
    """Invoke the `z-ai chat` CLI and return the assistant's text content."""
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, prefix="zai_hint_"
        ) as out_file:
            out_path = Path(out_file.name)

        try:
            proc = subprocess.run(
                [
                    "z-ai", "chat",
                    "--system", system_prompt,
                    "--prompt", "Give the hint now.",
                    "--output", str(out_path),
                ],
                capture_output=True,
                text=True,
                timeout=AI_TIMEOUT_SECONDS,
            )

            if proc.returncode != 0:
                logger.warning(
                    "z-ai chat CLI returned non-zero: %s | stderr: %s",
                    proc.returncode,
                    proc.stderr[:300],
                )
                return None

            if not out_path.exists():
                return None

            payload = json.loads(out_path.read_text())
            choices = payload.get("choices") or []
            if not choices:
                return None
            content = choices[0].get("message", {}).get("content", "")
            return content.strip() or None

        finally:
            try:
                out_path.unlink()
            except OSError:
                pass

    except subprocess.TimeoutExpired:
        logger.warning("z-ai chat CLI timed out after %ss", AI_TIMEOUT_SECONDS)
        return None
    except Exception as exc:
        logger.exception("z-ai chat CLI call failed: %s", exc)
        return None


def _sanitize_hint(text: str, max_chars: int, *, preserve_newlines: bool = False) -> str:
    """Trim and enforce the hard length cap.

    For prose hints (level 1, 2) we collapse whitespace to a single space.
    For code-pattern hints (level 3) we preserve newlines so the snippet
    is readable.
    """
    if preserve_newlines:
        # Normalize line endings and trim trailing spaces per line, but keep
        # the line breaks so code snippets stay readable.
        lines = [line.rstrip() for line in text.splitlines()]
        cleaned = "\n".join(lines).strip()
        # Collapse runs of >2 blank lines into a single blank line.
        while "\n\n\n" in cleaned:
            cleaned = cleaned.replace("\n\n\n", "\n\n")
    else:
        cleaned = " ".join(text.split())
    # Strip leading "Hint:" or "Sure," or similar preamble the model sometimes adds.
    for prefix in ("Hint: ", "Hint:", "Sure! ", "Sure, ", "Okay, ", "Here's a hint: "):
        if cleaned.lower().startswith(prefix.lower()):
            cleaned = cleaned[len(prefix):]
            break
    if len(cleaned) > max_chars:
        # Try to cut at a sentence boundary.
        cutoff = cleaned[:max_chars]
        last_period = cutoff.rfind(".")
        if last_period > max_chars // 2:
            cleaned = cutoff[: last_period + 1]
        else:
            cleaned = cutoff.rstrip() + "…"
    return cleaned


def generate_ai_hint(
    *,
    strategy: str,
    profile: CognitiveProfile,
    problem: Problem | None,
    user_code: str,
    recent_errors: list[dict[str, Any]] | None = None,
    micro_state: str = "stuck",
    level: int = 1,
    cursor_line: int | None = None,
    selected_text: str | None = None,
    attempt_count: int = 0,
    time_since_last_edit_s: float = 0.0,
) -> tuple[str, bool]:
    """Generate a personalised hint via the AI engine.

    Returns (hint_text, used_ai):
      - hint_text: the final hint string (may be empty for NO_HINT)
      - used_ai: True if the AI engine produced the hint, False if we fell back
    """
    if strategy == "NO_INTERVENTION":
        return "", True

    style = derive_learning_style(profile)
    system_prompt = _build_system_prompt(
        level=level,
        micro_state=micro_state,
        style=style,
        problem=problem,
        user_code=user_code,
        cursor_line=cursor_line,
        selected_text=selected_text,
        recent_errors=recent_errors or [],
        attempt_count=attempt_count,
        time_since_last_edit_s=time_since_last_edit_s,
    )

    if system_prompt == "Return the single word: __NO_HINT__":
        return "", True

    raw = _call_gemini_chat(system_prompt)
    if raw is None:
        raw = _call_zai_chat(system_prompt)
    if raw is None:
        return "", False

    if raw.strip().upper() == "__NO_HINT__":
        return "", True

    fmt = _LEVEL_FORMATS.get(level, _LEVEL_FORMATS[1])
    # Level 3 (code pattern) preserves newlines so the snippet is readable.
    cleaned = _sanitize_hint(raw, fmt["max_chars"], preserve_newlines=(level >= 3))
    if not cleaned:
        return "", False

    return cleaned, True


def get_learning_style(profile: CognitiveProfile) -> LearningStyle:
    """Public convenience wrapper."""
    return derive_learning_style(profile)
