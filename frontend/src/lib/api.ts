/**
 * Typed API client for the Cognitive Digital Twin backend.
 *
 * The backend is a Python FastAPI service running on port 8000.
 *
 * Two deployment modes are supported:
 *
 * 1. **Standalone (default, no Caddy):** The frontend's next.config.ts
 *    rewrites `/api/*` to `http://localhost:8000/api/*`. This client just
 *    uses relative paths and the rewrite handles the proxying.
 *
 * 2. **With Caddy gateway:** If you're running Caddy on port 81 (using the
 *    included Caddyfile), set `USE_CADDY_GATEWAY=true` in the frontend's
 *    .env file. This client will then inject `?XTransformPort=8000` into
 *    every request so Caddy can route it to the backend.
 */

// Set USE_CADDY_GATEWAY=true in .env if you're running through Caddy.
const USE_CADDY = process.env.NEXT_PUBLIC_USE_CADDY_GATEWAY === "true";
const BACKEND_PORT = 8000;

// ---------------------------------------------------------------------------
// Token storage
// ---------------------------------------------------------------------------
const TOKEN_KEY = "cdt_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearStoredToken(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(TOKEN_KEY);
}

// ---------------------------------------------------------------------------
// URL builder
// ---------------------------------------------------------------------------
function apiUrl(path: string): string {
  // In standalone mode (default), next.config.ts rewrites /api/* to the
  // backend on port 8000 automatically — no query param needed.
  // In Caddy mode, inject ?XTransformPort=8000 so Caddy can route.
  if (!USE_CADDY) {
    return path;
  }
  const sep = path.includes("?") ? "&" : "?";
  return `${path}${sep}XTransformPort=${BACKEND_PORT}`;
}

// ---------------------------------------------------------------------------
// Typed error
// ---------------------------------------------------------------------------
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public detail?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

// ---------------------------------------------------------------------------
// Core fetch wrapper
// ---------------------------------------------------------------------------
async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  };

  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetch(apiUrl(path), { ...options, headers });
  } catch (err) {
    throw new ApiError(0, "Network error: cannot reach the backend.", err);
  }

  if (!res.ok) {
    let detail: unknown;
    let message = `Request failed with status ${res.status}`;
    try {
      detail = await res.json();
      if (detail && typeof detail === "object" && "detail" in detail) {
        message = String((detail as Record<string, unknown>).detail);
      }
    } catch {
      /* ignore - keep default message */
    }
    if (res.status === 401) {
      // Token expired or invalid - clear and let the UI redirect to login.
      clearStoredToken();
    }
    throw new ApiError(res.status, message, detail);
  }

  // Some endpoints return 204; safe-guard against empty body.
  if (res.status === 204) return null as T;
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}

// ---------------------------------------------------------------------------
// Type definitions matching the backend Pydantic schemas
// ---------------------------------------------------------------------------
export interface User {
  id: number;
  username: string;
  email: string;
  full_name: string | null;
  created_at: string;
  is_active: boolean;
}

export interface Token {
  access_token: string;
  token_type: string;
}

export interface ProblemBrief {
  id: number;
  title: string;
  difficulty: "easy" | "medium" | "hard";
  category: string;
}

export interface TestCase {
  input: string;
  expected_output: string;
  is_hidden: boolean;
}

export interface ProblemResponse {
  id: number;
  title: string;
  difficulty: "easy" | "medium" | "hard";
  category: string;
  description: string;
  starter_code: string;
  test_cases: TestCase[];
  time_limit: number;
  memory_limit: number;
  created_at: string;
}

export interface SessionResponse {
  id: number;
  user_id: number;
  problem_id: number;
  started_at: string;
  ended_at: string | null;
  status: "active" | "completed" | "abandoned";
  final_submission: string | null;
  passed_all_tests: boolean;
  total_time_seconds: number;
}

export interface SessionBrief {
  id: number;
  problem_id: number;
  problem_title: string;
  status: string;
  started_at: string;
  passed_all_tests: boolean;
}

export interface TestRunResult {
  test_input: string;
  expected: string;
  actual: string;
  passed: boolean;
  error?: string;
}

export interface RunCodeResponse {
  results: TestRunResult[];
  all_passed: boolean;
  compilation_error: string | null;
}

export interface SubmitResponse {
  results: TestRunResult[];
  all_passed: boolean;
  session_status: string;
  total_time_seconds: number;
}

export interface InterventionResponse {
  id: number;
  session_id: number;
  strategy: string;
  confidence: number;
  reason: string;
  content: string;
  created_at: string;
  triggered_by?: "manual" | "silent";
}

