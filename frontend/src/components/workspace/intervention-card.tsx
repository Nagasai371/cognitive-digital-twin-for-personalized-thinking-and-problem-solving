"use client";

import { useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Sparkles, X, Brain, Lightbulb, HelpCircle, ListChecks, Bug, BookOpen, CheckCircle2, ChevronRight, Loader2 } from "lucide-react";
import { api, type InterventionResponse } from "@/lib/api";

interface Props {
  intervention: InterventionResponse;
  sessionId: number | null;
  onDismiss: () => void;
  onMarkHelpful?: () => void;
  onMarkNotHelpful?: () => void;
}

const STRATEGY_META: Record<
  string,
  { label: string; icon: React.ReactNode; accent: string; tagline: string }
> = {
  DIRECT_HINT: {
    label: "Quick nudge",
    icon: <Lightbulb className="w-4 h-4" />,
    accent: "oklch(0.55 0.11 178)",
    tagline: "Here's a small pointer.",
  },
  CONCEPTUAL_HINT: {
    label: "Reframe",
    icon: <Brain className="w-4 h-4" />,
    accent: "oklch(0.55 0.16 290)",
    tagline: "Look at it this way.",
  },
  QUESTION_BASED_GUIDANCE: {
    label: "Question for you",
    icon: <HelpCircle className="w-4 h-4" />,
    accent: "oklch(0.65 0.14 150)",
    tagline: "Think about this.",
  },
  STEP_BY_STEP_GUIDANCE: {
    label: "Step by step",
    icon: <ListChecks className="w-4 h-4" />,
    accent: "oklch(0.75 0.13 75)",
    tagline: "One step at a time.",
  },
  DEBUGGING_GUIDANCE: {
    label: "Debug spot",
    icon: <Bug className="w-4 h-4" />,
    accent: "oklch(0.62 0.18 25)",
    tagline: "Look right here.",
  },
  EXAMPLE_BASED_GUIDANCE: {
    label: "Similar problem",
    icon: <BookOpen className="w-4 h-4" />,
    accent: "oklch(0.55 0.11 178)",
    tagline: "Like this one.",
  },
  NO_INTERVENTION: {
    label: "All good",
    icon: <CheckCircle2 className="w-4 h-4" />,
    accent: "oklch(0.65 0.14 150)",
    tagline: "You're doing well — staying quiet.",
  },
};

// Parse the reason field to extract level + triggered_by + micro_state markers.
function parseReason(reason: string): {
  triggeredBy: "silent" | "manual";
  level: number;
  microState: string;
  cleanReason: string;
} {
  const match = reason.match(
    /^\[(ai|template)\|(silent|manual)\|L(\d)\|([^\]]+)\]\s*(.*)$/,
  );
  if (match) {
    return {
      triggeredBy: match[2] as "silent" | "manual",
      level: parseInt(match[3], 10),
      microState: match[4],
      cleanReason: match[5],
    };
  }
  // Backward-compat: older format [ai|silent] reason
  const oldMatch = reason.match(/^\[(ai|template)\|(silent|manual)\]\s*(.*)$/);
  if (oldMatch) {
    return {
      triggeredBy: oldMatch[2] as "silent" | "manual",
      level: 1,
      microState: "stuck",
      cleanReason: oldMatch[3],
    };
  }
  return {
    triggeredBy: "manual",
    level: 1,
    microState: "stuck",
    cleanReason: reason,
  };
}

