"use client";

import { useState } from "react";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Brain, Sparkles, Eye, Activity, Loader2 } from "lucide-react";

export function AuthView() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "login") {
        await login(username, password);
      } else {
        await register({ username, email, password, full_name: fullName || undefined });
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Something went wrong.";
      setError(msg);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      {/* Left: brand / narrative */}
      <div className="relative hidden lg:flex flex-col justify-between p-12 bg-gradient-to-br from-secondary via-background to-accent overflow-hidden">
        <div
          className="absolute inset-0 opacity-50 pointer-events-none"
          style={{
            backgroundImage:
              "radial-gradient(circle at 20% 30%, oklch(0.55 0.11 178 / 0.08), transparent 40%), radial-gradient(circle at 80% 70%, oklch(0.55 0.16 290 / 0.06), transparent 40%)",
          }}
        />
        <div className="relative">
          <div className="flex items-center gap-3 mb-2">
            <div className="w-10 h-10 rounded-xl bg-primary text-primary-foreground flex items-center justify-center shadow-sm">
              <Brain className="w-5 h-5" />
            </div>
            <span className="font-semibold text-lg tracking-tight">
              Cognitive Digital Twin
            </span>
          </div>
          <p className="text-sm text-muted-foreground max-w-sm">
            An invisible coding mentor that learns how your brain works.
          </p>
        </div>

        <div className="relative space-y-6 max-w-md">
          <h1 className="text-4xl font-semibold tracking-tight leading-tight">
            You never have to{" "}
            <span className="text-primary">ask</span> for help.
            <br />
            The workspace already knows.
          </h1>

          <div className="space-y-4">
            <Feature
              icon={<Eye className="w-4 h-4" />}
              title="It observes silently"
              body="Background timers watch your cursor, your runs, your errors. If you freeze or repeat the same mistake, the system notices."
            />
            <Feature
              icon={<Activity className="w-4 h-4" />}
              title="It remembers how you think"
              body="Your cognitive profile tracks 8 dimensions: planning, debugging, persistence, exploration, verification, hint dependency, strategy switching, optimization awareness."
            />
            <Feature
              icon={<Sparkles className="w-4 h-4" />}
              title="It adapts in real time"
              body="The AI engine generates a hint tailored to your style — analogies for story-learners, formulas for math-learners, experiments for tinkerers."
            />
          </div>
        </div>

        <div className="relative text-xs text-muted-foreground">
          Built on the cognitive twin framework · 8 EWMA dimensions ·
          Rule-based strategy engine + AI hint generation
        </div>
      </div>

      {/* Right: auth form */}
      <div className="flex items-center justify-center p-6 sm:p-12">
        <Card className="w-full max-w-sm shadow-sm border-border/60">
          <CardHeader className="space-y-1">
            <CardTitle className="text-xl">
              {mode === "login" ? "Welcome back" : "Create your account"}
            </CardTitle>
            <CardDescription>
              {mode === "login"
                ? "Sign in to continue your personalized practice."
                : "Start with a fresh cognitive profile at 50 on every dimension."}
            </CardDescription>
          </CardHeader>
          <form onSubmit={handleSubmit}>
            <CardContent className="space-y-3">
              {mode === "register" && (
                <div className="space-y-1.5">
                  <Label htmlFor="fullName">
                    Full name{" "}
                    <span className="text-muted-foreground text-xs">
                      (optional)
                    </span>
                  </Label>
                  <Input
                    id="fullName"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    autoComplete="name"
                    placeholder="Alex Rivera"
                  />
                </div>
              )}
              <div className="space-y-1.5">
                <Label htmlFor="username">Username</Label>
                <Input
                  id="username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  required
                  minLength={3}
                  autoComplete="username"
                  placeholder="alex_codes"
                />
              </div>
              {mode === "register" && (
                <div className="space-y-1.5">
                  <Label htmlFor="email">Email</Label>
                  <Input
                    id="email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                    autoComplete="email"
                    placeholder="alex@example.com"
                  />
                </div>
              )}
              <div className="space-y-1.5">
                <Label htmlFor="password">Password</Label>
                <Input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  minLength={6}
                  autoComplete={
                    mode === "login" ? "current-password" : "new-password"
                  }
                  placeholder="At least 6 characters"
                />
              </div>
              {error && (
                <p className="text-sm text-destructive bg-destructive/5 border border-destructive/20 rounded-md px-3 py-2">
                  {error}
                </p>
              )}
            </CardContent>
            <CardFooter className="flex flex-col gap-3">
              <Button type="submit" className="w-full" disabled={busy}>
                {busy && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                {mode === "login" ? "Sign in" : "Create account"}
              </Button>
              <Button
                type="button"
                variant="ghost"
                className="w-full text-muted-foreground"
                onClick={() => {
                  setMode(mode === "login" ? "register" : "login");
                  setError(null);
                }}
              >
                {mode === "login"
                  ? "Don't have an account? Sign up"
                  : "Already have an account? Sign in"}
              </Button>
            </CardFooter>
          </form>
        </Card>
      </div>
    </div>
  );
}

function Feature({
  icon,
  title,
  body,
}: {
  icon: React.ReactNode;
  title: string;
  body: string;
}) {
  return (
    <div className="flex gap-3">
      <div className="w-8 h-8 shrink-0 rounded-lg bg-primary/10 text-primary flex items-center justify-center">
        {icon}
      </div>
      <div className="space-y-0.5">
        <div className="font-medium text-sm">{title}</div>
        <div className="text-xs text-muted-foreground leading-relaxed">
          {body}
        </div>
      </div>
    </div>
  );
}
