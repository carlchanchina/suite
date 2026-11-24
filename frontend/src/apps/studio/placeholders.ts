/**
 * Client-side mirror of the backend placeholder extraction
 * (`suite.document_studio.api.extract_placeholders`, regex `\{\{\s*([^{}]+?)\s*\}\}`).
 *
 * Used to pre-fill mapping rows from a template's tokens without an extra
 * round-trip; the backend remains authoritative on save.
 */
const PLACEHOLDER_PATTERN = /\{\{\s*([^{}]+?)\s*\}\}/g

/** Mirrors `suite.document_studio.pattern.BLOCK_REF_PATTERN` on the client. */
const BLOCK_REF_PATTERN = /\{\{\s*block:([A-Za-z0-9_.\-]+)\s*\}\}/g

/** Sorted, unique `{{ token }}` names found in the given template content. */
export function extractPlaceholderNames(content: string | null | undefined): string[] {
  if (!content) return []
  const tokens = new Set<string>()
  for (const match of String(content).matchAll(PLACEHOLDER_PATTERN)) {
    tokens.add(match[1].trim())
  }
  return [...tokens].sort()
}

/** Sorted, unique block keys referenced as `{{block:key}}` in the body. */
export function extractBlockRefs(content: string | null | undefined): string[] {
  if (!content) return []
  const keys = new Set<string>()
  for (const match of String(content).matchAll(BLOCK_REF_PATTERN)) {
    keys.add(match[1].trim())
  }
  return [...keys].sort()
}

/** `{{ token }}` names in the body that are not block references. */
export function extractPlainPlaceholders(content: string | null | undefined): string[] {
  return extractPlaceholderNames(content).filter(
    (token) => !token.trim().toLowerCase().startsWith('block:'),
  )
}
