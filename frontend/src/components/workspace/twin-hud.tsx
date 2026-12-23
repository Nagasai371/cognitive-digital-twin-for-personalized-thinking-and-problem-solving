"use client";

import { useEffect, useRef, useState } from "react";
import { Brain, Eye, Activity, Zap, AlertCircle, CheckCircle2, Lightbulb, Pause } from "lucide-react";
import type { MicroStateResult } from "@/lib/api";
import { cn } from "@/lib/utils";

interface Props {
  microState: MicroStateResult | null;
  className?: string;
}

const STATE_META: Record<string, {
  label: string;
  icon: React.ReactNode;
  color: string;
  bg: string;
  description: string;
}> = {
  typing: {
    label: "Typing",
    icon: <Zap className="w-3 h-3" />,
    color: "oklch(0.55 0.11 178)",
    bg: "oklch(0.55 0.11 178 / 0.08)",
    description: "Fluent execution of a plan",
  },
  thinking: {
    label: "Thinking",
    icon: <Brain className="w-3 h-3" />,
    color: "oklch(0.55 0.16 290)",
    bg: "oklch(0.55 0.16 290 / 0.08)",
    description: "Productive pause before next move",
  },
  hesitating: {
    label: "Hesitating",
    icon: <Pause className="w-3 h-3" />,
    color: "oklch(0.75 0.13 75)",
    bg: "oklch(0.75 0.13 75 / 0.1)",
    description: "Confidence wavering mid-edit",
  },
  exploring: {
    label: "Exploring",
    icon: <Activity className="w-3 h-3" />,
    color: "oklch(0.55 0.16 290)",
    bg: "oklch(0.55 0.16 290 / 0.08)",
    description: "Trying multiple approaches",
  },
  debugging: {
    label: "Debugging",
    icon: <AlertCircle className="w-3 h-3" />,
    color: "oklch(0.62 0.18 25)",
    bg: "oklch(0.62 0.18 25 / 0.08)",
    description: "Active verification loop",
  },
  rapid_progress: {
    label: "In flow",
    icon: <CheckCircle2 className="w-3 h-3" />,
    color: "oklch(0.65 0.14 150)",
    bg: "oklch(0.65 0.14 150 / 0.08)",
    description: "High-velocity progress",
  },
  stuck: {
    label: "Stuck",
    icon: <AlertCircle className="w-3 h-3" />,
    color: "oklch(0.62 0.18 25)",
    bg: "oklch(0.62 0.18 25 / 0.12)",
    description: "Detecting a stall - help on the way",
  },
  reflecting: {
    label: "Reflecting",
    icon: <Brain className="w-3 h-3" />,
    color: "oklch(0.65 0.14 150)",
    bg: "oklch(0.65 0.14 150 / 0.08)",
    description: "Post-success metacognition",
  },
  idle: {
    label: "Idle",
    icon: <Pause className="w-3 h-3" />,
    color: "oklch(0.70 0.008 240)",
    bg: "oklch(0.70 0.008 240 / 0.08)",
    description: "No recent activity",
  },
  active: {
    label: "Active",
    icon: <Activity className="w-3 h-3" />,
    color: "oklch(0.55 0.11 178)",
    bg: "oklch(0.55 0.11 178 / 0.06)",
    description: "Working, no clear pattern yet",
  },
  session_ended: {
    label: "Session ended",
    icon: <CheckCircle2 className="w-3 h-3" />,
    color: "oklch(0.70 0.008 240)",
    bg: "transparent",
    description: "This session has ended",
  },
};

