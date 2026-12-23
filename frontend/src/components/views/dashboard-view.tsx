"use client";

import { useEffect, useState } from "react";
import { api, type CognitiveProfile, type DashboardOverview, type LearningStyleInfo, type RecentSession, type PerformancePoint } from "@/lib/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Brain, Activity, Clock, CheckCircle2, Sparkles, Target, TrendingUp, ArrowRight, RefreshCw } from "lucide-react";
import { CognitiveRadar, type CognitiveDimension } from "@/components/charts/cognitive-radar";
import { formatDistanceToNow, formatDuration } from "@/lib/format";

interface Props {
  onStartProblem: () => void;
  onViewProfile: () => void;
}

export function DashboardView({ onStartProblem, onViewProfile }: Props) {
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [profile, setProfile] = useState<CognitiveProfile | null>(null);
  const [style, setStyle] = useState<LearningStyleInfo | null>(null);
  const [recent, setRecent] = useState<RecentSession[]>([]);
  const [performance, setPerformance] = useState<PerformancePoint[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [ov, pf, st, rc, perf] = await Promise.all([
        api.getDashboardOverview(),
        api.getCognitiveProfile(),
        api.getLearningStyle(),
        api.getRecentSessions(8),
        api.getPerformance(),
      ]);
      setOverview(ov);
      setProfile(pf);
      setStyle(st as unknown as LearningStyleInfo);
      setRecent(rc);
      setPerformance(perf.performance);
    } catch (err) {
      console.error("Failed to load dashboard:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const refresh = async () => {
    setRefreshing(true);
    await loadAll();
    setRefreshing(false);
  };

  if (loading) {
    return (
      <div className="p-6 space-y-6 max-w-7xl mx-auto">
        <Skeleton className="h-10 w-64" />
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-28" />
          ))}
        </div>
        <div className="grid lg:grid-cols-3 gap-6">
          <Skeleton className="h-96 lg:col-span-2" />
          <Skeleton className="h-96" />
        </div>
      </div>
    );
  }

  const dimensions: CognitiveDimension[] = profile
    ? [
        { dimension: "planning_score", label: "Planning", value: profile.planning_score, fullMark: 100 },
        { dimension: "debugging_score", label: "Debugging", value: profile.debugging_score, fullMark: 100 },
        { dimension: "persistence_score", label: "Persistence", value: profile.persistence_score, fullMark: 100 },
        { dimension: "exploration_score", label: "Exploration", value: profile.exploration_score, fullMark: 100 },
        { dimension: "verification_score", label: "Verification", value: profile.verification_score, fullMark: 100 },
        { dimension: "hint_dependency", label: "Hint Dep.", value: profile.hint_dependency, fullMark: 100 },
        { dimension: "strategy_switching", label: "Strategy", value: profile.strategy_switching, fullMark: 100 },
        { dimension: "optimization_awareness", label: "Optimization", value: profile.optimization_awareness, fullMark: 100 },
      ]
    : [];

  return (
    <div className="p-6 space-y-8 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-muted-foreground text-sm">
            <span className="inline-flex w-1.5 h-1.5 rounded-full bg-success animate-soft-pulse" />
            Cognitive twin online
          </div>
          <h1 className="text-3xl font-semibold tracking-tight">Your cognitive dashboard</h1>
          <p className="text-muted-foreground text-sm max-w-2xl">
            A snapshot of how your brain works on coding problems, derived from {overview?.problems_attempted ?? 0} session{(overview?.problems_attempted ?? 0) === 1 ? "" : "s"} so far.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={refresh} disabled={refreshing}>
            <RefreshCw className={`w-3.5 h-3.5 mr-1.5 ${refreshing ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button variant="outline" size="sm" onClick={onViewProfile}>
            <Brain className="w-3.5 h-3.5 mr-1.5" />
            Full profile
          </Button>
          <Button size="sm" onClick={onStartProblem}>
            <Sparkles className="w-3.5 h-3.5 mr-1.5" />
            Solve a problem
          </Button>
        </div>
      </div>

      {/* KPI strip */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <KpiCard
          icon={<Target className="w-4 h-4" />}
          label="Problems solved"
          value={overview?.problems_solved ?? 0}
          sub={`of ${overview?.problems_attempted ?? 0} attempted`}
        />
        <KpiCard
          icon={<CheckCircle2 className="w-4 h-4" />}
          label="Accuracy"
          value={`${overview?.accuracy ?? 0}%`}
          sub={`${overview?.current_streak ?? 0}-session streak`}
        />
        <KpiCard
          icon={<Clock className="w-4 h-4" />}
          label="Avg session time"
          value={formatDuration(overview?.average_time_seconds ?? 0)}
          sub="completed sessions only"
        />
        <KpiCard
          icon={<Sparkles className="w-4 h-4" />}
          label="Hints received"
          value={overview?.total_hints_requested ?? 0}
          sub="silent + manual"
        />
      </div>

      {/* Cognitive profile radar + learning style */}
      <div className="grid lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="text-lg flex items-center gap-2">
              <Activity className="w-4 h-4 text-primary" />
              Cognitive profile
            </CardTitle>
            <CardDescription>
              Eight EWMA-smoothed dimensions derived from your coding behavior. Higher is better, except for Hint Dependency where lower means more independent.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <CognitiveRadar data={dimensions} height={340} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg flex items-center gap-2">
              <Brain className="w-4 h-4 text-primary" />
              Learning style
            </CardTitle>
            <CardDescription>Derived from your 8 dimensions.</CardDescription>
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
            {style?.name === "balanced" && (
              <p className="text-xs text-muted-foreground bg-muted/50 rounded-md p-3">
                Solve 2-3 more problems so the twin can detect your strongest thinking style.
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Recent sessions + performance trend */}
      <div className="grid lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Recent sessions</CardTitle>
            <CardDescription>Your latest problem attempts.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {recent.length === 0 ? (
              <EmptyState
                icon={<Target className="w-5 h-5" />}
                title="No sessions yet"
                body="Start your first problem and the twin will start learning your patterns."
                action={
                  <Button size="sm" onClick={onStartProblem}>
                    Pick a problem
                    <ArrowRight className="w-3.5 h-3.5 ml-1" />
                  </Button>
                }
              />
            ) : (
              recent.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between gap-3 p-3 rounded-lg border border-border/60 hover:bg-secondary/40 transition-colors"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <StatusDot status={s.status} passed={s.passed_all_tests} />
                    <div className="min-w-0">
                      <div className="text-sm font-medium truncate">{s.problem_title}</div>
                      <div className="text-xs text-muted-foreground">
                        {s.difficulty} · {s.started_at ? formatDistanceToNow(s.started_at) : "—"}
                      </div>
                    </div>
                  </div>
                  <div className="text-right text-xs text-muted-foreground">
                    {s.status === "completed" ? (
                      <Badge variant="outline" className="text-success border-success/30 bg-success/5">Solved</Badge>
                    ) : s.status === "abandoned" ? (
                      <Badge variant="outline" className="text-warning border-warning/30 bg-warning/5">Abandoned</Badge>
                    ) : (
                      <Badge variant="outline">Active</Badge>
                    )}
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-primary" />
              Accuracy over time
            </CardTitle>
            <CardDescription>Cumulative solve rate across sessions.</CardDescription>
          </CardHeader>
          <CardContent>
            {performance.length === 0 ? (
              <EmptyState
                icon={<TrendingUp className="w-5 h-5" />}
                title="No data yet"
                body="Your accuracy trend will appear here once you complete a few sessions."
              />
            ) : (
              <PerformanceSparkline points={performance} />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function KpiCard({ icon, label, value, sub }: { icon: React.ReactNode; label: string; value: string | number; sub: string }) {
  return (
    <Card className="border-border/60">
      <CardContent className="p-5">
        <div className="flex items-start justify-between">
          <div className="space-y-1.5">
            <div className="text-xs text-muted-foreground uppercase tracking-wide">{label}</div>
            <div className="text-2xl font-semibold tracking-tight">{value}</div>
            <div className="text-xs text-muted-foreground">{sub}</div>
          </div>
          <div className="w-8 h-8 rounded-lg bg-primary/10 text-primary flex items-center justify-center">
            {icon}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function StatusDot({ status, passed }: { status: string; passed: boolean }) {
  let color = "bg-muted-foreground";
  if (status === "completed" && passed) color = "bg-success";
  else if (status === "abandoned") color = "bg-warning";
  else if (status === "active") color = "bg-primary";
  return <span className={`inline-block w-2 h-2 rounded-full ${color}`} />;
}

function EmptyState({ icon, title, body, action }: { icon: React.ReactNode; title: string; body: string; action?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-10 px-4">
      <div className="w-12 h-12 rounded-xl bg-muted text-muted-foreground flex items-center justify-center mb-3">
        {icon}
      </div>
      <div className="font-medium text-sm mb-1">{title}</div>
      <p className="text-xs text-muted-foreground max-w-xs mb-4">{body}</p>
      {action}
    </div>
  );
}

function PerformanceSparkline({ points }: { points: PerformancePoint[] }) {
  const max = 100;
  const w = 100; // %
  const h = 120; // px
  const step = points.length > 1 ? w / (points.length - 1) : 0;
  const path = points
    .map((p, i) => {
      const x = i * step;
      const y = h - (p.cumulative_accuracy / max) * h;
      return `${i === 0 ? "M" : "L"}${x},${y}`;
    })
    .join(" ");
  return (
    <div className="space-y-3">
      <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" className="w-full h-32">
        <defs>
          <linearGradient id="perf-grad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="oklch(0.55 0.11 178 / 0.3)" />
            <stop offset="100%" stopColor="oklch(0.55 0.11 178 / 0)" />
          </linearGradient>
        </defs>
        <path d={`${path} L${w},${h} L0,${h} Z`} fill="url(#perf-grad)" />
        <path d={path} fill="none" stroke="oklch(0.55 0.11 178)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
        {points.map((p, i) => (
          <circle
            key={i}
            cx={i * step}
            cy={h - (p.cumulative_accuracy / max) * h}
            r="1.5"
            fill={p.solved ? "oklch(0.65 0.14 150)" : "oklch(0.62 0.18 25)"}
            vectorEffect="non-scaling-stroke"
          />
        ))}
      </svg>
      <div className="flex flex-wrap gap-1.5">
        {points.slice(-6).map((p, i) => (
          <Badge
            key={i}
            variant="outline"
            className={`text-xs ${p.solved ? "text-success border-success/30" : "text-warning border-warning/30"}`}
          >
            #{p.session_number}: {p.solved ? "Solved" : "Failed"}
          </Badge>
        ))}
      </div>
    </div>
  );
}
