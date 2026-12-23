# Cognitive Digital Twin — Full System Architecture

> **Document version:** 1.0 (ready for tomorrow's review)
> **Diagram:** `architecture-diagram.png` (3008×5128, embedded below)

![System Architecture](architecture-diagram.png)

---

## 1. Overview

The Cognitive Digital Twin is a **passive, multimodal coding mentor**. It watches the user code, learns how their brain works across sessions, and slides in personalized AI hint cards when they get stuck — without the user ever having to ask for help.

The system is built as **four logical tiers**, with an optional **Phase 2 multimodal layer** (camera-based affect detection) that will fuse facial-expression signals with the existing behavioral + cognitive signals for more accurate stuck detection.

| Tier | Tech | Port | Role |
| --- | --- | --- | --- |
| 1. Client | Next.js 16 + React 19 + TypeScript + Tailwind + shadcn/ui | 3000 | The workspace the user sees + local signal collection |
| 2. Gateway | Caddy | 81 | Single public entry point, reverse-proxy to backend |
| 3. Backend | Python FastAPI + SQLAlchemy + scikit-learn | 8000 | The cognitive engine (11 services) |
| 4. Storage | SQLite | — | All cognitive state, sessions, events persist |
| External | z-ai chat CLI (GLM-4-Plus) | — | Generates personalized hints |

---

## 2. The four tiers in detail

### Tier 1 — Client Browser (port 3000)

The user never sees the system work — they only see the workspace and the hint cards. Everything runs in their browser.

**Current (built & running):**

- **Code Editor** — A lightweight Python editor (textarea + syntax-highlight backdrop). Emits 6 event types: keydown (per key, never raw timings), cursor move, selection (with text), paste (with char count), edit (with delta + comment/TODO detection), and scroll. These are the raw inputs to the signal collector.
- **Workspace Shell** — Single-page app with 5 views: Auth, Dashboard, Problem Picker, Workspace, Cognitive Profile.
- **Signal Collector Hook** — A 10-second rolling buffer of raw editor events that computes **27 derived behavioral features** every 2 seconds and pushes them to the backend. Raw keystroke timings are aggregated client-side (privacy rule: keystroke dynamics are biometric per Shadman 2025).
- **Silent Observer Hook** — Polls `/observe` every 15s, pushes a CODE_EDIT heartbeat every 10s, and surfaces auto-triggered interventions as floating pop-up cards.
- **TwinHUD** — The ambient "twin is watching" indicator (top-right of workspace). Shows the current micro-state (Typing/Thinking/Stuck/etc.) with a colored dot. Click-to-expand reveals confidence %, reason, cognitive load meter, session state mix, suggested action, and a privacy reassurance.
- **Intervention Card** — Compact 340px pop-up. Progressive disclosure: Level 1 (one sentence) → "Tell me more" (Level 2: 2-3 sentences) → "Show me a step" (Level 3: code pattern). Action buttons: Helpful / Not yet / Got it (each feeds a mid-session learning loop).
- **Auth Store (Zustand)** — JWT persisted in localStorage. Typed API client (`lib/api.ts`) injects `?XTransformPort=8000` to every relative-path request.

**Phase 2 (planned, shown in amber in the diagram):**

- **Camera Feed** — MediaPipe Face Mesh running 100% in-browser at 30fps. Extracts **7 affect features** per frame: `facial_valence`, `facial_arousal`, `expression_label`, `expression_confidence`, `gaze_quadrant`, `head_pose_stability`, `blink_rate`.
- **Affect Feature Extractor** — Runs entirely client-side. **Pixels never leave the browser** — only derived features (7 floats + 2 labels) are transmitted to the backend alongside the behavioral signals, at the same 2s cadence. If affect confidence is below 0.5 (poor lighting / webcam), gracefully degrades to behavioral-only fusion.

### Tier 2 — Caddy Gateway (port 81)

A single public entry point. Routes `/api/*` requests with the `XTransformPort=8000` query parameter to the Python backend; everything else goes to Next.js on port 3000. Handles CORS, reverse-proxy headers, and TLS termination in production.

### Tier 3 — Python FastAPI Backend (port 8000)

The cognitive engine. 11 services work together to detect when the user is stuck and generate personalized hints.

**Routes (5 routers):**

- `routes/workspace.py` — The biggest router. Sessions, run-code, submit, heartbeat, observe, signals, hint, hint/more (progressive levels), hint/micro-outcome (mid-session feedback).
- `routes/cognitive.py` — Profile, drift, recommendation, learning-style, strategy-effectiveness.
- `routes/auth.py` — Register / login / me with JWT + bcrypt.
- `routes/problems.py` — Problem catalog (list, get, create).
- `routes/dashboard.py` — Overview KPIs, recent sessions, intervention history, performance timeline.

**Services (11 modules):**

| Service | Role |
| --- | --- |
| `micro_state_service` | **The "watching each movement" layer.** 27 derived features → 9 micro-states (typing/thinking/hesitating/exploring/debugging/rapid_progress/stuck/reflecting/idle) at 2s cadence. In-memory rolling buffer (240 entries, ~8min). |
| `silent_observer_service` | 5 stuck signals (idle_freeze > 90s, stuck_loop = 3× same error, run_no_progress = 4 runs/60s, repeated_failures = 3 fails/30s, long_no_code > 180s) + 75s cooldown. Decides **when** to intervene. |
| `strategy_service` | Rule-based engine, 8 rules in priority order → picks one of 7 strategies (DIRECT_HINT, CONCEPTUAL_HINT, QUESTION_BASED_GUIDANCE, STEP_BY_STEP_GUIDANCE, DEBUGGING_GUIDANCE, EXAMPLE_BASED_GUIDANCE, NO_INTERVENTION). |
| `ai_hint_service` | **Uses z-ai chat CLI perfectly.** State-aware tone (different for stuck/hesitating/exploring/debugging) + level-aware format (L1 nudge / L2 step / L3 pattern) + rich context (cursor line, selection, errors, attempts). 20s timeout. |
| `intervention_service` | Orchestrates: pull context → call strategy engine → call AI → fall back to template if AI fails → stamp reason with `[ai|silent|L1|stuck]` marker. |
| `cognitive_twin_service` | **The memory.** EWMA (α=0.3) updates the 8 dimensions after each session. Snapshots into history for drift tracking. |
| `analyzer_service` | Computes 17 raw behavior features from session events (time-to-first-attempt, error_rate, retry_rate, hint_frequency, strategy_switch_frequency, etc.). |
| `learning_style_service` | Derives 4-style thinking preference from the 8 dimensions: analogy / math / experiment / balanced. Thresholds: 65 high / 45 low. |
| `outcome_service` | Reward calculation (+1 solved, +0.3 fast solve, +0.2 errors decreased, +0.2 no second hint, +0.5 independence bonus, -0.3 hint not useful). |
| `auth_service` | JWT creation + bcrypt password hashing. |
| `behavior_service` | Event recording (single + batch), event queries, count by type. |

**Phase 2 — `multimodal_fusion_service` (planned, shown in amber):**

Three-layer fusion of behavioral + affective + cognitive signals:

- **Layer 1 — Per-signal state inference:** Each signal source produces its own state label (behavior_state from micro_state_service, affect_state from the camera layer, profile_state from the cognitive profile).
- **Layer 2 — Cross-signal validation:** When signals agree (e.g., behavior="stuck" + affect="frustrated"), confidence is boosted. When they disagree (e.g., behavior="stuck" + affect="focused"), confidence is penalized (the user might be deep in thought, not actually stuck).
- **Layer 3 — Final state + recommended action:** Produces a single `FusedState` with boosted confidence, recommended strategy, level, tone, ZPD-edge flag, and intervention urgency.

The key disambiguation it enables: a 30-second pause + confused face → intervene; a 30-second pause + focused face → leave alone (deep thinking). Same behavior, opposite action. **Behavior is the ground truth; affect is the tie-breaker.**

### Tier 4 — Persistent Storage (SQLite)

A single `cognitive_twin.db` file. All cognitive state, sessions, events, and interventions persist across restarts. Migrations are auto-applied on startup via SQLAlchemy `create_all`.

**Tables:**

- `users` — id, username, email, bcrypt hash, is_active
- `sessions` — id, problem_id, started_at, ended_at, status, passed_all_tests, final_submission
- `behavior_events` — 14 event types (SESSION_START, CODE_EDIT, CODE_RUN, COMPILATION_ERROR, TEST_FAILURE, TEST_SUCCESS, HINT_REQUEST, HINT_VIEW, HINT_FEEDBACK, SUBMISSION, etc.) with a JSON metadata column
- `interventions` — strategy, confidence, reason, content, created_at
- `intervention_outcomes` — reward score, user_solved, time_after, evaluated_at
- `cognitive_profiles` — **The 8 EWMA dimensions** per user + aggregate stats
- `cognitive_profile_history` — Snapshots of the 8 dimensions after each session, for drift tracking

### External — AI Hint Engine (z-ai chat CLI)

Called by `ai_hint_service` via subprocess. Receives a tight system prompt with state-aware tone + level-aware format + rich context (problem, code window around cursor, highlighted text, errors, attempt count, learning style). Returns ONE short hint. 20s timeout. Falls back to rule-based templates on any failure.

---

## 3. Data flow — how a hint gets generated

Here's the end-to-end journey of a single hint, from user action to pop-up card:

```
1. User types in editor
   └→ CodeEditor emits keydown/cursor/edit events

2. Signal Collector (client) aggregates them in a 10s rolling buffer
   └→ Every 2s, computes 27 derived features
   └→ POST /api/workspace/sessions/{id}/signals

3. micro_state_service (backend) classifies into one of 9 micro-states
   └→ Records into in-memory rolling buffer (240 entries)
   └→ Returns {micro_state, confidence, cognitive_load, suggested_action}

4. Frontend updates TwinHUD with the new state
   └→ User sees "Typing" or "Stuck" or "Hesitating" etc.

5. Every 15s, Silent Observer Hook polls /observe
   └→ silent_observer_service checks 5 stuck signals + cooldown
   └→ If stuck AND out of cooldown:
       └→ create_intervention(triggered_by="silent", level=1, micro_state="stuck")

6. intervention_service orchestrates the hint:
   ├→ Pull context: code, cursor line, selection, errors, attempts, time since edit
   ├→ strategy_service.predict_strategy → picks CONCEPTUAL_HINT
   ├→ learning_style_service.derive_learning_style → "balanced"
   ├→ ai_hint_service.generate_ai_hint (state-aware prompt → z-ai chat CLI)
   │    └→ Returns ONE sentence, ≤140 chars
   └→ Falls back to template if AI fails

7. Intervention stored in DB with reason: "[ai|silent|L1|stuck] Default strategy: ..."

8. /observe endpoint returns intervention to frontend
   └→ Silent Observer Hook surfaces it via onSilentIntervention callback
   └→ InterventionCard slides in (animate-hint-slide-in)

9. User clicks "Tell me more"
   └→ POST /api/workspace/sessions/{id}/hint/more {level: 2}
   └→ intervention_service regenerates at L2 (≤280 chars, 2-3 sentences)
   └→ Card content replaced in-place (no new card spawned)

10. User clicks "Helpful"
    └→ POST /api/workspace/sessions/{id}/hint/micro-outcome {rating: "helpful"}
    └→ Records HINT_FEEDBACK event + stamps intervention reason
    └→ Influences next strategy decision within same session

11. User ends session (Exit button)
    └→ POST /api/workspace/sessions/{id}/end
    └→ cognitive_twin_service.update_profile_from_session
        ├→ analyzer_service.compute_features (17 features)
        ├→ _compute_X_score for each of 8 dimensions
        └→ EWMA: new = 0.7 * old + 0.3 * new_observation
    └→ snapshot_profile (for drift tracking)
    └→ clear_session_state (drop in-memory micro-state buffer)

12. Dashboard reads the updated profile
    └→ Cognitive radar chart updates with new scores
    └→ Learning style may shift (balanced → analogy, etc.)
```

---

## 4. The cognitive model

### 8 EWMA-smoothed dimensions (session-level traits)

| Dimension | Higher is better? | What it measures |
| --- | --- | --- |
| `planning_score` | Yes | Time spent thinking before coding |
| `debugging_score` | Yes | Effectiveness at recovering from errors |
| `persistence_score` | Yes | How long you keep trying before giving up |
| `exploration_score` | Yes | Whether you try multiple approaches |
| `verification_score` | Yes | How rigorously you test |
| `hint_dependency` | **No** | How often you rely on hints |
| `strategy_switching` | Yes | Whether you change approach mid-session |
| `optimization_awareness` | Yes | Whether you reach for optimal data structures |

These update via **Exponentially Weighted Moving Average** with `α = 0.3`:
```
new_score = (1 - α) * old_score + α * new_observation
```

### 9 micro-states (real-time, 2s cadence)

| State | Signal pattern | Suggested action |
| --- | --- | --- |
| `typing` | Sustained burst, low deletion ratio | Don't interrupt flow |
| `thinking` | Pre-edit pause 5-60s | Let them think |
| `hesitating` | Short pauses between small edits + moderate deletions | Observe (ZPD edge) |
| `exploring` | Multiple bursts + bulk deletions + high edit distance | Observe (ZPD edge) |
| `debugging` | Error + re-reading code + small targeted edits | Observe |
| `rapid_progress` | High edit distance + low deletion + passing runs | Don't interrupt flow |
| `stuck` | 3+ identical runs OR same error 3× OR >60s idle | **Intervene now** |
| `reflecting` | Post-success + comment toggling + low edit distance | Celebrate |
| `idle` | No activity | Wait |

### 4 derived learning styles

| Style | Triggered when | What the AI hint does |
| --- | --- | --- |
| `analogy` | exploration ≥ 65 AND hint_dep < 45 AND verification < 45 | Lead with a real-world metaphor |
| `math` | planning ≥ 65 AND verification ≥ 65 AND strategy_switching < 45 | Lead with a formula/invariant |
| `experiment` | debugging ≥ 65 AND persistence ≥ 65 AND optimization < 45 | Suggest a tiny probe (print/observe) |
| `balanced` | (default) | Concrete example + one formal property |

### Phase 2 — Affective states (camera-derived)

| Affect | What it means | How it's used in fusion |
| --- | --- | --- |
| `confused` | User's expression shows uncertainty | Boosts confidence of "stuck" signal |
| `frustrated` | User's expression shows negative valence + high arousal | Escalates to L2 hint faster |
| `focused` | User's expression shows concentration | Penalties "stuck" signal (might be deep thinking) |
| `bored` | User's expression shows low arousal, looking away | Nudge to re-engage |
| `surprised` | User's expression shows unexpected result | Likely an "aha" moment — don't interrupt |
| `curious` | User's expression shows interest | Leave them exploring |
| `neutral` | No clear affect | Use behavioral signals only |

---

## 5. The fusion rules (Phase 2)

The most valuable use of the camera layer is **disambiguation** — breaking ties when behavior is ambiguous:

| Behavior | Affect | What it really means | Action |
| --- | --- | --- | --- |
| 30s pause | confused | Stuck — intervene | L1 hint, gentle tone |
| 30s pause | focused | Thinking — leave alone | No intervention |
| Bulk deletions | frustrated | Give up incoming | Gentle nudge |
| Bulk deletions | curious | Productive exploration | Leave alone |
| Rapid typing | frustrated | Frantic thrashing | Stabilize with direct hint |
| Rapid typing | focused | Flow state | Leave alone |
| 3 identical runs | frustrated + high hint_dep | Truly stuck | L2 hint, fast |
| 3 identical runs | confused + low hint_dep | Stuck but independent | L1 hint, give them a chance |

The cognitive profile further adjusts aggressiveness:

- **High hint_dependency user** + frustrated → intervene immediately
- **Low hint_dependency user** + frustrated → wait 30 more seconds (they prefer to solve independently)
- **High persistence user** + confused → let them struggle (ZPD edge)
- **Low persistence user** + confused → intervene faster (they'll give up)

---

## 6. Privacy architecture

| Data type | Where it's processed | What's transmitted | What's stored |
| --- | --- | --- | --- |
| Keystroke timings | Browser only (signal collector) | NEVER transmitted | NEVER stored |
| Camera pixels | Browser only (MediaPipe Face Mesh) | NEVER transmitted | NEVER stored |
| Derived behavioral features (27) | Browser → backend | Every 2s, via `/signals` endpoint | Aggregated into EWMA dimensions |
| Derived affective features (7) | Browser → backend | Every 2s, alongside behavioral | Aggregated into session events |
| Code snapshots | Backend | On every CODE_RUN / heartbeat | In `behavior_events.metadata_json` |
| Cognitive profile (8 dims) | Backend | On every session end | In `cognitive_profiles` table |
| Profile history | Backend | On every session end | In `cognitive_profile_history` table |

**Principle:** raw biometric data (keystroke timings, camera pixels) **never leaves the user's device**. Only derived aggregates are transmitted. This is the Shadman 2025 rule (keystroke dynamics are biometric) applied to both signal sources.

---

## 7. API surface (summary)

| Endpoint group | Methods | Purpose |
| --- | --- | --- |
| `/api/auth/*` | POST register/login, GET me | JWT auth + bcrypt |
| `/api/problems/*` | GET list/get | Problem catalog |
| `/api/workspace/sessions/*` | POST/GET | Session lifecycle |
| `/api/workspace/sessions/{id}/run-code` | POST | Execute Python against visible tests |
| `/api/workspace/sessions/{id}/submit` | POST | Execute against all tests (including hidden) |
| `/api/workspace/sessions/{id}/heartbeat` | POST | Push CODE_EDIT event every 10s |
| `/api/workspace/sessions/{id}/observe` | GET | Silent observer poll every 15s |
| `/api/workspace/sessions/{id}/signals` | POST | Push derived features every 2s (Phase 2: + affect features) |
| `/api/workspace/sessions/{id}/micro-states` | GET | Rolling history for dashboard viz |
| `/api/workspace/sessions/{id}/hint` | POST | Request L1 hint (manual) |
| `/api/workspace/sessions/{id}/hint/more` | POST | Request L2/L3 hint (progressive disclosure) |
| `/api/workspace/sessions/{id}/hint/micro-outcome` | POST | Record Helpful/Not yet/Dismissed |
| `/api/cognitive/profile/*` | GET | Profile, drift, recommendation, learning-style |
| `/api/dashboard/*` | GET | Overview, recent sessions, performance, intervention history |

Interactive API docs at `http://localhost:8000/docs` (Swagger UI).

---

## 8. Technology stack summary

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 16, React 19, TypeScript 5, Tailwind CSS 4, shadcn/ui (52 components), Zustand, Recharts |
| Backend | Python 3.12, FastAPI 0.115, SQLAlchemy 2.0, Pydantic 2.9, scikit-learn 1.5, bcrypt, python-jose (JWT) |
| Storage | SQLite (single file, auto-migrated) |
| AI Engine | z-ai chat CLI (GLM-4-Plus) via subprocess |
| Gateway | Caddy (reverse proxy + TLS) |
| Phase 2: Camera | MediaPipe Face Mesh (in-browser, 30fps) |

---

## 9. Status (for tomorrow's review)

| Component | Status |
| --- | --- |
| 4-tier architecture (client / gateway / backend / storage) | ✅ Built & running |
| 8 EWMA cognitive dimensions + EWMA updates | ✅ Built |
| 9 micro-states @ 2s cadence + 27 derived features | ✅ Built |
| 5 silent observer stuck signals + 75s cooldown | ✅ Built |
| AI hint engine (state-aware + level-aware + progressive disclosure) | ✅ Built |
| TwinHUD (visible inference, click-to-expand) | ✅ Built |
| Mid-session feedback loop (Helpful/Not yet) | ✅ Built |
| Privacy-first design (raw biometrics never leave browser) | ✅ Built |
| 8 seeded LeetCode problems | ✅ Built |
| End-to-end verified via agent-browser | ✅ Verified |
| **Phase 2: Camera layer (MediaPipe + multimodal fusion)** | 🟡 Designed, not yet built |
| **Phase 2: Fusion service (cross-signal validation)** | 🟡 Designed, not yet built |

The current system is fully functional and ready for review. The Phase 2 multimodal layer is designed and documented — it can be built next as an A/B test against the behavioral-only baseline to measure whether affect signals actually improve hint quality.

---

## 10. Research grounding

This architecture synthesizes findings from:

- **Corbett & Anderson (1994)** — Knowledge Tracing, ACT Programming Tutor
- **Brown et al. (2014)** — Blackbox project (BlueJ IDE telemetry)
- **Price et al. (2020)** — ProgSnap2 (standardized programming event log format)
- **Bosch & D'Mello (2017)** — Affective experience of novice programmers (basis for Phase 2)
- **D'Mello & Graesser (2012)** — Multimodal affect detection in ITS (basis for fusion)
- **Shrestha et al. (2022)** — Pausing While Programming
- **Conijn et al. (2019)** — Keystroke features + cognitive load
- **Bull & Kay (2013)** — Open Learner Models (basis for TwinHUD)
- **Sweller (1988, 2024)** — Cognitive Load Theory
- **Zimmerman (2000, 2002)** — Self-Regulated Learning
- **Ericsson et al. (1993)** — Deliberate practice
- **Vygotsky (1978)** — Zone of Proximal Development
- **Sclater (2016)** — Learning analytics code of practice
- **Shadman (2025)** — Keystroke dynamics as biometric (privacy rule)
