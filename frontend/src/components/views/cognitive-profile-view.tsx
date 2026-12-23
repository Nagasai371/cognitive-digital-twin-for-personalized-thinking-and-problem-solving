"use client";

import { useEffect, useState } from "react";
import { api, type CognitiveProfile } from "@/lib/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ArrowLeft, Brain, Sparkles } from "lucide-react";
import { CognitiveRadar, type CognitiveDimension } from "@/components/charts/cognitive-radar";

interface Props {
  onBack: () => void;
}

interface LearningStyleResponse {
  name: string;
  label: string;
  description: string;
  confidence: number;
  dominant_dimensions: string[];
  profile_scores: Record<string, number>;
}

interface StrategyEffectiveness {
  [strategy: string]: {
    avg_reward: number;
    count: number;
    total_reward: number;
  };
}

const DIMENSION_INFO: Record<
  string,
  { label: string; description: string; higherIsBetter: boolean }
> = {
  planning_score: {
    label: "Planning",
    description:
      "How much time you spend thinking before coding, and how stable your initial approach is. Built from time-to-first-attempt and strategy-switch frequency.",
    higherIsBetter: true,
  },
  debugging_score: {
    label: "Debugging",
    description:
      "Your effectiveness at recovering from errors. Rewards retrying quickly after a failure, penalizes repeating the same error.",
    higherIsBetter: true,
  },
  persistence_score: {
    label: "Persistence",
    description:
      "How long you keep trying before giving up. Built from number of retries, idle time, and whether the session was completed.",
    higherIsBetter: true,
  },
  exploration_score: {
    label: "Exploration",
    description:
      "Whether you try multiple approaches and reach for optimization-aware patterns. Penalizes brute-force-only attempts.",
    higherIsBetter: true,
  },
  verification_score: {
    label: "Verification",
    description:
      "How rigorously you test your solutions after writing them. Built from test-success rate and post-hint behavior.",
    higherIsBetter: true,
  },
  hint_dependency: {
    label: "Hint Dependency",
    description:
      "How often you rely on hints to make progress. Lower is better — it means you solve independently.",
    higherIsBetter: false,
  },
  strategy_switching: {
    label: "Strategy Switching",
    description:
      "How often you change approach mid-session. Some switching shows exploration, but excessive switching suggests confusion.",
    higherIsBetter: true,
  },
  optimization_awareness: {
    label: "Optimization Awareness",
    description:
      "Whether you reach for optimal data structures (hash maps, DP, two pointers) instead of brute force.",
    higherIsBetter: true,
  },
};

const STRATEGY_LABELS: Record<string, string> = {
  DIRECT_HINT: "Direct Hint",
  CONCEPTUAL_HINT: "Conceptual Hint",
  QUESTION_BASED_GUIDANCE: "Question-Based Guidance",
  STEP_BY_STEP_GUIDANCE: "Step-by-Step Guidance",
  DEBUGGING_GUIDANCE: "Debugging Guidance",
  EXAMPLE_BASED_GUIDANCE: "Example-Based Guidance",
  NO_INTERVENTION: "No Intervention",
};

