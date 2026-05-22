import { LANGUAGES } from "../types";

function escapeRegex(str: string): string {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function buildPattern(label: string): RegExp {
  const escaped = escapeRegex(label);
  // Labels ending in non-word chars (C++, C#) don't get a trailing \b
  const trailingBoundary = /\w$/.test(label) ? "\\b" : "";
  return new RegExp(`\\b${escaped}${trailingBoundary}`, "i");
}

export function detectLanguage(prompt: string): string | null {
  for (const lang of LANGUAGES) {
    if (buildPattern(lang.label).test(prompt)) {
      return lang.id;
    }
  }
  return null;
}
