# Feature Backlog

Last updated: 2026-05-23

## Priority 1 — High (do next)
- [ ] **Language aliases in detection** — "golang"→go, "py"→python, "js"→javascript, "ts"→typescript, "c#"→csharp, "c++"→cpp in `detectLanguage`
- [ ] **Copy-to-clipboard** — button on output panel; users must manually select all in a read-only editor today
- [ ] **Cancel generation** — abort button while agent is running; input is locked for up to 3 passes with no escape

## Priority 2 — Medium
- [ ] **Clear source button (×)** — small button in source editor toolbar to wipe source code
- [ ] **Clear prompt bar** — × button inside the prompt input to clear text
- [ ] **Swap languages (⇄)** — button between the two selectors to swap source and target in one click
- [ ] **Show agent review issues** — surface the `issues` array from `useGeneration` below the source editor so users see what the reviewer flagged across passes
- [ ] **Silent blank recovery** — after rapid language switches abort multiple requests, show "Translation failed — retry" instead of blank output with no indicator

## Priority 3 — UI / Layout
- [ ] **Max-width container** — app currently spreads to full viewport width; needs a max-width (~1400px) with padding
- [ ] **Resizable split pane** — fixed 50/50 split; users may want to see more source or output
- [ ] **Light/dark theme toggle** — currently hardcoded to `oneDark`
- [ ] **Accessibility: label pairing** — `<select>` elements have no `id`; `<label>` text has no `for` — screen readers can't associate them
- [ ] **Tooltip on progress labels** — "Reviewing… (pass 1/3)" needs a tooltip explaining the multi-pass review cycle

## Priority 4 — Features
- [ ] **Auto-detect pasted code language** — on paste into source editor, detect language (shebangs, keywords) and suggest updating the source selector
- [ ] **Translation cache** — vector similarity cache using ChromaDB (local) or Pinecone (cloud, used in DataCamp course); keyed on (source_lang, target_lang, embedding); `isCached` badge in UI already wired, just needs backend
- [ ] **Download translated file** — "Download .ts" / "Download .java" button with correct extension
- [ ] **Keyboard shortcut: swap languages** — Cmd+Shift+S or similar
- [ ] **Scroll sync** — output editor scrolls to match source cursor position while streaming
- [ ] **Prompt bar → Chat panel** — discussed 2026-05-23; see §Chat Panel below

## Priority 5 — Last Fallback
- [ ] **Markdown fence stripping** — `/translate` stream sometimes returns ` ```lang ` / ` ``` ` despite system prompt; strip in backend stream or post-process in `useTranslation`. Lower priority because stronger prompting + temperature=0 already reduces it; stripping is a safety net.

---

## Discussion: Prompt Bar → Chat Panel

**Current state:** Single stateless text input. Each Generate call is independent — no memory of previous prompts.

**What a chat panel would enable:**
- Follow-up refinements: "now add error handling", "make the sort stable", "rename variables to camelCase"
- Conversational context: user could paste the generated code and ask "why does this use a closure here?"
- Multi-turn generation: generate → review output → ask for modification → regenerate

**Trade-offs to consider:**

| | Prompt Bar (current) | Chat Panel |
|---|---|---|
| Complexity | Simple, stateless | Needs conversation history on backend |
| Mental model | "Generate tool" | "AI pair programmer" |
| Scope creep risk | Low | High — feature surface grows fast |
| Translation flow | Orthogonal (auto-fires on edit) | Stays separate? Or merges? |
| Backend changes | None | Thread/session management, history in prompts |

**Open questions to decide:**
1. Does the chat replace the prompt bar or sit beside it?
2. Does the translation panel remain auto-firing, or does it also become chat-driven?
3. Is conversation history per-tab/session only, or persisted?
4. Which model handles multi-turn? (Ollama local has no native chat history — need to prepend history manually)

**Recommendation (to discuss):** Keep the prompt bar for generation; add a collapsible "Refine" panel below the source editor for follow-up messages. This avoids merging two different workflows (generate-from-scratch vs translate-and-refine) into one UI surface.

---

## Discussion: Translation Cache

**Options:**
- **ChromaDB** — local, no API key, Docker or pip install, good for dev; stores embeddings + metadata
- **Pinecone** — cloud, requires account, scales better, used in DataCamp course so team is familiar

**Approach:** embed the source code (not the prompt), key on `(source_lang, target_lang, embedding)`, use cosine similarity threshold ~0.97 to consider a hit (code is precise — set threshold high to avoid wrong cache hits).

**What the backend needs:**
1. Embedding model (can use Ollama's `nomic-embed-text` — already running locally)
2. Vector store client (ChromaDB or Pinecone)
3. On `/translate`: embed → query → if hit above threshold, return cached; else translate → store

**The `isCached` badge in `useTranslation` is already wired** — just needs the backend to emit `{"cached": true}` in the SSE stream.
