# Programming Language Translator

## Vision
Build a web-based IDE for translating code between programming languages—like Google Translate but for code. Developers select a source and target language, write code in one side, and see real-time translations on the other.

## Core Features
1. **Language Selection**
   - Dropdown to select source language (e.g., Java, Python, Go, TypeScript, Rust)
   - Dropdown to select target language (independent of source)

2. **Side-by-Side Editor Layout**
   - Left panel: source code input (editable)
   - Right panel: translated code output (read-only, LLM-generated)
   - Both panels syntax-highlighted for their respective languages

3. **Local LLM/SLM Translation**
   - Use local LLMs/SLMs running via Ollama or similar (llama.cpp, vLLM, etc.)
   - Can use multiple specialized SLMs if beneficial (e.g., one tuned for code quality)
   - Translate code from source to target language when user stops typing (debounced)
   - Preserve logic, idioms, and best practices for the target language
   - Handle edge cases gracefully (partial code, imports, etc.)
   - Model recommendations: CodeLlama, Mistral, DeepSeek-Coder, or fine-tuned variants

4. **User Experience**
   - Clean, minimal interface with language selectors at the top
   - Real-time translation feedback
   - Loading state while generating translation
   - Error handling for invalid code or API failures

## Technical Stack
- Frontend: React + TypeScript (or vanilla HTML/CSS/JS)
- Syntax highlighting: Prism.js or similar
- Backend: Node.js/Python server to manage local LLM calls
- Local LLM Runtime: Ollama, llama.cpp, or vLLM
- Deployment: Self-hosted (requires local compute or accessible LLM endpoint)

## Success Criteria
- User can select two languages and see code translated instantly
- Translations are idiomatic and compilable (when possible)
- Interface is intuitive and responsive
