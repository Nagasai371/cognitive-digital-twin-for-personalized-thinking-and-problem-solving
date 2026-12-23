"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import { AuthView } from "@/components/views/auth-view";
import { DashboardView } from "@/components/views/dashboard-view";
import { ProblemPickerView } from "@/components/views/problem-picker-view";
import { WorkspaceView } from "@/components/views/workspace-view";
import { CognitiveProfileView } from "@/components/views/cognitive-profile-view";
import { Button } from "@/components/ui/button";
import { Brain, LayoutDashboard, LogOut, Sparkles, User } from "lucide-react";

type View =
  | { kind: "dashboard" }
  | { kind: "problems" }
  | { kind: "workspace"; problemId: number }
  | { kind: "profile" };

export default function Home() {
  const { user, status, logout, bootstrap } = useAuth();
  const [view, setView] = useState<View>({ kind: "dashboard" });

  useEffect(() => {
    bootstrap();
  }, [bootstrap]);

  // While we're checking the stored token, show a quiet splash.
  if (status === "loading") {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="flex items-center gap-3 text-muted-foreground">
          <Brain className="w-5 h-5 animate-soft-pulse text-primary" />
          <span className="text-sm">Waking up your cognitive twin...</span>
        </div>
      </div>
    );
  }

  if (status === "unauthenticated") {
    return <AuthView />;
  }

  // Authenticated - render the workspace shell.
  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-border/60 bg-background/95 backdrop-blur sticky top-0 z-20">
        <div className="max-w-7xl mx-auto px-6 h-14 flex items-center justify-between gap-4">
          <button
            onClick={() => setView({ kind: "dashboard" })}
            className="flex items-center gap-2.5 hover:opacity-80 transition-opacity"
          >
            <div className="w-7 h-7 rounded-lg bg-primary text-primary-foreground flex items-center justify-center">
              <Brain className="w-4 h-4" />
            </div>
            <div className="flex flex-col leading-none">
              <span className="font-semibold text-sm tracking-tight">Cognitive Digital Twin</span>
              <span className="text-[10px] text-muted-foreground hidden sm:inline">
                Personalized coding mentor
              </span>
            </div>
          </button>

          <nav className="flex items-center gap-1">
            <NavButton
              active={view.kind === "dashboard"}
              onClick={() => setView({ kind: "dashboard" })}
              icon={<LayoutDashboard className="w-3.5 h-3.5" />}
              label="Dashboard"
            />
            <NavButton
              active={view.kind === "profile"}
              onClick={() => setView({ kind: "profile" })}
              icon={<Sparkles className="w-3.5 h-3.5" />}
              label="Profile"
            />
            <Button
              size="sm"
              variant="outline"
              onClick={() => setView({ kind: "problems" })}
              className="ml-2"
            >
              <Sparkles className="w-3.5 h-3.5 mr-1.5" />
              Solve
            </Button>
            <div className="hidden sm:flex items-center gap-2 ml-3 pl-3 border-l border-border/60">
              <div className="w-7 h-7 rounded-full bg-secondary text-secondary-foreground flex items-center justify-center text-xs font-medium">
                {user?.username?.charAt(0).toUpperCase() ?? <User className="w-3.5 h-3.5" />}
              </div>
              <span className="text-xs text-muted-foreground max-w-[8rem] truncate">
                {user?.username}
              </span>
            </div>
            <Button size="sm" variant="ghost" onClick={logout} className="text-muted-foreground">
              <LogOut className="w-3.5 h-3.5" />
            </Button>
          </nav>
        </div>
      </header>

      <main className="flex-1">
        {view.kind === "dashboard" && (
          <DashboardView
            onStartProblem={() => setView({ kind: "problems" })}
            onViewProfile={() => setView({ kind: "profile" })}
          />
        )}
        {view.kind === "problems" && (
          <ProblemPickerView
            onPick={(id) => setView({ kind: "workspace", problemId: id })}
            onBack={() => setView({ kind: "dashboard" })}
          />
        )}
        {view.kind === "workspace" && (
          <WorkspaceView
            problemId={view.problemId}
            onExit={() => setView({ kind: "dashboard" })}
          />
        )}
        {view.kind === "profile" && (
          <CognitiveProfileView onBack={() => setView({ kind: "dashboard" })} />
        )}
      </main>

      <footer className="border-t border-border/40 bg-background py-4 text-center text-xs text-muted-foreground">
        Cognitive Digital Twin · A workspace that learns how your brain works
      </footer>
    </div>
  );
}

function NavButton({
  active,
  onClick,
  icon,
  label,
}: {
  active: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  label: string;
}) {
  return (
    <Button
      size="sm"
      variant={active ? "secondary" : "ghost"}
      onClick={onClick}
      className="text-xs"
    >
      {icon}
      <span className="ml-1.5 hidden sm:inline">{label}</span>
    </Button>
  );
}
