"use client";

import { useEffect, useMemo, useRef, useState } from "react";

interface Props {
  value: string;
  onChange: (value: string) => void;
  onCursorLineChange?: (line: number) => void;
  placeholder?: string;
  minHeight?: number;
  /** Called when a keydown happens inside the editor (for the signal collector). */
  onKeyDown?: (key: string) => void;
  /** Called when cursor moves inside the editor. */
  onCursorMove?: () => void;
  /** Called when the user selects text inside the editor. */
  onSelect?: () => void;
  /** Called with the currently-selected text (empty string if no selection). */
  onSelectText?: (text: string) => void;
  /** Called when the user pastes text into the editor. */
  onPaste?: (charCount: number) => void;
  /** Called when an edit is made (delta in chars, hasComment, hasTodo). */
  onEdit?: (delta: number, hasComment: boolean, hasTodo: boolean) => void;
}

/**
 * A lightweight code editor built on a textarea + line numbers + a
 * syntax-highlighted backdrop. We avoid pulling in Monaco/CodeMirror to keep
 * the bundle small and the UI consistent with the rest of the app.
 *
 * The textarea is transparent and overlaid on top of a <pre> that renders
 * the same text with simple Python syntax highlighting. The two are kept in
 * perfect sync by sharing the same scroll position and font metrics.
 */
