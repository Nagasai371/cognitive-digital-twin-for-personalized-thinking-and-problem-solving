"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

// ---------------------------------------------------------------------------
// Signal collector — converts raw editor events into derived features.
//
// PRIVACY-FIRST DESIGN (per Shadman 2025):
// Raw keystroke timings (inter-key intervals, key-hold durations) are
// biometric. We NEVER transmit them. We only compute derived aggregates
// (burst counts, deletion ratios, pause counts) and send those up.
//
// The collector maintains a rolling 10-second buffer of raw events, computes
// the derived features every 2 seconds, pushes them to the backend, and
// surfaces the returned micro-state to the UI.
// ---------------------------------------------------------------------------

interface RawEvent {
  ts: number; // epoch ms
  kind:
    | "keydown"
    | "keyup"
    | "cursor"
    | "selection"
    | "scroll"
    | "paste"
    | "run"
    | "edit"
    | "comment"
    | "todo"
    | "error"
    | "success";
  // Optional context depending on kind:
  // - keydown: { key, isDeletion (backspace/delete), isCharInsertion }
  // - paste: { charCount }
  // - edit: { delta (chars added - removed), hasComment, hasTodo }
  // - run: { codeHash, passed }
  // - error: { message }
  meta?: Record<string, unknown>;
}

const WINDOW_MS = 10_000; // 10s rolling window
const PUSH_INTERVAL_MS = 2_000; // push every 2s
const PAUSE_BOUNDARY_MS = 2_000; // Rosenqvist 2015: >2s = pause
const HIGH_PASTE_CHAR_THRESHOLD = 200; // bulk-paste threshold

// Compute a simple hash of the code so we can detect identical consecutive runs.
function quickHash(s: string): string {
  let h = 0;
  for (let i = 0; i < s.length; i++) {
    h = ((h << 5) - h + s.charCodeAt(i)) | 0;
  }
  return String(h);
}

export interface LiveSignalsSnapshot {
  window_s: number;
  keystroke_count: number;
  burst_count: number;
  avg_inter_key_interval_ms: number;
  deletion_count: number;
  insertion_count: number;
  deletion_ratio: number;
  paste_count: number;
  paste_char_count: number;
  pause_count: number;
  longest_pause_s: number;
  pre_edit_pause_s: number;
  post_edit_pause_s: number;
  cursor_move_count: number;
  selection_count: number;
  scroll_event_count: number;
  edit_distance: number;
  comment_toggled: boolean;
  todo_inserted: boolean;
  run_count: number;
  last_run_identical: boolean;
  identical_run_streak: number;
  error_count: number;
  test_success_count: number;
  unique_error_messages: number;
  session_active_s: number;
  last_run_passed: boolean;
}

export interface MicroStateResult {
  micro_state: {
    state: string;
    confidence: number;
    reason: string;
    dominant_signals: string[];
    suggested_action: "observe" | "nudge" | "hint" | "celebrate" | "none";
    at_zpd_edge: boolean;
    cognitive_load: number;
  };
  state_distribution: Record<string, number>;
  twin_visible: boolean;
  captured_at: string;
}

interface UseSignalCollectorArgs {
  sessionId: number | null;
  /** Latest code in the editor (so we can hash it for identical-run detection). */
  getCode: () => string;
  /** Surface the latest micro-state to the UI. */
  onMicroState?: (state: MicroStateResult | null) => void;
}