export function TwinHUD({ microState, className }: Props) {
  const [expanded, setExpanded] = useState(false);
  const [pulseKey, setPulseKey] = useState(0);

  // Pulse the indicator briefly when the state changes, so the user
  // can feel the system "noticing" the change in real time.
  // Use a ref to track the previous state and defer the setState to a
  // microtask so we don't trigger cascading renders inside the effect body.
  const currentState = microState?.micro_state.state ?? "idle";
  const prevStRef = useRef<string>(currentState);
  useEffect(() => {
    if (prevStRef.current !== currentState) {
      prevStRef.current = currentState;
      Promise.resolve().then(() => setPulseKey((k) => k + 1));
    }
  }, [currentState]);

  const meta = STATE_META[currentState] ?? STATE_META.active;
  const confidence = microState?.micro_state.confidence ?? 0;
  const load = microState?.micro_state.cognitive_load ?? 0;
  const zpd = microState?.micro_state.at_zpd_edge ?? false;
  const dist = microState?.state_distribution ?? {};

  return (
    <div
      className={cn(
        "relative inline-flex items-center gap-2 px-2.5 py-1.5 rounded-md text-xs transition-all duration-300 cursor-pointer",
        "border border-border/60 hover:border-border",
        className,
      )}
      style={{ background: meta.bg, color: meta.color }}
      onClick={() => setExpanded((e) => !e)}
      role="button"
      aria-label={`Twin sees: ${meta.label}`}
      title={meta.description}
    >
      {/* Live "watching" dot - this is the ambient trust signal */}
      <span className="relative inline-flex">
        <span
          key={pulseKey}
          className="inline-block w-1.5 h-1.5 rounded-full animate-soft-pulse"
          style={{ background: meta.color }}
        />
        <span
          className="absolute inset-0 rounded-full opacity-50 animate-soft-pulse"
          style={{ background: meta.color, animationDelay: "0.5s" }}
        />
      </span>
      <span className="font-medium">{meta.label}</span>
      {zpd && (
        <span
          className="text-[10px] uppercase tracking-wide opacity-80 hidden sm:inline"
          title="At the edge of your independent capability - the twin is watching closely"
        >
          · ZPD edge
        </span>
      )}
      {expanded && microState && (
        <div
          className="absolute top-full right-0 mt-2 z-30 w-72 rounded-lg border border-border bg-card shadow-lg p-3 text-foreground"
          onClick={(e) => e.stopPropagation()}
        >
          {/* Header */}
          <div className="flex items-center justify-between gap-2 mb-2 pb-2 border-b border-border/60">
            <div className="flex items-center gap-2 text-xs font-medium">
              <Eye className="w-3.5 h-3.5 text-primary" />
              What the twin sees
            </div>
            <span className="text-[10px] text-muted-foreground">
              {Math.round(confidence * 100)}% confidence
            </span>
          </div>

          {/* Current state explanation */}
          <div className="space-y-2 mb-3">
            <div className="text-xs">
              <span className="font-medium" style={{ color: meta.color }}>
                {meta.label}.
              </span>{" "}
              <span className="text-muted-foreground">{meta.description}.</span>
            </div>
            {microState.micro_state.reason && (
              <p className="text-[11px] text-muted-foreground italic leading-relaxed">
                "{microState.micro_state.reason}"
              </p>
            )}
          </div>

          {/* Cognitive load meter */}
          <div className="mb-3">
            <div className="flex items-center justify-between text-[10px] text-muted-foreground mb-1">
              <span>Cognitive load</span>
              <span>{Math.round(load * 100)}%</span>
            </div>
            <div className="h-1.5 bg-muted rounded-full overflow-hidden">
              <div
                className="h-full rounded-full transition-all duration-500"
                style={{
                  width: `${load * 100}%`,
                  background:
                    load > 0.6
                      ? "oklch(0.62 0.18 25)"
                      : load > 0.3
                        ? "oklch(0.75 0.13 75)"
                        : "oklch(0.65 0.14 150)",
                }}
              />
            </div>
          </div>

          {/* State distribution over the session */}
          {Object.keys(dist).length > 0 && (
            <div className="mb-2">
              <div className="text-[10px] text-muted-foreground mb-1.5">
                Session state mix
              </div>
              <div className="flex h-2 rounded-full overflow-hidden bg-muted">
                {Object.entries(dist).map(([state, pct]) => {
                  const m = STATE_META[state] ?? STATE_META.active;
                  return (
                    <div
                      key={state}
                      title={`${m.label}: ${Math.round(pct * 100)}%`}
                      style={{ width: `${pct * 100}%`, background: m.color }}
                      className="h-full"
                    />
                  );
                })}
              </div>
            </div>
          )}

          {/* Suggested action */}
          {microState.micro_state.suggested_action &&
            microState.micro_state.suggested_action !== "none" &&
            microState.micro_state.suggested_action !== "observe" && (
              <div className="text-[11px] text-primary flex items-center gap-1.5 pt-1 border-t border-border/60">
                <Lightbulb className="w-3 h-3" />
                <span>
                  {microState.micro_state.suggested_action === "hint" &&
                    "Hint may help here"}
                  {microState.micro_state.suggested_action === "celebrate" &&
                    "Going well - keep going"}
                  {microState.micro_state.suggested_action === "nudge" &&
                    "Light nudge available"}
                </span>
              </div>
            )}

          {/* Privacy reassurance */}
          <div className="text-[10px] text-muted-foreground/70 pt-2 mt-2 border-t border-border/40">
            Only derived signals (typing rate, deletions, pauses) are sent to the twin — never raw keystrokes.
          </div>
        </div>
      )}
    </div>
  );
}