export function CodeEditor({
  value,
  onChange,
  onCursorLineChange,
  onKeyDown,
  onCursorMove,
  onSelect,
  onSelectText,
  onPaste,
  onEdit,
  placeholder = "Write your solution here...",
  minHeight = 420,
}: Props) {
  const taRef = useRef<HTMLTextAreaElement>(null);
  const preRef = useRef<HTMLPreElement>(null);
  const lineNoRef = useRef<HTMLDivElement>(null);
  const prevValueRef = useRef<string>(value);
  const [cursorLine, setCursorLine] = useState(1);

  const lines = useMemo(() => value.split("\n"), [value]);
  const lineCount = Math.max(lines.length, 1);

  // Keep scroll positions in sync between textarea, pre, and line numbers.
  const handleScroll = () => {
    const ta = taRef.current;
    if (!ta) return;
    if (preRef.current) {
      preRef.current.scrollTop = ta.scrollTop;
      preRef.current.scrollLeft = ta.scrollLeft;
    }
    if (lineNoRef.current) {
      lineNoRef.current.scrollTop = ta.scrollTop;
    }
  };

  // Detect the current cursor line and notify the parent.
  const updateCursorLine = () => {
    const ta = taRef.current;
    if (!ta) return;
    const pos = ta.selectionStart;
    const line = (value.substring(0, pos).match(/\n/g)?.length ?? 0) + 1;
    if (line !== cursorLine) {
      setCursorLine(line);
      onCursorLineChange?.(line);
    }
  };

  // Pressing Tab should insert 4 spaces, not switch focus.
  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    // Notify the signal collector first (so it sees every keystroke).
    onKeyDown?.(e.key);

    if (e.key === "Tab") {
      e.preventDefault();
      const ta = e.currentTarget;
      const start = ta.selectionStart;
      const end = ta.selectionEnd;
      const newValue = value.substring(0, start) + "    " + value.substring(end);
      onChange(newValue);
      requestAnimationFrame(() => {
        ta.selectionStart = ta.selectionEnd = start + 4;
      });
    } else if (e.key === "Enter" && !e.shiftKey) {
      // Auto-indent: copy the leading whitespace of the current line.
      const ta = e.currentTarget;
      const start = ta.selectionStart;
      const lineStart = value.lastIndexOf("\n", start - 1) + 1;
      const lineText = value.substring(lineStart, start);
      const indent = lineText.match(/^\s*/)?.[0] ?? "";
      // If the line ends with ':' add an extra indent.
      const extra = /:\s*$/.test(value.substring(lineStart, start)) ? "    " : "";
      if (indent || extra) {
        e.preventDefault();
        const insert = "\n" + indent + extra;
        const newValue = value.substring(0, start) + insert + value.substring(ta.selectionEnd);
        onChange(newValue);
        requestAnimationFrame(() => {
          ta.selectionStart = ta.selectionEnd = start + insert.length;
        });
      }
    }
    updateCursorLine();
  };

  // Detect cursor / selection changes (driven by arrow keys, clicks, drag-select).
  const handleSelect = () => {
    const ta = taRef.current;
    if (!ta) return;
    if (ta.selectionStart !== ta.selectionEnd) {
      // User has highlighted some text - this is a selection event.
      const selected = value.substring(ta.selectionStart, ta.selectionEnd);
      onSelect?.();
      onSelectText?.(selected);
    } else {
      // Bare cursor reposition.
      onCursorMove?.();
      onSelectText?.("");
    }
    updateCursorLine();
  };

  // Detect paste events - we want the char count, not the content.
  const handlePaste = (e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const text = e.clipboardData?.getData("text") ?? "";
    onPaste?.(text.length);
  };

  // Detect edits and notify the signal collector with delta + comment/TODO flags.
  useEffect(() => {
    if (prevValueRef.current === value) return;
    const prev = prevValueRef.current;
    const next = value;
    const delta = next.length - prev.length;
    // Cheap comment / TODO detection: look at the new chars (heuristic).
    const addedChars = next.length > prev.length ? next.slice(prev.length) : "";
    const hasComment = /#/.test(addedChars);
    const hasTodo = /\b(TODO|FIXME|XXX|HACK)\b/i.test(addedChars);
    if (delta !== 0 || hasComment || hasTodo) {
      onEdit?.(delta, hasComment, hasTodo);
    }
    prevValueRef.current = next;
  }, [value, onEdit]);

  // Notify parent whenever the value changes.
  useEffect(() => {
    onCursorLineChange?.(cursorLine);
  }, [cursorLine, onCursorLineChange]);

  return (
    <div
      className="relative w-full bg-card border border-border/60 rounded-lg overflow-hidden code-editor"
      style={{ minHeight }}
    >
      <div className="flex h-full">
        {/* Line numbers */}
        <div
          ref={lineNoRef}
          className="select-none text-right py-3 px-3 text-muted-foreground/60 bg-muted/30 border-r border-border/40 overflow-hidden"
          style={{ minWidth: "3.5rem", maxHeight: minHeight }}
          aria-hidden="true"
        >
          {Array.from({ length: lineCount }, (_, i) => (
            <div key={i} className="leading-[1.6]">
              {i + 1}
            </div>
          ))}
        </div>

        {/* Code area */}
        <div className="relative flex-1 overflow-hidden" style={{ maxHeight: minHeight }}>
          {/* Syntax-highlighted backdrop */}
          <pre
            ref={preRef}
            aria-hidden="true"
            className="absolute inset-0 m-0 p-3 overflow-auto pointer-events-none whitespace-pre"
            style={{
              fontFamily: "inherit",
              whiteSpace: "pre-wrap",
              wordBreak: "break-word",
            }}
          >
            <code
              dangerouslySetInnerHTML={{ __html: highlight(value || placeholder) }}
              style={{ color: value ? "var(--foreground)" : "var(--muted-foreground)" }}
            />
          </pre>

          {/* Transparent textarea on top */}
          <textarea
            ref={taRef}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onScroll={handleScroll}
            onKeyDown={handleKeyDown}
            onKeyUp={updateCursorLine}
            onClick={updateCursorLine}
            onSelect={handleSelect}
            onPaste={handlePaste}
            spellCheck={false}
            autoCapitalize="off"
            autoCorrect="off"
            placeholder=""
            className="absolute inset-0 w-full h-full p-3 bg-transparent outline-none resize-none overflow-auto"
            style={{
              fontFamily: "inherit",
              color: "transparent",
              caretColor: "var(--primary)",
              whiteSpace: "pre-wrap",
              wordBreak: "break-word",
            }}
            aria-label="Code editor"
          />
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Minimal Python syntax highlighter.
// Returns HTML with <span> elements for keywords, strings, comments, numbers.
// Escapes HTML special chars first to avoid injection.
// ---------------------------------------------------------------------------
const PYTHON_KEYWORDS = new Set([
  "def", "class", "if", "else", "elif", "while", "for", "in", "return", "import",
  "from", "as", "with", "try", "except", "finally", "raise", "yield", "lambda",
  "not", "and", "or", "is", "None", "True", "False", "pass", "break", "continue",
  "global", "nonlocal", "assert", "del", "async", "await",
]);

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function highlight(code: string): string {
  // Tokenize via a single regex that captures: comments, strings, numbers, identifiers, and "other".
  // Order matters: comments and strings first because they can contain anything.
  const pattern =
    /(#.*$)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(\b\d+(?:\.\d+)?\b)|(\b[A-Za-z_]\w*\b)|([^A-Za-z_0-9\s]+)|(\s+)/gm;

  let out = "";
  let m: RegExpExecArray | null;
  while ((m = pattern.exec(code)) !== null) {
    const [full, comment, str, num, ident, other, ws] = m;
    if (comment) {
      out += `<span style="color: oklch(0.55 0.015 240); font-style: italic;">${escapeHtml(comment)}</span>`;
    } else if (str) {
      out += `<span style="color: oklch(0.55 0.16 290);">${escapeHtml(str)}</span>`;
    } else if (num) {
      out += `<span style="color: oklch(0.72 0.13 75);">${escapeHtml(num)}</span>`;
    } else if (ident) {
      if (PYTHON_KEYWORDS.has(ident)) {
        out += `<span style="color: oklch(0.55 0.11 178); font-weight: 500;">${escapeHtml(ident)}</span>`;
      } else {
        out += escapeHtml(ident);
      }
    } else if (other) {
      out += `<span style="color: oklch(0.45 0.015 240);">${escapeHtml(other)}</span>`;
    } else if (ws) {
      out += escapeHtml(ws);
    } else {
      out += escapeHtml(full);
    }
  }
  return out;
}
