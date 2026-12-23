"use client";

import { useEffect, useState } from "react";
import { api, type ProblemBrief } from "@/lib/api";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { ArrowLeft, ArrowRight, Search, Sparkles } from "lucide-react";
import { difficultyColor } from "@/lib/format";

interface Props {
  onPick: (problemId: number) => void;
  onBack: () => void;
}

const CATEGORIES = [
  "All",
  "Arrays",
  "Stacks",
  "Math",
  "Dynamic Programming",
  "Sliding Window",
  "Two Pointers",
  "Hash Maps",
  "Sorting",
];

const DIFFICULTIES = ["All", "easy", "medium", "hard"];

export function ProblemPickerView({ onPick, onBack }: Props) {
  const [problems, setProblems] = useState<ProblemBrief[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [cat, setCat] = useState("All");
  const [diff, setDiff] = useState("All");

  useEffect(() => {
    const filters: { difficulty?: string; category?: string } = {};
    if (diff !== "All") filters.difficulty = diff;
    if (cat !== "All") filters.category = cat;
    let cancelled = false;
    // Defer the setState call so it doesn't run synchronously inside the
    // effect body (which React 19's linter warns against for cascading renders).
    Promise.resolve().then(() => {
      if (!cancelled) setLoading(true);
    });
    api
      .listProblems(filters)
      .then((probs) => {
        if (!cancelled) setProblems(probs);
      })
      .catch((err) => console.error("Failed to load problems:", err))
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [cat, diff]);

  const filtered = problems.filter((p) =>
    search ? p.title.toLowerCase().includes(search.toLowerCase()) : true,
  );

  return (
    <div className="p-6 space-y-6 max-w-7xl mx-auto">
      <div className="flex items-center gap-3">
        <Button variant="ghost" size="sm" onClick={onBack}>
          <ArrowLeft className="w-4 h-4 mr-1.5" />
          Dashboard
        </Button>
      </div>

      <div className="space-y-1">
        <h1 className="text-3xl font-semibold tracking-tight">Pick a problem</h1>
        <p className="text-muted-foreground text-sm max-w-2xl">
          Choose any problem to start a session. The cognitive twin will silently observe your behavior, learn from it, and slide in personalized hints the moment it detects you are stuck.
        </p>
      </div>

      <div className="flex flex-col md:flex-row md:items-center gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search problems by title..."
            className="pl-9 max-w-md"
          />
        </div>
        <div className="flex flex-wrap gap-1.5">
          {DIFFICULTIES.map((d) => (
            <Button
              key={d}
              size="sm"
              variant={diff === d ? "default" : "outline"}
              onClick={() => setDiff(d)}
              className="text-xs"
            >
              {d === "All" ? "All levels" : d.charAt(0).toUpperCase() + d.slice(1)}
            </Button>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {CATEGORIES.map((c) => (
          <Button
            key={c}
            size="sm"
            variant={cat === c ? "secondary" : "ghost"}
            onClick={() => setCat(c)}
            className="text-xs"
          >
            {c}
          </Button>
        ))}
      </div>

      {loading ? (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <Skeleton key={i} className="h-32" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center text-muted-foreground">
            No problems match your filters.
          </CardContent>
        </Card>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((p) => (
            <Card
              key={p.id}
              className="group hover:shadow-md hover:border-primary/30 transition-all cursor-pointer"
              onClick={() => onPick(p.id)}
            >
              <CardContent className="p-5 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="font-semibold text-base tracking-tight group-hover:text-primary transition-colors">
                    {p.title}
                  </div>
                  <Badge
                    variant="outline"
                    className={`text-xs capitalize ${difficultyColor(p.difficulty)}`}
                  >
                    {p.difficulty}
                  </Badge>
                </div>
                <div className="text-xs text-muted-foreground font-mono">
                  {p.category}
                </div>
                <div className="flex items-center justify-between pt-2">
                  <div className="text-xs text-muted-foreground flex items-center gap-1">
                    <Sparkles className="w-3 h-3" />
                    Twin will observe silently
                  </div>
                  <div className="text-primary group-hover:translate-x-0.5 transition-transform">
                    <ArrowRight className="w-4 h-4" />
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
