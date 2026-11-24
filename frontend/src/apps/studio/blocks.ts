/**
 * Client model for `DS Template Block`, the child table behind Document Studio
 * content blocks.
 *
 * The block mix decides the generation mode (A fixed+fact, B +quote, C +ai),
 * and `{{block:key}}` in the template body — or in a base DOCX token — says
 * where each block lands. Nothing here is authoritative: the backend validates
 * the same payload again in `suite.document_studio.blocks.normalize_blocks`.
 */

export interface BlockRow {
  key: string
  block_type: string
  label: string
  content: string
  source_doctype: string
  source_field: string
  table_fields: string
  format: string
  permlevel: number
  ai_editable: number
  requires_review: number
  max_chars: number
}

export interface SourceField {
  fieldname: string
  label: string
  fieldtype: string
  permlevel: number
}

export interface BlockSourceChild {
  doctype: string
  parent_field?: string
  available: boolean
  error?: string
  fields: SourceField[]
}

export interface BlockSource {
  doctype: string
  available: boolean
  error?: string
  fields: SourceField[]
  children: BlockSourceChild[]
}

export interface BlockOptions {
  block_types: string[]
  formats: string[]
  sources: BlockSource[]
}

/** What each block type is for, shown in the editor so the choice is obvious. */
export const BLOCK_TYPE_HINTS: Record<string, string> = {
  fixed: 'Fixed text you write once; never taken from data or the model.',
  fact: 'A value read from a source document (customer, quotation, child rows).',
  quote: 'A passage quoted from an approved reference document.',
  ai: 'Drafted by the model from authorised fields; always needs human review.',
  review: 'An instruction for the reviewer. Never printed in the document.',
}

export function emptyBlock(key = ''): BlockRow {
  return {
    key,
    block_type: 'fixed',
    label: humanLabel(key),
    content: '',
    source_doctype: '',
    source_field: '',
    table_fields: '',
    format: 'text',
    permlevel: 0,
    ai_editable: 0,
    requires_review: 0,
    max_chars: 600,
  }
}

/** `customer_name` → `Customer name`, so a new block is readable by default. */
export function humanLabel(key: string): string {
  const text = String(key || '').replace(/[_.\-]+/g, ' ').trim()
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : ''
}

/** A stored child-table row may come back as string/1/true; normalise it. */
export function toBlockRow(raw: any): BlockRow {
  const base = emptyBlock()
  const row: BlockRow = { ...base }
  for (const field of Object.keys(base) as (keyof BlockRow)[]) {
    const value = raw?.[field]
    if (value === undefined || value === null) continue
    if (field === 'permlevel' || field === 'max_chars') {
      row[field] = Number(value) || (field === 'max_chars' ? 600 : 0)
    } else if (field === 'ai_editable' || field === 'requires_review') {
      row[field] = value ? 1 : 0
    } else {
      row[field] = String(value)
    }
  }
  if (!row.label) row.label = humanLabel(row.key)
  return row
}

function allFields(sources: BlockSource[] | undefined): {
  doctype: string
  field: string
}[] {
  const found: { doctype: string; field: string }[] = []
  for (const source of sources || []) {
    if (!source.available) continue
    for (const field of source.fields || []) {
      found.push({ doctype: source.doctype, field: field.fieldname })
    }
    for (const child of source.children || []) {
      if (!child.available || !child.parent_field) continue
      for (const field of child.fields || []) {
        found.push({ doctype: source.doctype, field: `${child.parent_field}.${field.fieldname}` })
      }
    }
  }
  return found
}

/**
 * Build a block for a key that the document asks for but no block answers.
 *
 * When the token happens to be a readable source field (`customer_name`,
 * `items.qty`, ...) the block is pre-bound as a fact block, because that is
 * almost always what the author meant. Otherwise it becomes fixed text: an
 * unbound block is safe, a wrongly bound one would print the wrong value.
 */
export function blockFromToken(key: string, options: BlockOptions | null): BlockRow {
  const row = emptyBlock(key)
  const name = String(key || '').trim()
  if (!name || !options) return row
  const matches = allFields(options.sources).filter(
    (candidate) => candidate.field === name || candidate.field.split('.').pop() === name,
  )
  const exact = matches.find((candidate) => candidate.field === name)
  const pick = exact || matches[0]
  if (!pick) return row
  row.block_type = 'fact'
  row.source_doctype = pick.doctype
  row.source_field = pick.field
  if (pick.field.includes('.')) row.format = guessFormat(name)
  return row
}

function guessFormat(token: string): string {
  if (/(^|_)(date|day)$/.test(token) || token.endsWith('_on')) return 'date'
  if (/(amount|total|qty|quantity|rate|price|count|days)$/.test(token)) return 'number'
  return 'text'
}

/** Tokens the document references that no block answers, in document order. */
export function tokensWithoutBlock(tokens: string[] | null | undefined, blocks: BlockRow[]): string[] {
  const keys = new Set(blocks.map((row) => row.key.trim().toLowerCase()))
  return [...new Set((tokens || []).map((token) => String(token).trim()))]
    .filter(Boolean)
    .filter((token) => !keys.has(token.toLowerCase()))
}

/** Rows shaped for `save_template`, which re-validates every field. */
export function blocksPayload(blocks: BlockRow[]): BlockRow[] {
  return blocks.map((row) => ({
    ...row,
    key: row.key.trim(),
    label: row.label.trim(),
    content: row.content,
    source_doctype: row.source_doctype ? row.source_doctype.trim() : '',
    source_field: row.source_field ? row.source_field.trim() : '',
    table_fields: row.table_fields ? row.table_fields.trim() : '',
    permlevel: Number(row.permlevel) || 0,
    max_chars: Number(row.max_chars) || 600,
    ai_editable: row.ai_editable ? 1 : 0,
    requires_review: row.requires_review ? 1 : 0,
  }))
}

/** Duplicate / empty keys are the two mistakes worth catching before saving. */
export function keyProblems(blocks: BlockRow[]): string[] {
  const problems: string[] = []
  const seen = new Set<string>()
  blocks.forEach((row, index) => {
    const key = row.key.trim()
    if (!key) {
      problems.push(`Block ${index + 1} has no key.`)
      return
    }
    if (!/^[A-Za-z0-9_.\-]{1,64}$/.test(key)) {
      problems.push(`Block ${index + 1}: key "${key}" may only use letters, digits, dot, dash and underscore.`)
    }
    const folded = key.toLowerCase()
    if (seen.has(folded)) problems.push(`Key "${key}" is used twice.`)
    seen.add(folded)
  })
  return problems
}
