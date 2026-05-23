# UI Redesign — Panel Headers & Visual Polish

**Date:** 2026-05-23  
**Status:** Approved

## Problem

The current UI has four concrete problems:

1. Language selectors live in the header, visually disconnected from the editor panels they control.
2. No "Source" / "Output" labels on editor panels — users have to infer which side is which.
3. Status badges ("Translating…", "Cached", "Error") float as absolute-positioned overlays on top of code.
4. Empty editors show only a line-number "1" — barren and gives no visual hint of what to do.

Additionally there is no Copy button on the output panel, and the header carries redundant FROM/TO labels that will be replaced by panel labels.

## Design Decisions

### Layout: Panel Headers (Option A)

Each editor panel gets a thin header bar. The two panels are inset 24px from the app edges, matching the prompt bar's `padding: 0 24px` so all content columns align vertically. The app background (#1a1a2e) is visible in the 24px margins and in a 16px gap below the editors.

**Source panel header** (left side):
- "SOURCE" label (left)
- Language selector dropdown (right)

**Output panel header** (right side):
- "OUTPUT" label + inline status badge (left side of header)
- Language selector dropdown + Copy button (right side of header)

The main header row is simplified: title only on the left, keyboard shortcut hint (`Enter to generate`) on the right. The FROM → TO arrow and labels are removed — direction is now communicated by the Source / Output panel labels.

### Empty State: Ghost Skeleton Lines

When an editor panel contains no code, faint skeleton bars fill the code area to suggest that content will appear there. These replace the current blank editor with a lone "1" line number. The skeleton lines are purely decorative — the real CodeMirror editor is still mounted and receives focus normally.

Two animation states:
- **Static (empty, no activity):** low opacity (~0.4), no animation.
- **Shimmer (output panel while translating):** same bars pulse with a CSS `opacity` keyframe animation (1.8s ease-in-out infinite) to indicate work in progress.

### Status Badge Placement: Inline in Panel Header

"Translating…", "Cached", and error messages move from a floating absolute-positioned pill into the Output panel header, displayed inline between the "OUTPUT" label and the language selector. The badge includes a small colored dot for quick scanning:

- Translating: blue dot + "Translating…" (subtle pulse animation)
- Cached: green dot + "Cached"  
- Error: red dot + truncated error message

Because the badge is in the header, it never obscures code.

### Copy Button

A "Copy" button is added to the right side of the Output panel header, next to the language selector. It copies the current output editor content to the clipboard. It is always visible. When `value` is empty it renders with `opacity: 0.4` and `cursor: not-allowed` (same pattern as the disabled generate button). When `value` is non-empty it is fully interactive and copies via `navigator.clipboard.writeText`.

## Component Changes

### `App.css`

- Remove `.arrow` and FROM/TO label styles from header
- Add `.editor-panel-header` styles: thin bar, flex row, background `#131c32`, border-bottom
- Add `.panel-label` styles: small uppercase muted label
- Add `.status-badge` styles: inline pill variants (loading/cached/error) with colored dot
- Add `.copy-btn` styles: subtle border button in panel header
- Add `.ghost-skeleton` and `.ghost-line` styles: faint bars for empty state
- Update `.editors` to add `padding: 0 24px 16px` (matching prompt bar's 24px horizontal padding)
- Update `.editor-panel`: source panel gets `border-left` and `border-right`; output panel gets `border-right` only (the shared divider is the source panel's `border-right` touching the output panel's left edge — no gap between panels)

### `App.tsx`

- Remove `<LanguageSelector>` components and arrow from `<header>`
- Simplify header to title + shortcut hint
- Pass `sourceLang`/`setSourceLang` and `targetLang`/`setTargetLang` into the editor panel headers
- Move `isLoading`, `isCached`, `error`/`genError` status rendering into the output panel header
- Add copy-to-clipboard handler wired to the output panel Copy button

### New component: `EditorPanel.tsx`

Extract the panel header + editor area into a reusable `EditorPanel` component to keep `App.tsx` clean. Props:

```ts
interface EditorPanelProps {
  role: 'source' | 'output';
  language: string;
  onLanguageChange?: (lang: string) => void;
  value: string;
  onChange: (value: string) => void;
  readOnly?: boolean;
  status?: 'loading' | 'cached' | 'error' | null;
  statusMessage?: string;
  onClear?: () => void;    // source panel clear button
  onCopy?: () => void;     // output panel copy button
}
```

The ghost skeleton is rendered inside `EditorPanel` when `value` is empty.

## What Does Not Change

- `PromptBar.tsx` — no changes; prompt bar layout, logic, and styling stay as-is
- `useTranslation` / `useGeneration` hooks — no changes
- Backend — no changes
- CodeMirror configuration — no changes; the real editor is always mounted, skeleton is a sibling element shown/hidden via CSS

## States

| State | Source panel | Output panel header | Output code area |
|---|---|---|---|
| Empty | Ghost skeleton | "OUTPUT" label only | Ghost skeleton |
| Generating | Real code (streaming) | "Translating…" (blue, pulse) | Ghost skeleton (shimmer) |
| Done | Real code | "Cached" (green) if `isCached`, nothing if fresh translation | Real code |
| Error | Real code | Error message (red) | Previous output or empty |