export function useSignalCollector({
  sessionId,
  getCode,
  onMicroState,
}: UseSignalCollectorArgs) {
  const bufferRef = useRef<RawEvent[]>([]);
  const lastEditTsRef = useRef<number>(0);
  const lastRunHashRef = useRef<string>("");
  const identicalStreakRef = useRef<number>(0);
  const errorMessagesRef = useRef<Set<string>>(new Set());
  const sessionStartRef = useRef<number>(Date.now());
  const lastPushRef = useRef<number>(0);
  const lastMicroStateRef = useRef<MicroStateResult | null>(null);
  const [isCollecting, setIsCollecting] = useState(false);
  const [lastState, setLastState] = useState<MicroStateResult | null>(null);

  // Reset the buffer when the session changes.
  useEffect(() => {
    bufferRef.current = [];
    lastEditTsRef.current = 0;
    lastRunHashRef.current = "";
    identicalStreakRef.current = 0;
    errorMessagesRef.current = new Set();
    sessionStartRef.current = Date.now();
    lastPushRef.current = 0;
    lastMicroStateRef.current = null;
    setLastState(null);
    if (sessionId != null) {
      setIsCollecting(true);
    } else {
      setIsCollecting(false);
    }
  }, [sessionId]);

  // Public API: editor calls these methods to record raw events.
  const recordKeydown = useCallback((key: string) => {
    if (!sessionId) return;
    const isDeletion = key === "Backspace" || key === "Delete";
    const isCharInsertion = key.length === 1 && !isDeletion;
    bufferRef.current.push({
      ts: Date.now(),
      kind: "keydown",
      meta: { key, isDeletion, isCharInsertion },
    });
  }, [sessionId]);

  const recordCursor = useCallback(() => {
    if (!sessionId) return;
    bufferRef.current.push({ ts: Date.now(), kind: "cursor" });
  }, [sessionId]);

  const recordSelection = useCallback(() => {
    if (!sessionId) return;
    bufferRef.current.push({ ts: Date.now(), kind: "selection" });
  }, [sessionId]);

  const recordScroll = useCallback(() => {
    if (!sessionId) return;
    bufferRef.current.push({ ts: Date.now(), kind: "scroll" });
  }, [sessionId]);

  const recordPaste = useCallback((charCount: number) => {
    if (!sessionId) return;
    bufferRef.current.push({ ts: Date.now(), kind: "paste", meta: { charCount } });
  }, [sessionId]);

  const recordRun = useCallback((passed: boolean, errorMessage?: string) => {
    if (!sessionId) return;
    const codeHash = quickHash(getCode());
    const isIdentical = codeHash === lastRunHashRef.current;
    if (isIdentical) {
      identicalStreakRef.current += 1;
    } else {
      identicalStreakRef.current = 1;
    }
    lastRunHashRef.current = codeHash;

    bufferRef.current.push({
      ts: Date.now(),
      kind: "run",
      meta: { codeHash, passed, isIdentical },
    });

    if (passed) {
      bufferRef.current.push({ ts: Date.now(), kind: "success" });
    } else if (errorMessage) {
      bufferRef.current.push({
        ts: Date.now(),
        kind: "error",
        meta: { message: errorMessage },
      });
      errorMessagesRef.current.add(errorMessage.slice(0, 200));
    }
  }, [sessionId, getCode]);

  const recordEdit = useCallback((delta: number, hasComment: boolean, hasTodo: boolean) => {
    if (!sessionId) return;
    const now = Date.now();
    bufferRef.current.push({
      ts: now,
      kind: "edit",
      meta: { delta, hasComment, hasTodo },
    });
    if (hasComment) {
      bufferRef.current.push({ ts: now, kind: "comment" });
    }
    if (hasTodo) {
      bufferRef.current.push({ ts: now, kind: "todo" });
    }
    lastEditTsRef.current = now;
  }, [sessionId]);

  // Compute derived features from the rolling buffer.
  const computeSnapshot = useCallback((): LiveSignalsSnapshot => {
    const now = Date.now();
    const cutoff = now - WINDOW_MS;
    // Trim the buffer.
    bufferRef.current = bufferRef.current.filter((e) => e.ts >= cutoff);
    const events = bufferRef.current;

    // ----- Typing features -----
    const keydowns = events.filter((e) => e.kind === "keydown");
    const keystrokeCount = keydowns.length;
    let deletions = 0;
    let insertions = 0;
    const keydownTs = keydowns.map((e) => e.ts);
    // Burst detection: contiguous keystrokes separated by < PAUSE_BOUNDARY_MS.
    let bursts = 0;
    let inBurst = false;
    let ikiSum = 0;
    let ikiCount = 0;
    for (let i = 0; i < keydowns.length; i++) {
      const k = keydowns[i];
      if (k.meta?.isDeletion) deletions += 1;
      if (k.meta?.isCharInsertion) insertions += 1;
      if (i === 0) {
        bursts = 1;
        inBurst = true;
      } else {
        const gap = k.ts - keydowns[i - 1].ts;
        if (gap > PAUSE_BOUNDARY_MS) {
          bursts += 1;
          inBurst = false;
        } else {
          ikiSum += gap;
          ikiCount += 1;
        }
      }
    }
    if (keystrokeCount === 0) bursts = 0;
    const deletionRatio = insertions > 0 ? deletions / insertions : 0;

    // ----- Paste features -----
    const pastes = events.filter((e) => e.kind === "paste");
    const pasteCount = pastes.length;
    const pasteCharCount = pastes.reduce(
      (acc, p) => acc + ((p.meta?.charCount as number) ?? 0),
      0,
    );

    // ----- Pause features -----
    // Walk through all events in window, find gaps > PAUSE_BOUNDARY_MS.
    const allTs = events.map((e) => e.ts).sort((a, b) => a - b);
    let pauseCount = 0;
    let longestPause = 0;
    let preEditPause = 0;
    let postEditPause = 0;
    if (allTs.length > 1) {
      for (let i = 1; i < allTs.length; i++) {
        const gap = allTs[i] - allTs[i - 1];
        if (gap > PAUSE_BOUNDARY_MS) {
          pauseCount += 1;
          if (gap > longestPause) longestPause = gap;
        }
      }
    }
    // Pre-edit pause: gap before the last edit event
    const lastEditIdx = events
      .map((e) => e.kind)
      .lastIndexOf("edit");
    if (lastEditIdx > 0) {
      const prevTs = events[lastEditIdx - 1]?.ts ?? 0;
      preEditPause = Math.max(0, (events[lastEditIdx].ts - prevTs) / 1000);
    } else if (lastEditIdx === -1) {
      // No edit in window - check pause since last event before window cutoff
      const lastEventTs = allTs[allTs.length - 1] ?? now;
      preEditPause = (now - lastEventTs) / 1000;
    }
    // Post-edit pause: time since last edit until now
    if (lastEditTsRef.current > 0) {
      postEditPause = (now - lastEditTsRef.current) / 1000;
    }

    // ----- Cursor / selection / scroll -----
    const cursorMoveCount = events.filter((e) => e.kind === "cursor").length;
    const selectionCount = events.filter((e) => e.kind === "selection").length;
    const scrollEventCount = events.filter((e) => e.kind === "scroll").length;

    // ----- Edit distance / comment / todo -----
    const edits = events.filter((e) => e.kind === "edit");
    const editDistance = edits.reduce(
      (acc, e) => acc + Math.abs((e.meta?.delta as number) ?? 0),
      0,
    );
    const commentToggled = events.some((e) => e.kind === "comment");
    const todoInserted = events.some((e) => e.kind === "todo");

    // ----- Run / error features -----
    const runs = events.filter((e) => e.kind === "run");
    const runCount = runs.length;
    const lastRun = runs[runs.length - 1];
    const lastRunIdentical = Boolean(lastRun?.meta?.isIdentical);
    const errorCount = events.filter((e) => e.kind === "error").length;
    const testSuccessCount = events.filter((e) => e.kind === "success").length;

    return {
      window_s: WINDOW_MS / 1000,
      keystroke_count: keystrokeCount,
      burst_count: bursts,
      avg_inter_key_interval_ms: ikiCount > 0 ? ikiSum / ikiCount : 0,
      deletion_count: deletions,
      insertion_count: insertions,
      deletion_ratio: Math.min(1, deletionRatio),
      paste_count: pasteCount,
      paste_char_count: pasteCharCount,
      pause_count: pauseCount,
      longest_pause_s: longestPause / 1000,
      pre_edit_pause_s: preEditPause,
      post_edit_pause_s: postEditPause,
      cursor_move_count: cursorMoveCount,
      selection_count: selectionCount,
      scroll_event_count: scrollEventCount,
      edit_distance: editDistance,
      comment_toggled: commentToggled,
      todo_inserted: todoInserted,
      run_count: runCount,
      last_run_identical: lastRunIdentical,
      identical_run_streak: identicalStreakRef.current,
      error_count: errorCount,
      test_success_count: testSuccessCount,
      unique_error_messages: errorMessagesRef.current.size,
      session_active_s: (now - sessionStartRef.current) / 1000,
      last_run_passed: Boolean(lastRun?.meta?.passed),
    };
  }, []);

  // Push loop: every 2s, compute + push to backend.
  useEffect(() => {
    if (sessionId == null) {
      setIsCollecting(false);
      return;
    }

    const interval = setInterval(async () => {
      if (sessionId == null) return;
      const snapshot = computeSnapshot();
      try {
        const result = await api.pushLiveSignals(sessionId, snapshot);
        lastMicroStateRef.current = result;
        setLastState(result);
        onMicroState?.(result);
      } catch (err) {
        // Network errors during polling should not crash the workspace.
        console.error("Signal push failed:", err);
      }
    }, PUSH_INTERVAL_MS);

    return () => clearInterval(interval);
  }, [sessionId, computeSnapshot, onMicroState]);

  return {
    isCollecting,
    lastState,
    lastMicroState: lastMicroStateRef,
    // Public recording API
    recordKeydown,
    recordCursor,
    recordSelection,
    recordScroll,
    recordPaste,
    recordRun,
    recordEdit,
  };
}
