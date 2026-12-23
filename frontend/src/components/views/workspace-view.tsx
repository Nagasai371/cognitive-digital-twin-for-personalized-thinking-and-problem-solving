"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, type ProblemResponse, type RunCodeResponse, type SessionResponse, type SubmitResponse, type InterventionResponse, type LearningStyleInfo, type MicroStateResult } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ArrowLeft, Play, Send, Loader2, CheckCircle2, XCircle, AlertCircle, Sparkles, Brain, Eye, Lightbulb, Activity } from "lucide-react";
import { CodeEditor } from "@/components/workspace/code-editor";
import { InterventionCard } from "@/components/workspace/intervention-card";
import { useSilentObserver } from "@/components/workspace/use-silent-observer";
import { useSignalCollector } from "@/components/workspace/use-signal-collector";
import { TwinHUD } from "@/components/workspace/twin-hud";
import { difficultyColor } from "@/lib/format";

interface Props {
  problemId: number;
  onExit: () => void;
}

const STATE_LABELS: Record<string, { label: string; color: string }> = {
  focused: { label: "Focused", color: "oklch(0.65 0.14 150)" },
  struggling: { label: "Struggling", color: "oklch(0.75 0.13 75)" },
  exploring: { label: "Exploring", color: "oklch(0.55 0.16 290)" },
  about_to_give_up: { label: "About to give up", color: "oklch(0.62 0.18 25)" },
  debugging_loop: { label: "Debugging loop", color: "oklch(0.62 0.18 25)" },
  rapid_progress: { label: "Rapid progress", color: "oklch(0.65 0.14 150)" },
};