export function InterventionCard({
  intervention,
  sessionId,
  onDismiss,
  onMarkHelpful,
  onMarkNotHelpful,
}: Props) {
  const [exiting, setExiting] = useState(false);
  const [currentLevel, setCurrentLevel] = useState(1);
  const [currentContent, setCurrentContent] = useState(intervention.content);
  const [loading, setLoading] = useState<number | null>(null);

  const parsed = parseReason(intervention.reason);
  const meta = STRATEGY_META[intervention.strategy] ?? STRATEGY_META.CONCEPTUAL_HINT;
  const confidence = Math.round((intervention.confidence ?? 0) * 100);

  const handleDismiss = useCallback(() => {
    setExiting(true);
    setTimeout(onDismiss, 250);
  }, [onDismiss]);

  useEffect(() => {
    setCurrentLevel(parsed.level);
    setCurrentContent(intervention.content);
  }, [intervention.id, parsed.level, intervention.content]);

  useEffect(() => {
    const timer = setTimeout(() => handleDismiss(), 45_000);
    return () => clearTimeout(timer);
  }, [handleDismiss]);

  const handleDeeperHint = async (level: 2 | 3) => {
    if (!sessionId) return;
    setLoading(level);
    try {
      const deeper = await api.requestDeeperHint(sessionId, level, parsed.microState);
      setCurrentContent(deeper.content);
      setCurrentLevel(level);
    } catch (err) {
      console.error("Failed to get deeper hint:", err);
    } finally {
      setLoading(null);
    }
  };

  return (
    <div
      className={`pointer-events-auto ${
        exiting ? "animate-hint-exit" : "animate-hint-slide-in"
      }`}
    >
      <Card
        className={`w-[340px] max-w-[calc(100vw-2rem)] border-border/60 shadow-lg overflow-hidden`}
        style={{ borderColor: `oklch(from ${meta.accent} l c h / 0.25)` }}
      >
        {/* Top stripe - thin, colored by strategy */}
        <div className="h-0.5" style={{ background: meta.accent }} />

        <div className="p-4 space-y-3">
          {/* Header - compact */}
          <div className="flex items-start gap-2.5">
            <div
              className="w-7 h-7 shrink-0 rounded-md flex items-center justify-center text-white"
              style={{ background: meta.accent }}
            >
              {meta.icon}
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-1.5">
                <span className="font-medium text-sm">{meta.label}</span>
                {parsed.triggeredBy === "silent" && (
                  <span className="text-[9px] uppercase tracking-wide text-muted-foreground bg-muted px-1 py-0.5 rounded">
                    Silent
                  </span>
                )}
                {currentLevel > 1 && (
                  <span className="text-[9px] uppercase tracking-wide text-primary bg-primary/10 px-1 py-0.5 rounded">
                    L{currentLevel}
                  </span>
                )}
              </div>
              <div className="text-[11px] text-muted-foreground">{meta.tagline}</div>
            </div>
            <button
              onClick={handleDismiss}
              className="text-muted-foreground hover:text-foreground transition-colors p-0.5 -mr-0.5 -mt-0.5"
              aria-label="Dismiss"
            >
              <X className="w-3 h-3" />
            </button>
          </div>

          {/* The hint itself — single sentence by default, code block for L3 */}
          {currentContent ? (
            currentLevel >= 3 && currentContent.includes("\n") ? (
              <pre className="text-xs leading-relaxed text-foreground bg-muted/40 rounded-md p-2.5 overflow-x-auto font-mono whitespace-pre-wrap break-words">
                {currentContent}
              </pre>
            ) : (
              <p className="text-sm leading-relaxed text-foreground">
                {currentContent}
              </p>
            )
          ) : (
            <p className="text-sm text-muted-foreground italic">
              {parsed.microState === "thinking" && "You're thinking — I'll wait."}
              {parsed.microState === "typing" && "You're in flow — keep going."}
              {parsed.microState === "rapid_progress" && "Going great — staying quiet."}
            </p>
          )}

          {/* Progressive disclosure buttons — only show on level 1 */}
          {currentLevel === 1 && sessionId && intervention.strategy !== "NO_INTERVENTION" && (
            <div className="flex flex-wrap gap-1.5 pt-1">
              <Button
                size="sm"
                variant="ghost"
                className="h-7 text-xs px-2.5 text-primary hover:text-primary"
                onClick={() => handleDeeperHint(2)}
                disabled={loading !== null}
              >
                {loading === 2 ? (
                  <Loader2 className="w-3 h-3 mr-1 animate-spin" />
                ) : (
                  <ChevronRight className="w-3 h-3 mr-1" />
                )}
                Tell me more
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="h-7 text-xs px-2.5 text-muted-foreground"
                onClick={() => handleDeeperHint(3)}
                disabled={loading !== null}
              >
                {loading === 3 ? (
                  <Loader2 className="w-3 h-3 mr-1 animate-spin" />
                ) : (
                  <ListChecks className="w-3 h-3 mr-1" />
                )}
                Show me a step
              </Button>
            </div>
          )}

          {/* Bottom action row */}
          <div className="flex items-center justify-between pt-1 border-t border-border/40">
            <details className="text-[10px] text-muted-foreground">
              <summary className="cursor-pointer hover:text-foreground transition-colors select-none">
                why?
              </summary>
              <p className="mt-1 leading-relaxed">{parsed.cleanReason}</p>
              <p className="mt-1 text-muted-foreground/70">
                Confidence: {confidence}% · State: {parsed.microState}
              </p>
            </details>
            <div className="flex items-center gap-1">
              {onMarkHelpful && (
                <Button
                  size="sm"
                  variant="ghost"
                  className="h-6 text-[11px] px-2 text-success hover:text-success"
                  onClick={() => {
                    onMarkHelpful();
                    handleDismiss();
                  }}
                >
                  <Sparkles className="w-3 h-3 mr-1" />
                  Helpful
                </Button>
              )}
              <Button
                size="sm"
                variant="ghost"
                className="h-6 text-[11px] px-2 text-muted-foreground"
                onClick={handleDismiss}
              >
                Got it
              </Button>
            </div>
          </div>
        </div>
      </Card>
    </div>
  );
}