export interface ObservationResult {
  is_stuck: boolean;
  signal: string;
  reason: string;
  last_event_age_s: number;
  seconds_since_last_intervention_s: number | null;
  in_cooldown: boolean;
  recent_error_message: string | null;
}

export interface LearningStyleInfo {
  name: "analogy" | "math" | "experiment" | "balanced";
  label: string;
  description: string;
  confidence: number;
  dominant_dimensions: string[];
}

export interface ObserveResponse {
  observation: ObservationResult;
  intervention: InterventionResponse | null;
  current_state:
    | "focused"
    | "struggling"
    | "exploring"
    | "about_to_give_up"
    | "debugging_loop"
    | "rapid_progress"
    | "session_ended"
    | "no_active_session";
  learning_style: LearningStyleInfo | null;
}

export interface CognitiveProfile {
  user_id: number;
  planning_score: number;
  debugging_score: number;
  persistence_score: number;
  exploration_score: number;
  verification_score: number;
  hint_dependency: number;
  strategy_switching: number;
  optimization_awareness: number;
  sessions_completed: number;
  total_hints_requested: number;
  total_problems_attempted: number;
  total_problems_solved: number;
  updated_at: string;
}

export interface DashboardOverview {
  problems_attempted: number;
  problems_solved: number;
  accuracy: number;
  average_time_seconds: number;
  total_hints_requested: number;
  current_streak: number;
}

export interface RecentSession {
  id: number;
  problem_id: number;
  problem_title: string;
  difficulty: string;
  status: string;
  started_at: string | null;
  ended_at: string | null;
  passed_all_tests: boolean;
  total_time_seconds: number;
}

export interface InterventionHistoryItem {
  id: number;
  session_id: number;
  strategy: string;
  confidence: number;
  reason: string;
  content: string;
  created_at: string;
  outcome: {
    reward: number;
    user_solved: boolean;
    evaluated_at: string;
  } | null;
}

export interface PerformancePoint {
  session_id: number;
  problem_title: string;
  difficulty: string;
  solved: boolean;
  status: string;
  time_seconds: number;
  hints_used: number;
  session_number: number;
  cumulative_accuracy: number;
}

export interface MicroStateResult {
  micro_state: {
    state: string;
    confidence: number;
    reason: string;
    dominant_signals: string[];
    suggested_action: "observe" | "nudge" | "hint" | "celebrate" | "none";
    at_zpd_edge: boolean;
    cognitive_load: number;
  };
  state_distribution: Record<string, number>;
  twin_visible: boolean;
  captured_at: string;
}