export function WorkspaceView({ problemId, onExit }: Props) {
  const [problem, setProblem] = useState<ProblemResponse | null>(null);
  const [session, setSession] = useState<SessionResponse | null>(null);
  const [code, setCode] = useState<string>("");
  const [cursorLine, setCursorLine] = useState(1);
  const [selectedText, setSelectedText] = useState<string>("");
  const [running, setRunning] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [runResult, setRunResult] = useState<RunCodeResponse | null>(null);
  const [submitResult, setSubmitResult] = useState<SubmitResponse | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [interventions, setInterventions] = useState<InterventionResponse[]>([]);
  const [learningStyle, setLearningStyle] = useState<LearningStyleInfo | null>(null);
  const [observerState, setObserverState] = useState<string>("focused");
  const [sessionEnded, setSessionEnded] = useState(false);
  const [microState, setMicroState] = useState<MicroStateResult | null>(null);

  const codeRef = useRef<string>("");
  useEffect(() => {
    codeRef.current = code;
  }, [code]);

  // Real-time signal collector (the "watching each movement" layer).
  // Pushes derived features every 2s; raw keystrokes stay client-side.
  const sessionId = session?.id ?? null;
  const { recordKeydown, recordCursor, recordSelection, recordRun, recordEdit, recordPaste } = useSignalCollector({
    sessionId,
    getCode: () => codeRef.current,
    onMicroState: setMicroState,
  });

  // Push the latest code/cursor to a global event so the silent observer hook
  // can pick it up without re-mounting on every keystroke.
  useEffect(() => {
    const event = new CustomEvent("cdt:code-update", {
      detail: { code, cursorLine, selectedText },
    });
    window.dispatchEvent(event);
  }, [code, cursorLine, selectedText]);

  // Push selection-only updates separately so the silent observer can see
  // what the user is highlighting even when they're not typing.
  useEffect(() => {
    const event = new CustomEvent("cdt:selection-update", {
      detail: { selectedText },
    });
    window.dispatchEvent(event);
  }, [selectedText]);

  // Load the problem + start a session.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setLoadError(null);
      try {
        const [p, s] = await Promise.all([
          api.getProblem(problemId),
          api.startSession(problemId),
        ]);
        if (cancelled) return;
        setProblem(p);
        setSession(s);
        setCode(p.starter_code);
        // Pull the learning style in parallel so the UI can show it.
        api
          .getLearningStyle()
          .then((res) => {
            if (cancelled) return;
            setLearningStyle(res as unknown as LearningStyleInfo);
          })
          .catch(() => {
            /* non-fatal */
          });
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Failed to load problem.";
        if (!cancelled) setLoadError(msg);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [problemId]);

  const handleNewSilentIntervention = useCallback((inv: InterventionResponse) => {
    setInterventions((prev) => {
      // Avoid duplicates by id.
      if (prev.some((i) => i.id === inv.id)) return prev;
      // Cap at 3 cards on screen at once.
      return [...prev, inv].slice(-3);
    });
  }, []);

  const { latestObservation, isPolling, dismiss, dismissedIds } = useSilentObserver({
    sessionId,
    onSilentIntervention: handleNewSilentIntervention,
  });

  // Track the latest observer state for the indicator.
  useEffect(() => {
    if (latestObservation?.current_state) {
      setObserverState(latestObservation.current_state);
    }
  }, [latestObservation]);

  const handleRun = async () => {
    if (!session) return;
    setRunning(true);
    setRunResult(null);
    try {
      const res = await api.runCode(session.id, code);
      setRunResult(res);
      // Feed the signal collector so the micro-state detector knows a Run
      // happened + whether it passed. This drives stuck-loop detection.
      const passed = res.all_passed;
      const errorMsg = res.compilation_error
        ?? (res.results.find((r) => !r.passed)?.error ?? undefined);
      recordRun(passed, errorMsg ?? undefined);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Run failed.";
      setRunResult({
        results: [],
        all_passed: false,
        compilation_error: msg,
      });
      recordRun(false, msg);
    } finally {
      setRunning(false);
    }
  };

  const handleSubmit = async () => {
    if (!session) return;
    setSubmitting(true);
    setSubmitResult(null);
    try {
      const res = await api.submitCode(session.id, code);
      setSubmitResult(res);
      // Signal collector: submit counts as a run + a success if all passed.
      recordRun(res.all_passed, res.all_passed ? undefined : "Some tests failed.");
      if (res.session_status === "completed") {
        setSessionEnded(true);
        setSession((prev) =>
          prev ? { ...prev, status: "completed", ended_at: new Date().toISOString(), passed_all_tests: true } : prev,
        );
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Submission failed.";
      setSubmitResult({
        results: [],
        all_passed: false,
        session_status: "active",
        total_time_seconds: 0,
        compilation_error: msg,
      } as SubmitResponse);
      recordRun(false, msg);
    } finally {
      setSubmitting(false);
    }
  };

  const handleHintFeedback = async (interventionId: number, rating: "helpful" | "not_yet" | "dismissed") => {
    if (!session) return;
    try {
      await api.recordHintFeedback(session.id, interventionId, rating);
    } catch (err) {
      console.error("Failed to record hint feedback:", err);
    }
  };

  const handleManualHint = async () => {
    if (!session) return;
    try {
      const inv = await api.requestHint(session.id);
      handleNewSilentIntervention(inv);
    } catch (err) {
      console.error("Hint request failed:", err);
    }
  };

  const handleEndSession = async () => {
    if (!session) return;
    try {
      await api.endSession(session.id);
      setSessionEnded(true);
    } catch (err) {
      console.error("End session failed:", err);
    }
    onExit();
  };

  if (loading) {
    return (
      <div className="p-6 space-y-4 max-w-7xl mx-auto">
        <Skeleton className="h-9 w-48" />
        <div className="grid lg:grid-cols-5 gap-6">
          <Skeleton className="h-96 lg:col-span-3" />
          <Skeleton className="h-96 lg:col-span-2" />
        </div>
      </div>
    );
  }

  if (loadError || !problem || !session) {
    return (
      <div className="p-6 max-w-7xl mx-auto">
        <Button variant="ghost" size="sm" onClick={onExit} className="mb-4">
          <ArrowLeft className="w-4 h-4 mr-1.5" />
          Back
        </Button>
        <Card>
          <CardContent className="py-12 text-center text-muted-foreground">
            {loadError || "Unable to load problem."}
          </CardContent>
        </Card>
      </div>
    );
  }

  const visibleTests = problem.test_cases.filter((t) => !t.is_hidden);
  const hiddenCount = problem.test_cases.length - visibleTests.length;
  const stateInfo = STATE_LABELS[observerState] ?? STATE_LABELS.focused;

  return (
    <div className="min-h-screen flex flex-col">
      {/* Top bar */}
      <div className="border-b border-border/60 bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80 sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-6 py-3 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <Button variant="ghost" size="sm" onClick={handleEndSession} className="shrink-0">
              <ArrowLeft className="w-4 h-4 mr-1.5" />
              Exit
            </Button>
            <div className="hidden sm:flex items-center gap-2 min-w-0">
              <span className="font-semibold text-sm truncate">{problem.title}</span>
              <Badge
                variant="outline"
                className={`text-xs capitalize shrink-0 ${difficultyColor(problem.difficulty)}`}
              >
                {problem.difficulty}
              </Badge>
              <Badge variant="outline" className="text-xs shrink-0">
                {problem.category}
              </Badge>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {/* Twin HUD - the live "twin is watching" indicator */}
            <TwinHUD microState={microState} />
            {/* Legacy observer state - keep as a tiny fallback badge */}
            <div className="hidden lg:flex items-center gap-1.5 text-xs text-muted-foreground/70 px-2 py-1 rounded-md">
              <span
                className="inline-block w-1 h-1 rounded-full"
                style={{ background: stateInfo.color }}
              />
              <span className="text-[10px] uppercase tracking-wide">session</span>
            </div>
            {learningStyle && (
              <Badge variant="secondary" className="text-xs hidden md:inline-flex">
                <Brain className="w-3 h-3 mr-1" />
                {learningStyle.label}
              </Badge>
            )}
            <Button
              size="sm"
              variant="outline"
              onClick={handleManualHint}
              disabled={sessionEnded}
              title="Force a hint now (the silent observer is also running)"
            >
              <Lightbulb className="w-3.5 h-3.5 mr-1.5" />
              Hint
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={handleRun}
              disabled={running || sessionEnded}
            >
              {running ? (
                <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" />
              ) : (
                <Play className="w-3.5 h-3.5 mr-1.5" />
              )}
              Run
            </Button>
            <Button size="sm" onClick={handleSubmit} disabled={submitting || sessionEnded}>
              {submitting ? (
                <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" />
              ) : (
                <Send className="w-3.5 h-3.5 mr-1.5" />
              )}
              Submit
            </Button>
          </div>
        </div>
      </div>

      {/* Main workspace */}
      <div className="flex-1 grid lg:grid-cols-5 gap-0">
        {/* Left: problem description */}
        <div className="lg:col-span-2 border-r border-border/60 overflow-y-auto">
          <div className="p-6 space-y-4">
            <div>
              <div className="flex items-center gap-2 mb-2">
                <h2 className="text-xl font-semibold tracking-tight">{problem.title}</h2>
              </div>
              <div className="flex flex-wrap gap-1.5 mb-4">
                <Badge variant="outline" className={`text-xs capitalize ${difficultyColor(problem.difficulty)}`}>
                  {problem.difficulty}
                </Badge>
                <Badge variant="outline" className="text-xs">
                  {problem.category}
                </Badge>
              </div>
              <div className="text-sm leading-relaxed text-foreground/90 whitespace-pre-wrap">
                {problem.description}
              </div>
            </div>

            <div>
              <div className="text-xs text-muted-foreground uppercase tracking-wide mb-2">
                Visible test cases
              </div>
              <div className="space-y-2">
                {visibleTests.map((tc, i) => (
                  <div key={i} className="text-xs font-mono bg-muted/40 border border-border/60 rounded-md p-3">
                    <div className="text-muted-foreground mb-1">Input</div>
                    <div className="whitespace-pre-wrap break-all">{tc.input}</div>
                    <div className="text-muted-foreground mt-2 mb-1">Expected</div>
                    <div className="whitespace-pre-wrap break-all">{tc.expected_output}</div>
                  </div>
                ))}
                {hiddenCount > 0 && (
                  <div className="text-xs text-muted-foreground bg-muted/30 border border-dashed border-border/60 rounded-md p-3">
                    + {hiddenCount} hidden test case{hiddenCount === 1 ? "" : "s"} (used for final evaluation)
                  </div>
                )}
              </div>
            </div>

            {/* Learning style reminder */}
            {learningStyle && (
              <div className="bg-primary/5 border border-primary/20 rounded-lg p-4 space-y-2">
                <div className="flex items-center gap-2 text-xs font-medium text-primary">
                  <Brain className="w-3.5 h-3.5" />
                  Tuned for your learning style
                </div>
                <div className="text-xs text-muted-foreground leading-relaxed">
                  {learningStyle.description}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right: code editor + results */}
        <div className="lg:col-span-3 flex flex-col min-h-0">
          <Tabs defaultValue="code" className="flex-1 flex flex-col min-h-0">
            <div className="border-b border-border/60 px-6 pt-3 flex items-center justify-between">
              <TabsList className="bg-transparent p-0 h-auto">
                <TabsTrigger value="code" className="rounded-b-none">Code</TabsTrigger>
                <TabsTrigger value="results" className="rounded-b-none">
                  Results
                  {runResult && (
                    <span className="ml-1.5 inline-flex w-1.5 h-1.5 rounded-full bg-primary" />
                  )}
                </TabsTrigger>
              </TabsList>
              <div className="text-xs text-muted-foreground">
                {code.split("\n").length} lines · {code.length} chars
              </div>
            </div>
            <TabsContent value="code" className="flex-1 m-0 p-0 mt-0 min-h-0">
              <div className="p-4 h-full">
                <CodeEditor
                  value={code}
                  onChange={setCode}
                  onCursorLineChange={setCursorLine}
                  onKeyDown={recordKeydown}
                  onCursorMove={recordCursor}
                  onSelect={recordSelection}
                  onSelectText={setSelectedText}
                  onPaste={recordPaste}
                  onEdit={recordEdit}
                  minHeight={500}
                />
              </div>
            </TabsContent>
            <TabsContent value="results" className="flex-1 m-0 p-0 mt-0 min-h-0 overflow-y-auto">
              <div className="p-6 space-y-3">
                {!runResult && !submitResult && (
                  <Card>
                    <CardContent className="py-12 text-center text-muted-foreground">
                      <Play className="w-8 h-8 mx-auto mb-3 opacity-50" />
                      <div className="text-sm">Press Run to test your code against the visible test cases.</div>
                    </CardContent>
                  </Card>
                )}
                {runResult?.compilation_error && (
                  <Card className="border-destructive/30 bg-destructive/5">
                    <CardContent className="p-4 text-sm">
                      <div className="flex items-start gap-2 text-destructive">
                        <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
                        <div className="min-w-0">
                          <div className="font-medium mb-1">Execution error</div>
                          <pre className="whitespace-pre-wrap break-all text-xs font-mono">{runResult.compilation_error}</pre>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                )}
                {runResult && !runResult.compilation_error && (
                  <RunResultList title="Run results" result={runResult} />
                )}
                {submitResult && (
                  <RunResultList
                    title="Submit results"
                    result={{
                      results: submitResult.results,
                      all_passed: submitResult.all_passed,
                      compilation_error: null,
                    }}
                    isSubmit
                    sessionStatus={submitResult.session_status}
                  />
                )}
              </div>
            </TabsContent>
          </Tabs>
        </div>
      </div>

      {/* Floating silent intervention stack */}
      {interventions.length > 0 && (
        <div className="fixed bottom-6 right-6 z-50 flex flex-col gap-3 items-end max-w-[calc(100vw-3rem)]">
          {interventions
            .filter((inv) => !dismissedIds.has(inv.id))
            .map((inv) => (
              <InterventionCard
                key={inv.id}
                intervention={inv}
                sessionId={session?.id ?? null}
                onDismiss={() => {
                  dismiss(inv.id);
                  handleHintFeedback(inv.id, "dismissed");
                }}
                onMarkHelpful={() => {
                  handleHintFeedback(inv.id, "helpful");
                }}
                onMarkNotHelpful={() => {
                  handleHintFeedback(inv.id, "not_yet");
                }}
              />
            ))}
        </div>
      )}

      {/* Session-ended banner */}
      {sessionEnded && (
        <div className="fixed bottom-6 left-1/2 -translate-x-1/2 z-50">
          <Card className="border-success/30 bg-success/5 shadow-lg">
            <CardContent className="p-4 flex items-center gap-3">
              <CheckCircle2 className="w-5 h-5 text-success" />
              <div className="text-sm">
                <div className="font-medium">Session complete</div>
                <div className="text-xs text-muted-foreground">Your cognitive profile has been updated.</div>
              </div>
              <Button size="sm" variant="outline" className="ml-4" onClick={onExit}>
                Back to dashboard
              </Button>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}

function RunResultList({
  title,
  result,
  isSubmit,
  sessionStatus,
}: {
  title: string;
  result: { results: Array<{ test_input: string; expected: string; actual: string; passed: boolean; error?: string }>; all_passed: boolean; compilation_error: string | null };
  isSubmit?: boolean;
  sessionStatus?: string;
}) {
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm flex items-center gap-2">
          {result.all_passed ? (
            <CheckCircle2 className="w-4 h-4 text-success" />
          ) : (
            <XCircle className="w-4 h-4 text-destructive" />
          )}
          {title}
          <Badge variant="outline" className="ml-1 text-xs">
            {result.results.filter((r) => r.passed).length} / {result.results.length} passed
          </Badge>
          {isSubmit && sessionStatus === "completed" && (
            <Badge variant="outline" className="text-xs text-success border-success/30 bg-success/5">
              All tests passed
            </Badge>
          )}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {result.results.map((r, i) => (
          <div
            key={i}
            className={`flex items-start gap-2 p-2.5 rounded-md border text-xs ${
              r.passed
                ? "border-success/20 bg-success/5"
                : "border-destructive/20 bg-destructive/5"
            }`}
          >
            {r.passed ? (
              <CheckCircle2 className="w-3.5 h-3.5 text-success mt-0.5 shrink-0" />
            ) : (
              <XCircle className="w-3.5 h-3.5 text-destructive mt-0.5 shrink-0" />
            )}
            <div className="min-w-0 flex-1">
              <div className="font-mono break-all">
                <span className="text-muted-foreground">in:</span> {r.test_input}
              </div>
              <div className="font-mono break-all mt-0.5">
                <span className="text-muted-foreground">exp:</span> {r.expected}
              </div>
              <div className="font-mono break-all mt-0.5">
                <span className="text-muted-foreground">got:</span>{" "}
                <span className={r.passed ? "text-success" : "text-destructive"}>{r.actual}</span>
              </div>
              {r.error && (
                <div className="font-mono break-all mt-1 text-destructive/80 whitespace-pre-wrap">
                  {r.error}
                </div>
              )}
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
