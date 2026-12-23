"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, type InterventionResponse, type ObserveResponse } from "@/lib/api";

interface UseSilentObserverArgs {
  sessionId: number | null;
  /** Hide cards that the user has already dismissed so they don't reappear. */
  onInterventionShown?: (intervention: InterventionResponse) => void;
  /** Called when an intervention is auto-created by the silent observer. */
  onSilentIntervention?: (intervention: InterventionResponse) => void;
}

interface UseSilentObserverReturn {
  /** The latest observation verdict from the backend. */
  latestObservation: ObserveResponse | null;
  /** Whether the observer is currently polling. */
  isPolling: boolean;
  /** Manually fire the observer right now (instead of waiting for the next tick). */
  pollNow: () => Promise<void>;
  /** The set of intervention ids we have already shown to the user. */
  dismissedIds: Set<number>;
  /** Mark an intervention as dismissed so it doesn't reappear. */
  dismiss: (id: number) => void;
}

const POLL_INTERVAL_MS = 15_000; // every 15 seconds while a session is active
const HEARTBEAT_INTERVAL_MS = 10_000; // push a CODE_EDIT heartbeat every 10s
const HEARTBEAT_IDLE_THRESHOLD_MS = 8_000; // if no edits for 8s, don't heartbeat

/**
 * The silent observer.
 *
 * Responsibilities:
 *   1. Periodically push a CODE_EDIT heartbeat so the backend knows whether
 *      the user is actively typing (vs frozen at the keyboard).
 *   2. Periodically poll the /observe endpoint, which returns:
 *        - the latest observation verdict (is_stuck, signal, etc.)
 *        - if the user is stuck AND out of cooldown, a freshly-created
 *          Intervention object
 *   3. Surface any new silent intervention to the UI via `onSilentIntervention`.
 *   4. Track dismissed interventions so we don't re-show them.
 */
export function useSilentObserver({
  sessionId,
  onInterventionShown,
  onSilentIntervention,
}: UseSilentObserverArgs): UseSilentObserverReturn {
  const [latestObservation, setLatestObservation] = useState<ObserveResponse | null>(null);
  const [isPolling, setIsPolling] = useState(false);
  const [dismissedIds, setDismissedIds] = useState<Set<number>>(new Set());

  // We keep the latest code in a ref so the heartbeat doesn't need to be in deps.
  const codeRef = useRef<string>("");
  const cursorRef = useRef<number>(0);
  const selectedTextRef = useRef<string>("");
  const lastEditRef = useRef<number>(0);
  const dismissedRef = useRef<Set<number>>(new Set());

  // Allow parent to update the latest code/cursor without re-mounting the hook.
  const setCodeSnapshot = useCallback(
    (code: string, cursorLine: number, selectedText?: string) => {
      codeRef.current = code;
      cursorRef.current = cursorLine;
      if (selectedText !== undefined) {
        selectedTextRef.current = selectedText;
      }
      lastEditRef.current = Date.now();
    },
    [],
  );

  // Expose setCodeSnapshot via a global event so the editor can push updates
  // without us having to thread a callback through props.
  useEffect(() => {
    const handler = (e: Event) => {
      const detail = (
        e as CustomEvent<{ code: string; cursorLine: number; selectedText?: string }>
      ).detail;
      if (detail) {
        setCodeSnapshot(detail.code, detail.cursorLine, detail.selectedText);
      }
    };
    window.addEventListener("cdt:code-update", handler as EventListener);
    return () => window.removeEventListener("cdt:code-update", handler as EventListener);
  }, [setCodeSnapshot]);

  // Listen for selection-only updates (when the user highlights text without typing).
  useEffect(() => {
    const handler = (e: Event) => {
      const detail = (e as CustomEvent<{ selectedText: string }>).detail;
      if (detail) {
        selectedTextRef.current = detail.selectedText;
      }
    };
    window.addEventListener("cdt:selection-update", handler as EventListener);
    return () => window.removeEventListener("cdt:selection-update", handler as EventListener);
  }, []);

  const dismiss = useCallback((id: number) => {
    setDismissedIds((prev) => {
      const next = new Set(prev);
      next.add(id);
      return next;
    });
    dismissedRef.current.add(id);
  }, []);

  const poll = useCallback(async () => {
    if (sessionId == null) return;
    setIsPolling(true);
    try {
      // First, push a heartbeat with the latest code snapshot.
      const sinceLastEdit = Date.now() - lastEditRef.current;
      if (sinceLastEdit < HEARTBEAT_IDLE_THRESHOLD_MS) {
        try {
          await api.heartbeat(sessionId, {
            code: codeRef.current,
            cursor_line: cursorRef.current,
            selected_text: selectedTextRef.current,
          });
        } catch {
          // Heartbeat failure is non-fatal - we still want to observe.
        }
      }

      // Then observe.
      const result = await api.observe(sessionId);
      setLatestObservation(result);

      // Surface any new silent intervention.
      if (result.intervention && result.intervention.id) {
        const id = result.intervention.id;
        if (!dismissedRef.current.has(id)) {
          onSilentIntervention?.(result.intervention);
          onInterventionShown?.(result.intervention);
        }
      }
    } catch (err) {
      // Network errors during polling should not crash the workspace.
      console.error("Silent observer poll failed:", err);
    } finally {
      setIsPolling(false);
    }
  }, [sessionId, onInterventionShown, onSilentIntervention]);

  // Start / stop the polling loop based on whether we have a session.
  useEffect(() => {
    if (sessionId == null) {
      setLatestObservation(null);
      return;
    }

    // Fire once immediately.
    poll();

    const interval = setInterval(poll, POLL_INTERVAL_MS);
    return () => clearInterval(interval);
  }, [sessionId, poll]);

  return {
    latestObservation,
    isPolling,
    pollNow: poll,
    dismissedIds,
    dismiss,
  };
}
