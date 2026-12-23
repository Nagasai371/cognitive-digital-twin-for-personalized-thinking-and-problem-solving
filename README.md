# Cognitive Digital Twin for Personalized Thinking and Problem Solving

An LLM-powered personalized coding mentor that observes coding behavior,
builds adaptive cognitive profiles, and generates context-aware hints
without directly revealing complete solutions.

## Key Features

- Gemini 3.1 Flash Lite integration
- Context-aware AI coding assistance
- State-aware and level-aware prompt engineering
- Three-level progressive hint generation
- Real-time behavioral analysis using 27 derived features
- Nine cognitive micro-states
- Eight-dimensional adaptive cognitive profiling
- Automatic stuck detection and intervention
- Python code execution and test-case validation
- Personalized learning strategies and feedback
- Rule-based fallback when LLM services are unavailable

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI |
| LLM | Google Gemini 3.1 Flash Lite |
| LLM Integration | REST API, HTTPX |
| Machine Learning | scikit-learn, NumPy |
| Database | SQLite, SQLAlchemy |
| Authentication | JWT, bcrypt |
| Version Control | Git, GitHub |
## Table of contents

1. [Prerequisites](#prerequisites)
2. [Quick start (3 steps)](#quick-start-3-steps)
3. [Manual setup](#manual-setup)
4. [Using the application](#using-the-application)
5. [LLM Integration and Context Engineering](#llm-integration-and-context-engineering)
6. [Architecture overview](#architecture-overview)
7. [The cognitive model](#the-cognitive-model)
8. [Troubleshooting (Windows)](#troubleshooting-windows)
9. [Project structure](#project-structure)
10. [API reference](#api-reference)
11. [Roadmap](#roadmap)
12. [License](#license)
13. [Research grounding](#research-grounding)

---

## Prerequisites

### 1. Python 3.10+ (for the backend)

Download from: **https://www.python.org/downloads/windows/**

⚠️ **Important:** During installation, make sure to check **"Add Python to PATH"** at the bottom of the installer. Without this, the batch scripts won't find Python.

Verify:
```cmd
python --version
pip --version
```

### 2. Node.js 20.9+ (LTS recommended)

Download from: **https://nodejs.org/**

The LTS version is recommended. The installer adds Node to PATH automatically.

Verify:
```cmd
node --version
npm --version
```

### 3. (Optional) Bun — faster package manager

If you want faster installs, install Bun:
```cmd
powershell -c "irm bun.sh/install.ps1 | iex"
```

Not required — npm works fine.

### 4. (Optional) Caddy — for the gateway

Only needed if you want to serve everything through a single port (81) like the sandbox does. For local development you can skip this — just access the frontend on port 3000 and it will proxy API calls to port 8000.

Download from: **https://caddyserver.com/docs/install** (Windows binary)

---

## Quick start (3 steps)

### Step 1: Unzip

Unzip `cognitive-digital-twin-win.zip` to a folder, e.g. `C:\Projects\cognitive-digital-twin`.

### Step 2: Start both servers

Double-click **`scripts\start-all.bat`**.

This will:
1. Create a Python virtual environment in `backend\venv\` (first run only)
2. Install all Python dependencies (first run only)
3. Install all Node.js dependencies (first run only)
4. Start the backend on **http://localhost:8000** in one window
5. Start the frontend on **http://localhost:3000** in another window

### Step 3: Open the app

Open your browser to: **http://localhost:3000**

You should see the login screen. Click "Don't have an account? Sign up" to register, then start solving problems.

---

## Manual setup

If you prefer to run commands manually instead of using the batch scripts:

### Backend (manual)

```cmd
REM Open Command Prompt (cmd) or PowerShell

cd C:\Projects\cognitive-digital-twin\backend

REM Create virtual environment
python -m venv venv

REM Activate it (Windows uses Scripts, not bin)
venv\Scripts\activate

REM Install dependencies
pip install -r requirements.txt

REM Start the server
python run.py
```

The backend will be available at **http://localhost:8000**. API docs at **http://localhost:8000/docs**.

### Frontend (manual)

```cmd
REM Open a new Command Prompt window

cd C:\Projects\cognitive-digital-twin\frontend

REM Install dependencies
npm install

REM Start the dev server
npx next dev -p 3000
```

The frontend will be available at **http://localhost:3000**.

### (Optional) Caddy gateway

If you want to serve everything through port 81:

1. Download the Caddy Windows binary from https://caddyserver.com/download
2. Place `caddy.exe` in the project root (next to `Caddyfile`)
3. Run:
```cmd
caddy run --config Caddyfile
```
Then access the app at **http://localhost:81**.

---

## Using the application

### 1. Register an account

Click "Don't have an account? Sign up" on the login screen. Enter a username, email, and password (at least 6 characters).

### 2. Solve a problem

Click **Solve** → pick any problem (e.g. *Two Sum*). The workspace will open with:
- **Left panel:** problem description + visible test cases
- **Right panel:** code editor + Results tab
- **Top bar:** Exit / Hint / Run / Submit buttons + the TwinHUD indicator

### 3. Watch the TwinHUD

The small indicator in the top-right shows what the twin currently sees:
- **Typing** (teal) — you're in flow, the system stays quiet
- **Thinking** (purple) — productive pause, the system waits
- **Hesitating** (amber) — confidence wavering, the system watches closely
- **Exploring** (purple) — multiple approaches, at the ZPD edge
- **Debugging** (red) — active verification loop
- **Stuck** (red) — the system will slide in a hint card

Click the indicator to expand it and see: confidence %, reason, cognitive load meter, session state mix, and a privacy reassurance.

### 4. Get a hint

Two ways:
- **Manual:** Click the **Hint** button in the top bar
- **Silent:** Stop typing for ~90 seconds, or press Run 3 times with the same broken code — the system auto-detects you're stuck and slides in a hint card

### 5. Progressive hints

Each hint card starts at **Level 1** (one short sentence). Click:
- **"Tell me more"** → Level 2 (2-3 sentences with a specific step)
- **"Show me a step"** → Level 3 (a code pattern snippet with different variable names)

### 6. Give feedback

Each hint card has **Helpful** / **Not yet** / **Got it** buttons. Your feedback influences the next hint decision within the same session.

### 7. Check your cognitive profile

Click **Profile** in the top nav to see:
- The 8-dimension radar chart (planning, debugging, persistence, exploration, verification, hint dependency, strategy switching, optimization awareness)
- Your derived learning style (analogy / math / experiment / balanced)
- Strategy effectiveness table

The profile updates after each session ends (click **Exit** in the workspace to properly end a session).

---

## LLM Integration and Context Engineering

The AI hint engine integrates Google Gemini through its REST API
using HTTPX.

### Prompt Engineering

The system constructs dynamic prompts based on:

- Current coding problem
- User's existing source code
- Cursor position and selected code
- Previous errors and attempts
- Detected cognitive state
- Learner's cognitive profile
- Selected intervention strategy
- Requested hint level

The prompts encourage independent problem solving rather than
directly generating complete answers.

### Progressive Hint Generation

| Level | Purpose |
|---|---|
| L1 | Short contextual nudge |
| L2 | Detailed explanation of the issue |
| L3 | Relevant coding pattern or guided step |

### Manual LLM Evaluation

The application was manually evaluated using the Two Sum problem.

| Test | Observation |
|---|---|
| Gemini API connectivity | Successfully generated a response |
| Context awareness | Identified an incorrect dictionary lookup |
| Error localization | Identified the mistake on line 6 |
| Progressive hints | L2 provided more detail than L1 |
| Solution disclosure | Hints avoided revealing the complete solution |
| Code execution | All three visible test cases passed |
| Hidden test validation | Incorrect expected output identified and corrected |

### Known Limitations

- Submission-aware hints require further improvement.
- Learner-specific personalization requires broader evaluation.
- Level 3 hint quality requires additional testing.
- LLM availability depends on API access and usage limits.
- The application is a local development prototype and has not
  undergone a complete production security audit.

### Privacy

Raw behavioral signals are processed locally in the browser.
Relevant coding context is sent to the configured LLM provider
when AI-generated hints are requested.

## Architecture overview

The system has 4 tiers:

| Tier | Tech | Port | Role |
| --- | --- | --- | --- |
| 1. Client | Next.js 16 + React 19 + TypeScript + Tailwind + shadcn/ui | 3000 | The workspace + local signal collection |
| 2. Gateway | Caddy (optional) | 81 | Single entry point, reverse-proxy |
| 3. Backend | Python FastAPI + SQLAlchemy + scikit-learn | 8000 | The cognitive engine (11 services) |
| 4. Storage | SQLite | — | All cognitive state persists across restarts |

### Data flow (simplified)

```
User types in editor
  → Signal Collector (browser) aggregates events every 2s
  → 27 derived features pushed to backend
  → Micro-state Detector classifies into 9 states
  → TwinHUD shows the user what the twin sees
  → Silent Observer (every 15s) checks if stuck
  → If stuck: Strategy Engine picks a strategy
  → AI Hint Engine generates a personalized hint (≤140 chars)
  → Hint card slides in
  → User clicks Helpful/Not yet → feedback loop
  → Session ends → EWMA updates 8 cognitive dimensions
```

See **`ARCHITECTURE.md`** and **`architecture-diagram.png`** for the full detailed architecture.

---

## The cognitive model

### 8 EWMA-smoothed dimensions (updated per session)

| Dimension | What it measures | Higher is better? |
| --- | --- | --- |
| `planning_score` | Time spent thinking before coding | Yes |
| `debugging_score` | Effectiveness at recovering from errors | Yes |
| `persistence_score` | How long you keep trying before giving up | Yes |
| `exploration_score` | Whether you try multiple approaches | Yes |
| `verification_score` | How rigorously you test | Yes |
| `hint_dependency` | How often you rely on hints | **No** (lower = more independent) |
| `strategy_switching` | Whether you change approach mid-session | Yes |
| `optimization_awareness` | Whether you reach for optimal data structures | Yes |

These update via **Exponentially Weighted Moving Average** with α = 0.3:
```
new_score = 0.7 × old_score + 0.3 × new_observation
```

### 9 real-time micro-states (updated every 2 seconds)

`typing` · `thinking` · `hesitating` · `exploring` · `debugging` · `rapid_progress` · `stuck` · `reflecting` · `idle`

### 4 derived learning styles

| Style | When | What the AI does |
| --- | --- | --- |
| `analogy` | High exploration + low hint dep + low verification | Leads with a real-world metaphor |
| `math` | High planning + high verification + low switching | Leads with a formula/invariant |
| `experiment` | High debugging + high persistence + low optimization | Suggests a tiny probe (print/observe) |
| `balanced` | (default) | Concrete example + one formal property |

### Privacy

- Raw keystroke timings are **biometric** (Shadman 2025) — they never leave the browser
- Only derived aggregates (burst counts, deletion ratios, pause counts) are transmitted
- The backend never sees your raw typing rhythm
- Camera layer (Phase 2, planned) will follow the same rule: pixels never leave the browser

---

## Troubleshooting (Windows)

### "python is not recognized as an internal or external command"

Python isn't on PATH. Fix:
1. Re-run the Python installer
2. Choose "Modify"
3. Check "Add Python to environment variables"
4. Restart Command Prompt

Or manually add `C:\Users\YourName\AppData\Local\Programs\Python\Python312\` to your PATH.

### "node is not recognized"

Node.js isn't installed or not on PATH. Reinstall from https://nodejs.org/ and restart Command Prompt.

### Backend won't start — port 8000 in use

Another process is using port 8000. Find and kill it:
```cmd
netstat -ano | findstr :8000
taskkill /PID <number> /F
```

Or change the port in `backend\run.py` (line 8: `port=8000` → `port=8001`).

### Frontend won't compile — delete node_modules and reinstall

```cmd
cd frontend
rmdir /s /q node_modules
del package-lock.json
npm install
npx next dev -p 3000
```

### Gemini AI hints are not working

Create a `.env` file inside the backend directory using
`backend/.env.example` as a reference.

```env
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.1-flash-lite
```

Ensure the environment variables are loaded into the backend
process before starting the server.

Verify API key availability using PowerShell:

```powershell
if ($env:GEMINI_API_KEY) {
    Write-Output "API key loaded"
}
```

Test Gemini connectivity from the backend directory:

```powershell
python -c "from app.services.ai_hint_service import _call_gemini_chat; print(_call_gemini_chat('Give a short Python coding hint.'))"
```

If the LLM provider is unavailable, the application can use
rule-based fallback hints.

Never commit your actual API key to GitHub.

### SQLite database is locked

Close any other process that might have the database open (another backend instance, a SQLite GUI tool, etc.). If that doesn't work, delete the database file:
```cmd
del backend\cognitive_twin.db
```
The backend will recreate it on next startup (you'll lose all users/sessions).

### Cognitive profile isn't updating

The 8 dimensions only update when a session is **ended**. If you just close the browser tab, the session stays "active." Either:
- Click the **Exit** button in the workspace (proper way)
- Or call the API: `POST http://localhost:8000/api/workspace/sessions/{id}/end`

### CORS errors in the browser console

The backend allows all origins by default (`"*"` in config.py). If you're still seeing CORS errors, make sure the backend is running on port 8000 and the frontend is calling relative paths (not absolute URLs).

### PowerShell execution policy error

If you're using PowerShell and get an execution policy error when running scripts:
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

---

## Project structure

```
cognitive-digital-twin-win/
├── README.md                          # This file
├── ARCHITECTURE.md                   # Detailed architecture document
├── architecture-diagram.png          # Full system architecture diagram
├── dfd-diagram.png                   # Data flow diagram
├── Caddyfile                         # Caddy gateway config (optional)
├── LICENSE                           # MIT
├── .gitignore
│
├── backend/                           # Python FastAPI backend
│   ├── run.py                         # uvicorn entry point (cross-platform)
│   ├── requirements.txt              # 16 Python deps, Windows-tested
│   └── app/
│       ├── main.py, config.py, database.py, seed.py
│       ├── routes/                   (auth, problems, workspace, cognitive, dashboard)
│       ├── services/                 (11 services incl. ai_hint, micro_state, silent_observer)
│       ├── models/                   (6 SQLAlchemy ORM models)
│       ├── schemas/                  (7 Pydantic schemas)
│       ├── ml/                       (strategy_predictor, profile_updater)
│       └── data/problems.json        (8 seeded LeetCode problems)
│
├── frontend/                          # Next.js 16 frontend
│   ├── package.json
│   ├── tsconfig.json
│   ├── next.config.ts
│   ├── tailwind.config.ts
│   ├── postcss.config.mjs
│   ├── components.json
│   ├── eslint.config.mjs
│   └── src/
│       ├── app/                      (layout, page, globals.css)
│       ├── components/
│       │   ├── ui/                   (52 shadcn/ui primitives)
│       │   ├── views/                (auth, dashboard, problem-picker, workspace, cognitive-profile)
│       │   ├── workspace/            (code-editor, intervention-card, twin-hud, 2 hooks)
│       │   └── charts/               (cognitive-radar)
│       └── lib/                      (api.ts, auth.ts, format.ts, utils.ts)
│
├── scripts/
│   ├── start-backend.bat             # Windows batch: start backend
│   ├── start-frontend.bat            # Windows batch: start frontend
│   ├── start-all.bat                 # Windows batch: start both
│   ├── smoke-test.py                 # End-to-end pipeline test
│   ├── test-hints.py                  # Hint generation test
│   └── screenshot-architecture.js     # Playwright script to regenerate diagrams
│
└── docs/
    ├── architecture-diagram.html     # Editable HTML source of the architecture diagram
    └── dfd-diagram.html              # Editable HTML source of the DFD
```

---

## API reference

All endpoints are prefixed with `/api` and require a `Bearer` JWT in the `Authorization` header (except auth endpoints).

### Auth

| Method | Path | Body |
| --- | --- | --- |
| POST | `/api/auth/register` | `{username, email, password, full_name?}` |
| POST | `/api/auth/login` | `{username, password}` |
| GET | `/api/auth/me` | — |

### Problems

| Method | Path | Query |
| --- | --- | --- |
| GET | `/api/problems` | `?difficulty=&category=` |
| GET | `/api/problems/{id}` | — |

### Workspace

| Method | Path | Body |
| --- | --- | --- |
| POST | `/api/workspace/sessions` | `{problem_id}` |
| GET | `/api/workspace/sessions` | — |
| POST | `/api/workspace/sessions/{id}/run-code` | `{code}` |
| POST | `/api/workspace/sessions/{id}/submit` | `{code}` |
| POST | `/api/workspace/sessions/{id}/heartbeat` | `{code, cursor_line, selected_text?}` |
| GET | `/api/workspace/sessions/{id}/observe` | — |
| POST | `/api/workspace/sessions/{id}/signals` | `LiveSignals` |
| POST | `/api/workspace/sessions/{id}/hint` | — |
| POST | `/api/workspace/sessions/{id}/hint/more` | `{level: 2\|3, micro_state?}` |
| POST | `/api/workspace/sessions/{id}/hint/micro-outcome` | `{intervention_id, rating, note?}` |
| POST | `/api/workspace/sessions/{id}/end` | — |

### Cognitive

| Method | Path |
| --- | --- |
| GET | `/api/cognitive/profile` |
| GET | `/api/cognitive/profile/history` |
| GET | `/api/cognitive/profile/learning-style` |
| GET | `/api/cognitive/profile/recommendation` |
| GET | `/api/cognitive/profile/strategy-effectiveness` |

### Dashboard

| Method | Path |
| --- | --- |
| GET | `/api/dashboard/overview` |
| GET | `/api/dashboard/recent-sessions?limit=10` |
| GET | `/api/dashboard/intervention-history?limit=20` |
| GET | `/api/dashboard/performance` |

Interactive API docs at **http://localhost:8000/docs** when the backend is running.

---

## Roadmap

### Done

- ✅ 4-tier architecture (client / gateway / backend / storage)
- ✅ 8 EWMA cognitive dimensions with session-end updates
- ✅ 9 real-time micro-states at 2s cadence
- ✅ 27 derived behavioral features (privacy-first, raw keystrokes stay client-side)
- ✅ Silent observer with 5 stuck signals + 75s cooldown
- ✅ AI hint engine with state-aware + level-aware prompting
- ✅ Progressive disclosure (L1 nudge → L2 step → L3 code pattern)
- ✅ Mid-session feedback loop (Helpful/Not yet influences next hint)
- ✅ TwinHUD (visible inference, click-to-expand)
- ✅ Windows batch scripts + cross-platform Python code
- ✅ 8 seeded LeetCode problems
- ✅ Clean light/professional UI

### Future

- ⏳ Camera layer (MediaPipe Face Mesh, 100% client-side)
- ⏳ Multimodal fusion service (behavioral + affective + cognitive)
- ⏳ ML-based strategy predictor (train on accumulated outcomes)
- ⏳ WebSocket push instead of polling
- ⏳ Multi-language support (currently Python only)

---

## License

MIT — see `LICENSE` file.

---

## Research grounding

This project synthesizes findings from:

- Corbett & Anderson (1994) — Knowledge Tracing
- Brown et al. (2014) — Blackbox project
- Bosch & D'Mello (2017) — Affective experience of novice programmers
- Shrestha et al. (2022) — Pausing While Programming
- Conijn et al. (2019) — Keystroke features + cognitive load
- Bull & Kay (2013) — Open Learner Models
- Sweller (1988, 2024) — Cognitive Load Theory
- Zimmerman (2000, 2002) — Self-Regulated Learning
- Ericsson et al. (1993) — Deliberate practice
- Vygotsky (1978) — Zone of Proximal Development
- Sclater (2016) — Learning analytics code of practice
- Shadman (2025) — Keystroke dynamics as biometric (privacy rule)

See `ARCHITECTURE.md` for the full research synthesis.