// ---------------------------------------------------------------------------
// API endpoint wrappers
// ---------------------------------------------------------------------------
export const api = {
  // Auth
  async register(payload: {
    username: string;
    email: string;
    password: string;
    full_name?: string;
  }): Promise<Token> {
    return apiFetch<Token>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async login(payload: {
    username: string;
    password: string;
  }): Promise<Token> {
    return apiFetch<Token>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async getMe(): Promise<User> {
    return apiFetch<User>("/api/auth/me");
  },

  // Problems
  async listProblems(
    filters: { difficulty?: string; category?: string } = {},
  ): Promise<ProblemBrief[]> {
    const params = new URLSearchParams();
    if (filters.difficulty) params.set("difficulty", filters.difficulty);
    if (filters.category) params.set("category", filters.category);
    const qs = params.toString();
    return apiFetch<ProblemBrief[]>(`/api/problems${qs ? `?${qs}` : ""}`);
  },

  async getProblem(id: number): Promise<ProblemResponse> {
    return apiFetch<ProblemResponse>(`/api/problems/${id}`);
  },

  // Sessions
  async startSession(problemId: number): Promise<SessionResponse> {
    return apiFetch<SessionResponse>("/api/workspace/sessions", {
      method: "POST",
      body: JSON.stringify({ problem_id: problemId }),
    });
  },

  async listSessions(): Promise<SessionBrief[]> {
    return apiFetch<SessionBrief[]>("/api/workspace/sessions");
  },

  async getSession(id: number): Promise<SessionResponse> {
    return apiFetch<SessionResponse>(`/api/workspace/sessions/${id}`);
  },

  async endSession(id: number): Promise<SessionResponse> {
    return apiFetch<SessionResponse>(`/api/workspace/sessions/${id}/end`, {
      method: "POST",
    });
  },

  // Code execution
  async runCode(sessionId: number, code: string): Promise<RunCodeResponse> {
    return apiFetch<RunCodeResponse>(
      `/api/workspace/sessions/${sessionId}/run-code`,
      {
        method: "POST",
        body: JSON.stringify({ code }),
      },
    );
  },

  async submitCode(sessionId: number, code: string): Promise<SubmitResponse> {
    return apiFetch<SubmitResponse>(
      `/api/workspace/sessions/${sessionId}/submit`,
      {
        method: "POST",
        body: JSON.stringify({ code }),
      },
    );
  },

  // Silent observer + heartbeats
  async heartbeat(
    sessionId: number,
    payload: { code: string; cursor_line: number; selected_text?: string },
  ): Promise<{ ok: boolean }> {
    return apiFetch<{ ok: boolean }>(
      `/api/workspace/sessions/${sessionId}/heartbeat`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    );
  },

  async observe(sessionId: number): Promise<ObserveResponse> {
    return apiFetch<ObserveResponse>(
      `/api/workspace/sessions/${sessionId}/observe`,
    );
  },

  // Hints (manual)
  async requestHint(sessionId: number): Promise<InterventionResponse> {
    return apiFetch<InterventionResponse>(
      `/api/workspace/sessions/${sessionId}/hint`,
      { method: "POST" },
    );
  },

  async requestDeeperHint(
    sessionId: number,
    level: 2 | 3,
    microState?: string,
  ): Promise<InterventionResponse> {
    return apiFetch<InterventionResponse>(
      `/api/workspace/sessions/${sessionId}/hint/more`,
      {
        method: "POST",
        body: JSON.stringify({ level, micro_state: microState }),
      },
    );
  },

  // Cognitive
  async getCognitiveProfile(): Promise<CognitiveProfile> {
    return apiFetch<CognitiveProfile>("/api/cognitive/profile");
  },

  async getLearningStyle(): Promise<{
    name: string;
    label: string;
    description: string;
    confidence: number;
    dominant_dimensions: string[];
    profile_scores: Record<string, number>;
  }> {
    return apiFetch("/api/cognitive/profile/learning-style");
  },

  async getRecommendation(
    sessionId?: number,
  ): Promise<{
    current_state: string;
    recommended_strategy: string;
    confidence: number;
    reason: string;
    profile_strength: string;
  }> {
    const qs = sessionId ? `?session_id=${sessionId}` : "";
    return apiFetch(`/api/cognitive/profile/recommendation${qs}`);
  },

  async getStrategyEffectiveness(): Promise<
    Record<string, { avg_reward: number; count: number; total_reward: number }>
  > {
    return apiFetch("/api/cognitive/profile/strategy-effectiveness");
  },

  async getProfileHistory(): Promise<
    Array<{ week_label: string; scores: Record<string, number> }>
  > {
    return apiFetch("/api/cognitive/profile/history");
  },

  // Dashboard
  async getDashboardOverview(): Promise<DashboardOverview> {
    return apiFetch<DashboardOverview>("/api/dashboard/overview");
  },

  async getRecentSessions(
    limit = 10,
  ): Promise<RecentSession[]> {
    return apiFetch<RecentSession[]>(
      `/api/dashboard/recent-sessions?limit=${limit}`,
    );
  },

  async getInterventionHistory(
    limit = 20,
  ): Promise<{ interventions: InterventionHistoryItem[] }> {
    return apiFetch(`/api/dashboard/intervention-history?limit=${limit}`);
  },

  async getPerformance(): Promise<{ performance: PerformancePoint[] }> {
    return apiFetch("/api/dashboard/performance");
  },

  // Live signal collection + micro-state detection
  async pushLiveSignals(
    sessionId: number,
    signals: Record<string, unknown>,
  ): Promise<MicroStateResult> {
    return apiFetch<MicroStateResult>(
      `/api/workspace/sessions/${sessionId}/signals`,
      {
        method: "POST",
        body: JSON.stringify(signals),
      },
    );
  },

  async getMicroStateHistory(
    sessionId: number,
  ): Promise<{
    history: Array<{ captured_at: string; state: string }>;
    distribution: Record<string, number>;
  }> {
    return apiFetch(`/api/workspace/sessions/${sessionId}/micro-states`);
  },

  // Micro-outcome: lightweight mid-session hint rating
  async recordHintFeedback(
    sessionId: number,
    interventionId: number,
    rating: "helpful" | "not_yet" | "dismissed",
    note?: string,
  ): Promise<{
    ok: boolean;
    intervention_id: number;
    rating: string;
    strategy: string;
  }> {
    return apiFetch(
      `/api/workspace/sessions/${sessionId}/hint/micro-outcome`,
      {
        method: "POST",
        body: JSON.stringify({
          intervention_id: interventionId,
          rating,
          note,
        }),
      },
    );
  },
};
