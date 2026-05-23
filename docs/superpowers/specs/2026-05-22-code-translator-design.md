# Code Translator — Design Spec

**Date:** 2026-05-22

## Overview

A web-based code translation tool. User selects source and target languages, writes code in the left editor, and sees a real-time LLM-generated translation in the right editor. All translation runs locally via Ollama.

## Architecture

**Frontend:** React + TypeScript, Vite, CodeMirror 6 for editors
**Backend:** FastAPI (Python), calls Ollama HTTP API, streams response back to client
**LLM Runtime:** Ollama (`hf.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF:latest`)

```
Browser (React SPA)
  └─ POST /translate (SSE streaming)
       └─ FastAPI server (port 8000)
            └─ POST http://localhost:11434/api/generate
```

Frontend served by Vite dev server (port 5173) in development; in production, FastAPI serves the built static files.

## Project Structure

```
pl-translator/
├── backend/
│   ├── main.py          # FastAPI app, /translate endpoint
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── components/
│   │   │   ├── LanguageSelector.tsx
│   │   │   └── CodeEditor.tsx
│   │   ├── hooks/
│   │   │   └── useTranslation.ts
│   │   └── types.ts
│   ├── vite.config.ts   # proxy /api → localhost:8000
│   └── package.json
└── README.md
```

## Components

### LanguageSelector
Dropdown populated from a shared `LANGUAGES` constant. Used twice (source, target). Emits `onChange(language: string)`.

### CodeEditor
Wraps CodeMirror 6 with dynamic language extension. Props: `value`, `onChange`, `language`, `readOnly`. Uses `@codemirror/lang-*` packages for syntax highlighting.

### useTranslation hook
- Debounces source code changes (800ms)
- On trigger: POST to `/api/translate` with `{ source_lang, target_lang, code }`
- Reads SSE stream, appends tokens to output state
- Exposes: `{ output, isLoading, error }`

## Backend — `/translate` endpoint

```
POST /translate
Body: { source_lang: str, target_lang: str, code: str }
Response: text/event-stream (SSE)
```

Builds a system prompt instructing the model to translate the code idiomatically. Streams Ollama tokens directly back as SSE. Returns 400 for missing fields, 503 if Ollama is unreachable.

**Prompt template:**
```
You are an expert code translator. Translate the following {source_lang} code to {target_lang}.
Output ONLY the translated code with no explanation, no markdown fences, no commentary.
Preserve the logic, idioms, and best practices of {target_lang}.
```

## Supported Languages

Python, TypeScript, JavaScript, Java, Go, Rust, C++, C#, Ruby, Swift, Kotlin

## Error Handling

| Condition | Behavior |
|-----------|----------|
| Ollama not running | 503 from backend; frontend shows "Ollama unavailable" |
| Same source + target | Skip API call, show source code as-is |
| Empty input | Clear output, no API call |
| Streaming error mid-stream | Show partial result + error notice |
| Invalid body | 400 from backend |

## Key Decisions

- FastAPI chosen for streaming SSE support and Python ecosystem alignment with Ollama tooling
- CodeMirror 6 over Monaco: lighter bundle, better React integration
- Debounce at 800ms to avoid excessive API calls while typing
- No auth: local-only tool, no security boundary needed
- Vite proxy (`/api` → `localhost:8000`) avoids CORS in dev; FastAPI serves static files in prod
