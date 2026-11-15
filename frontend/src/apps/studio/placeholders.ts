/**
 * Client-side mirror of the backend placeholder extraction
 * (`suite.document_studio.api.extract_placeholders`, regex `\{\{\s*([^{}]+?)\s*\}\}`).
 *
 * Used to pre-fill mapping rows from a template's tokens without an extra
 * round-trip; the backend remains authoritative on save.
 */
const PLACEHOLDER_PATTERN = /\{\{\s*([^{}]+?)\s*\}\}/g

/** Sorted, unique `{{ token }}` names found in the given template content. */
export function extractPlaceholderNames(content: string | null | undefined): string[] {
  if (!content) return []
  const tokens = new Set<string>()
  for (const match of String(content).matchAll(PLACEHOLDER_PATTERN)) {
    tokens.add(match[1].trim())
  }
  return [...tokens].sort()
}
