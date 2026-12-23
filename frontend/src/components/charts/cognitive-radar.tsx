"use client";

import { Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, ResponsiveContainer, Tooltip } from "recharts";

export interface CognitiveDimension {
  dimension: string;
  label: string;
  value: number;
  fullMark: number;
}

interface Props {
  data: CognitiveDimension[];
  height?: number;
}

const DIMENSION_LABELS: Record<string, string> = {
  planning_score: "Planning",
  debugging_score: "Debugging",
  persistence_score: "Persistence",
  exploration_score: "Exploration",
  verification_score: "Verification",
  hint_dependency: "Hint Dep.",
  strategy_switching: "Strategy Switch",
  optimization_awareness: "Optimization",
};

export function CognitiveRadar({ data, height = 320 }: Props) {
  // Map raw API data into display-friendly labels if caller passed raw keys.
  const normalized = data.map((d) => ({
    ...d,
    label: d.label || DIMENSION_LABELS[d.dimension] || d.dimension,
    fullMark: d.fullMark ?? 100,
  }));

  return (
    <ResponsiveContainer width="100%" height={height}>
      <RadarChart data={normalized} outerRadius="72%">
        <PolarGrid stroke="oklch(0.85 0.008 240)" />
        <PolarAngleAxis
          dataKey="label"
          tick={{
            fill: "oklch(0.40 0.015 240)",
            fontSize: 11,
            fontWeight: 500,
          }}
        />
        <PolarRadiusAxis
          angle={90}
          domain={[0, 100]}
          tick={{ fill: "oklch(0.70 0.008 240)", fontSize: 9 }}
          stroke="oklch(0.90 0.008 240)"
        />
        <Radar
          name="Score"
          dataKey="value"
          stroke="oklch(0.55 0.11 178)"
          fill="oklch(0.55 0.11 178 / 0.18)"
          strokeWidth={2}
          dot={{ r: 3, fill: "oklch(0.55 0.11 178)" }}
        />
        <Tooltip
          contentStyle={{
            background: "oklch(1 0 0)",
            border: "1px solid oklch(0.90 0.008 240)",
            borderRadius: 8,
            fontSize: 12,
          }}
          formatter={(value: number) => [`${value.toFixed(1)} / 100`, "Score"]}
        />
      </RadarChart>
    </ResponsiveContainer>
  );
}
