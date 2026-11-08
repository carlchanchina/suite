// Drive → native Writer/Sheets conversion helpers.
//
// Pure functions only: no file parsing happens here. The actual DOCX/XLSX
// decoding is delegated to the existing Writer (mammoth) and Sheets (SheetJS)
// import paths; this module decides *whether* a file is convertible, keeps the
// user-level auto-convert preference, and reports what a conversion will lose
// before the user confirms it.

import { getFunctionNames } from '@/apps/sheets/engine/formula.js'
import { zToNumFmt } from '@/apps/sheets/engine/xlsx-io.js'

export const AUTO_CONVERT_KEY = 'drive:autoConvertOffice'

const DOCX_RE = /\.docx$/i
const XLSX_RE = /\.(xlsx|xlsm)$/i
const FN_RE = /([A-Za-z_][A-Za-z0-9_.]*)\s*\(/g
const XL_COMPAT_PREFIX = /_xlfn\.|_xlws\./i
// These worksheet meta keys are understood by the importer; everything else
// (!cols, !rows, freeze panes, …) is silently skipped by useExportImport.
const META_KEPT = new Set(['!ref', '!merges'])

const WARNING_LABELS = {
  unsupported_formula:
    '{n} formula(s) use functions this editor cannot evaluate and will display #NAME?',
  style_dropped: '{n} cell style(s) (font, colour, borders, alignment) will be dropped',
  custom_number_format: '{n} number format(s) can only be kept verbatim and may render differently',
  sheet_metadata_dropped:
    '{n} worksheet(s) carry column widths, freeze panes or other layout that will be dropped',
  docx_import_warning: '{n} part(s) of the DOCX could not be converted',
}

/** 'writer' | 'sheets' | null. Native documents are deliberately excluded. */
export function detectConversionTarget(entity) {
  if (!entity || entity.is_folder) return null
  if (entity.content_doctype) return null // already a native Writer/Sheets/Slides doc
  if (entity.status && entity.status !== 'Active') return null
  const name = String(entity.file_name || '')
  if (DOCX_RE.test(name)) return 'writer'
  if (XLSX_RE.test(name)) return 'sheets'
  return null
}

export function shouldAutoConvert(entity, enabled) {
  return Boolean(enabled) && detectConversionTarget(entity) !== null
}

export function readAutoConvert() {
  try {
    // On by default: uploading a DOCX/XLSX should immediately offer the native
    // document, otherwise the feature looks broken. Users can opt out, and the
    // explicit '0' is what keeps that opt-out sticky.
    return localStorage.getItem(AUTO_CONVERT_KEY) !== '0'
  } catch {
    return false // private mode / storage disabled → stay safely off
  }
}

export function writeAutoConvert(value) {
  try {
    localStorage.setItem(AUTO_CONVERT_KEY, value ? '1' : '0')
  } catch {
    // Preference is best-effort; never block an upload because storage is off.
  }
}

/**
 * Inspect a parsed SheetJS workbook and return aggregated warnings.
 * One row per (kind, sheet, detail) with a `count`, so a 50k-cell file does
 * not produce 50k warnings. `cell` is the first affected cell (for display).
 */
export function collectXlsxWarnings(wb) {
  if (!wb || !Array.isArray(wb.SheetNames)) return []
  const supported = new Set(getFunctionNames().map((n) => String(n).toUpperCase()))
  const grouped = new Map()

  const add = (kind, sheet, { cell = null, detail = null } = {}) => {
    const key = `${kind}|${sheet}|${detail || ''}`
    let row = grouped.get(key)
    if (!row) {
      row = { kind, sheet, cell, detail, count: 0 }
      grouped.set(key, row)
    }
    row.count += 1
  }

  for (const sheet of wb.SheetNames) {
    const ws = wb.Sheets?.[sheet]
    if (!ws) continue
    let warnedSheetMeta = false
    for (const [id, cell] of Object.entries(ws)) {
      if (id.startsWith('!')) {
        if (!warnedSheetMeta && !META_KEPT.has(id)) {
          add('sheet_metadata_dropped', sheet)
          warnedSheetMeta = true
        }
        continue
      }
      if (!cell || typeof cell !== 'object') continue

      if (cell.f != null && cell.f !== '') {
        const formula = String(cell.f)
        if (XL_COMPAT_PREFIX.test(formula)) {
          add('unsupported_formula', sheet, { cell: id, detail: '_xlfn' })
        }
        for (const match of formula.matchAll(FN_RE)) {
          const fn = match[1].toUpperCase()
          if (!supported.has(fn)) add('unsupported_formula', sheet, { cell: id, detail: fn })
        }
      }
      if (cell.s) add('style_dropped', sheet, { cell: id })
      if (cell.z && zToNumFmt(cell.z).startsWith('custom:')) {
        add('custom_number_format', sheet, { cell: id, detail: String(cell.z) })
      }
    }
  }
  return [...grouped.values()]
}

/** Human-readable, grouped lines for the confirmation dialog. */
export function summarizeWarnings(warnings, t = (s) => s) {
  const totals = new Map()
  for (const w of warnings || []) {
    totals.set(w.kind, (totals.get(w.kind) || 0) + (w.count || 1))
  }
  return [...totals.entries()].map(([kind, count]) =>
    t(WARNING_LABELS[kind] || '{n} {kind}').replace('{n}', String(count)).replace('{kind}', kind),
  )
}