export function CognitiveProfileView({ onBack }: Props) {
  const [profile, setProfile] = useState<CognitiveProfile | null>(null);
  const [style, setStyle] = useState<LearningStyleResponse | null>(null);
  const [effectiveness, setEffectiveness] = useState<StrategyEffectiveness | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.getCognitiveProfile(),
      api.getLearningStyle(),
      api.getStrategyEffectiveness(),
    ])
      .then(([p, s, e]) => {
        setProfile(p);
        setStyle(s as LearningStyleResponse);
        setEffectiveness(e);
      })
      .catch((err) => console.error("Failed to load profile:", err))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="p-6 space-y-6 max-w-5xl mx-auto">
        <Skeleton className="h-9 w-48" />
        <Skeleton className="h-80" />
      </div>
    );
  }

  const dimensions: CognitiveDimension[] = profile
    ? Object.keys(DIMENSION_INFO).map((key) => ({
        dimension: key,
        label: DIMENSION_INFO[key].label,
        value: profile[key as keyof CognitiveProfile] as number,
        fullMark: 100,
      }))
    : [];

  return (
    <div className="p-6 space-y-6 max-w-5xl mx-auto">
      <div className="flex items-center gap-3">
        <Button variant="ghost" size="sm" onClick={onBack}>
          <ArrowLeft className="w-4 h-4 mr-1.5" />
          Dashboard
        </Button>
      </div>

      <div className="space-y-1">
        <h1 className="text-3xl font-semibold tracking-tight flex items-center gap-2">
          <Brain className="w-6 h-6 text-primary" />
          Cognitive profile
        </h1>
        <p className="text-muted-foreground text-sm max-w-2xl">
          These 8 dimensions are the result of the deep research that powers the cognitive twin. Each one is updated via an Exponentially Weighted Moving Average (EWMA, α = 0.3) after every session, so your profile drifts toward your true cognitive patterns over time.
        </p>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Cognitive dimensions</CardTitle>
            <CardDescription>Live radar across all 8 EWMA-tracked dimensions.</CardDescription>
          </CardHeader>
          <CardContent>
            <CognitiveRadar data={dimensions} height={360} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-primary" />
              Derived learning style
            </CardTitle>
            <CardDescription>
              Computed by combining your strongest + weakest dimensions.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <div className="text-2xl font-semibold tracking-tight">
                {style?.label ?? "Balanced"}
              </div>
              <p className="text-sm text-muted-foreground mt-1 leading-relaxed">
                {style?.description}
              </p>
            </div>
            <div>
              <div className="text-xs text-muted-foreground mb-2">
                Confidence: {Math.round((style?.confidence ?? 0) * 100)}%
              </div>
              <div className="h-2 bg-muted rounded-full overflow-hidden">
                <div
                  className="h-full bg-primary rounded-full transition-all duration-700"
                  style={{ width: `${(style?.confidence ?? 0) * 100}%` }}
                />
              </div>
            </div>
            {style?.dominant_dimensions && style.dominant_dimensions.length > 0 && (
              <div>
                <div className="text-xs text-muted-foreground mb-2">Driven by</div>
                <div className="flex flex-wrap gap-1.5">
                  {style.dominant_dimensions.map((d) => (
                    <Badge key={d} variant="secondary" className="text-xs font-mono">
                      {d.replace("_score", "")}
                    </Badge>
                  ))}
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Dimension breakdown</CardTitle>
          <CardDescription>
            What each dimension measures and how it is computed.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2">
          {dimensions.map((d) => {
            const info = DIMENSION_INFO[d.dimension];
            return (
              <div
                key={d.dimension}
                className="flex items-start gap-4 p-3 rounded-lg border border-border/60 hover:bg-secondary/40 transition-colors"
              >
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="font-medium text-sm">{info.label}</span>
                    <Badge
                      variant="outline"
                      className={`text-xs ${
                        info.higherIsBetter
                          ? d.value >= 60
                            ? "text-success border-success/30 bg-success/5"
                            : d.value < 40
                              ? "text-warning border-warning/30 bg-warning/5"
                              : ""
                          : d.value >= 60
                            ? "text-warning border-warning/30 bg-warning/5"
                            : d.value < 40
                              ? "text-success border-success/30 bg-success/5"
                              : ""
                      }`}
                    >
                      {info.higherIsBetter ? "Higher is better" : "Lower is better"}
                    </Badge>
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">
                    {info.description}
                  </p>
                </div>
                <div className="text-right shrink-0">
                  <div className="text-lg font-semibold tabular-nums">
                    {d.value.toFixed(1)}
                  </div>
                  <div className="text-xs text-muted-foreground">/ 100</div>
                </div>
              </div>
            );
          })}
        </CardContent>
      </Card>

      {effectiveness && Object.keys(effectiveness).length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Strategy effectiveness</CardTitle>
            <CardDescription>
              How each intervention strategy has performed for you historically.
              Higher reward means the strategy actually helped you make progress.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {Object.entries(effectiveness)
              .sort(([, a], [, b]) => b.avg_reward - a.avg_reward)
              .map(([strategy, stats]) => (
                <div
                  key={strategy}
                  className="flex items-center gap-4 p-3 rounded-lg border border-border/60"
                >
                  <div className="flex-1">
                    <div className="font-medium text-sm">
                      {STRATEGY_LABELS[strategy] ?? strategy}
                    </div>
                    <div className="text-xs text-muted-foreground">
                      Used {stats.count} time{stats.count === 1 ? "" : "s"}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="font-semibold tabular-nums">
                      {stats.avg_reward.toFixed(2)}
                    </div>
                    <div className="text-xs text-muted-foreground">avg reward</div>
                  </div>
                  <div className="w-24 h-2 bg-muted rounded-full overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all duration-500"
                      style={{
                        width: `${Math.max(0, Math.min(100, (stats.avg_reward + 1) * 50))}%`,
                        background:
                          stats.avg_reward > 0.3
                            ? "oklch(0.65 0.14 150)"
                            : stats.avg_reward > 0
                              ? "oklch(0.75 0.13 75)"
                              : "oklch(0.62 0.18 25)",
                      }}
                    />
                  </div>
                </div>
              ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
