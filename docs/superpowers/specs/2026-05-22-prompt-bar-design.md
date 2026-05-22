# Prompt Bar — Code Generation Feature Spec

## Overview

A full-width prompt bar sits above the editors. The user types a natural language code request (e.g. "write fibonacci in Java"), the app detects the language via client-side regex, and the button label updates to "Generate in Java →". Clicking generates code that streams into the left editor; once generation completes, the existing translation pipeline runs automatically to populate the right editor.

---

## Data Flow

```
User types prompt
       ↓
PromptBar scans prompt against known language list (case-insensitive regex)
       ↓
Button label: "Generate in Java →"  (falls back to current source selector)
       ↓
User clicks button (this IS the language confirmation)
       ↓
App sets sourceLang = detectedLang (if any), sets isGenerating = true
       ↓
useGeneration calls POST /api/generate { prompt, source_lang }
       ↓
Backend streams code tokens → useGeneration appends to sourceCode state
(left editor fills progressively)
       ↓
done=true → isGenerating = false
       ↓
useTranslation sees new sourceCode + isGenerating=false
→ debounce fires → POST /api/translate → right editor fills
(translation cache lookup runs as normal)
```

---

## Backend

### POST /generate

**Request:**
```json
{ "prompt": "write fibonacci in Java", "source_lang": "java" }
```

**Validation:**
- `prompt` must not be empty (400 if blank/whitespace)
- `source_lang` must have min_length=1

**System prompt:**
```
You are an expert programmer. Output ONLY the code with no explanation,
no markdown fences, no commentary. Write clean, idiomatic code in the
target language.
```

**User prompt constructed as:**
```
Write {source_lang} code for the following: {prompt}
```

**Response:** SSE stream, same format as `/translate`:
```
data: {"response": "public ", "done": false}
data: {"response": "class Fibonacci...", "done": false}
data: {"response": "", "done": true, "eval_count": 42, ...}
```

**Error response (Ollama unavailable):**
```
data: {"error": "connection refused"}
```

---

## Frontend

### Language Detection

Utility function `detectLanguage(prompt: string, languages: string[]): string | null`

- Iterates the existing language list from `LanguageSelector`
- Returns the first match of `new RegExp(`\\b${lang}\\b`, 'i').test(prompt)`
- Returns `null` if no match

### PromptBar Component

**Props:**
```typescript
interface PromptBarProps {
  prompt: string;
  onPromptChange: (value: string) => void;
  sourceLang: string;
  isGenerating: boolean;
  onGenerate: (detectedLang: string | null) => void;
}
```

**Behavior:**
- Detects language from `prompt` on every keystroke, passes to button label
- Button label: `Generate in ${detectedLang ?? sourceLang} →`
- Button disabled when `prompt.trim()` is empty or `isGenerating` is true
- Button shows spinner when `isGenerating` is true
- Enter key (without Shift) submits — same disabled conditions as the button (no-op when prompt empty or isGenerating)
- Error string displayed inline below the input when present

**Layout:** Full-width bar between header and editors. Input takes remaining width, button is fixed-width on the right.

### useGeneration Hook

```typescript
function useGeneration(): {
  generate: (prompt: string, sourceLang: string) => void;
  output: string;
  isGenerating: boolean;
  error: string | null;
  reset: () => void;
}
```

**Behavior:**
- `generate()` aborts any in-flight request before starting a new one
- Streams SSE tokens, appending each `data.response` to `output`
- Sets `isGenerating = false` on `done=true` or on error
- `reset()` clears `output` and `error` (called by App when prompt changes)

### useTranslation Hook — Change

Add `isGenerating: boolean` parameter. When `true`, skip the fetch entirely (do not abort existing stream, just skip initiating a new one).

```typescript
function useTranslation(
  code: string,
  sourceLang: string,
  targetLang: string,
  isGenerating: boolean   // NEW
): { output: string; isLoading: boolean; error: string | null; isCached: boolean }
```

### App.tsx Wiring

```
sourceCode state  ←  useGeneration.output (set during streaming)
sourceLang state  ←  set to detectedLang on Generate click (if detected)
isGenerating      →  passed to useTranslation to gate translation
isGenerating      →  passed to PromptBar for button state
```

When `useGeneration` completes (`isGenerating` flips to `false`), `useTranslation`'s existing debounce fires naturally with the complete generated code.

---

## Error Handling

| Scenario | Behaviour |
|----------|-----------|
| Empty prompt | Generate button disabled — no request sent |
| Ollama unavailable | `error` from `useGeneration` shown inline below prompt input; `isGenerating` resets to `false` |
| Generate while translating | Translation's `AbortController` cancels the in-flight translate fetch; generation takes over |
| Generate while generating | Button disabled during generation — second click is a no-op |
| No language detected | Button label falls back to current source selector |
| Language detected, user disagrees | User adjusts source dropdown before clicking Generate; dropdown value is used as fallback |

---

## Files

| File | Action |
|------|--------|
| `backend/main.py` | Add `POST /generate` endpoint |
| `backend/tests/test_main.py` | Add tests for `/generate` |
| `frontend/src/components/PromptBar.tsx` | Create |
| `frontend/src/components/PromptBar.test.tsx` | Create |
| `frontend/src/hooks/useGeneration.ts` | Create |
| `frontend/src/hooks/useGeneration.test.ts` | Create |
| `frontend/src/hooks/useTranslation.ts` | Add `isGenerating` param |
| `frontend/src/hooks/useTranslation.test.ts` | Add test for `isGenerating` gate |
| `frontend/src/utils/detectLanguage.ts` | Create |
| `frontend/src/utils/detectLanguage.test.ts` | Create |
| `frontend/src/App.tsx` | Wire PromptBar + useGeneration + isGenerating gate |

---

## Out of Scope

- UI visual redesign (separate plan)
- Multi-turn refinement ("make it recursive instead") — prompt bar is stateless per-generation
- Server-side language detection
- Generation history / undo
