import { beforeEach, describe, expect, it } from 'vitest'
import {
  AUTO_CONVERT_KEY,
  collectXlsxWarnings,
  detectConversionTarget,
  readAutoConvert,
  shouldAutoConvert,
  summarizeWarnings,
  writeAutoConvert,
} from './officeConversion'

function entity(overrides = {}) {
  return {
    name: 'abc123',
    file_name: 'report.docx',
    file_type: 'Document',
    is_folder: false,
    status: 'Active',
    content_doctype: null,
    ...overrides,
  }
}

function workbook(sheets) {
  return { SheetNames: Object.keys(sheets), Sheets: sheets }
}

describe('detectConversionTarget', () => {
  it('targets Writer for uploaded DOCX', () => {
    expect(detectConversionTarget(entity())).toBe('writer')
  })

  it('targets Sheets for uploaded XLSX and XLSM', () => {
    expect(detectConversionTarget(entity({ file_name: 'budget.xlsx', file_type: 'Spreadsheet' }))).toBe('sheets')
    expect(detectConversionTarget(entity({ file_name: 'macro.xlsm', file_type: 'Spreadsheet' }))).toBe('sheets')
  })

  it('is case-insensitive on the extension', () => {
    expect(detectConversionTarget(entity({ file_name: 'REPORT.DOCX' }))).toBe('writer')
  })

  it('refuses native documents so a conversion can never feed itself', () => {
    expect(detectConversionTarget(entity({ content_doctype: 'Writer Document' }))).toBeNull()
    expect(detectConversionTarget(entity({ content_doctype: 'Sheet', file_name: 'budget.xlsx' }))).toBeNull()
  })

  it('refuses folders, trashed files and unrelated formats', () => {
    expect(detectConversionTarget(entity({ is_folder: true }))).toBeNull()
    expect(detectConversionTarget(entity({ status: 'Trashed' }))).toBeNull()
    expect(detectConversionTarget(entity({ file_name: 'notes.pdf' }))).toBeNull()
    expect(detectConversionTarget(entity({ file_name: 'legacy.doc' }))).toBeNull()
    expect(detectConversionTarget(entity({ file_name: 'legacy.xls' }))).toBeNull()
  })
})

describe('auto-convert setting', () => {
  beforeEach(() => localStorage.clear())

  it('defaults to on so uploads are converted without hunting for a setting', () => {
    expect(readAutoConvert()).toBe(true)
  })

  it('honours an explicit opt-out', () => {
    writeAutoConvert(false)
    expect(localStorage.getItem(AUTO_CONVERT_KEY)).toBe('0')
    expect(readAutoConvert()).toBe(false)
  })

  it('persists an explicit on/off choice per key', () => {
    writeAutoConvert(true)
    expect(localStorage.getItem(AUTO_CONVERT_KEY)).toBe('1')
    expect(readAutoConvert()).toBe(true)
    writeAutoConvert(false)
    expect(readAutoConvert()).toBe(false)
  })

  it('only auto-converts when enabled and the file is a convertible original', () => {
    expect(shouldAutoConvert(entity(), false)).toBe(false)
    expect(shouldAutoConvert(entity(), true)).toBe(true)
    expect(shouldAutoConvert(entity({ file_name: 'photo.png' }), true)).toBe(false)
    expect(shouldAutoConvert(entity({ content_doctype: 'Writer Document' }), true)).toBe(false)
  })
})

describe('collectXlsxWarnings', () => {
  it('reports a formula using a function the engine cannot evaluate', () => {
    const ws = { A1: { t: 'n', v: 1, f: 'INDIRECT("A2")' } }
    const warnings = collectXlsxWarnings(workbook({ Sheet1: ws }))
    expect(warnings).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ kind: 'unsupported_formula', sheet: 'Sheet1', cell: 'A1', detail: 'INDIRECT' }),
      ]),
    )
  })

  it('does not warn on a supported formula', () => {
    const ws = { A1: { t: 'n', v: 3, f: 'SUM(1,2)' } }
    expect(collectXlsxWarnings(workbook({ Sheet1: ws })).some((w) => w.kind === 'unsupported_formula')).toBe(false)
  })

  it('reports dropped cell styles and unsupported workbook metadata', () => {
    const ws = {
      A1: { t: 's', v: 'hello', s: { font: { bold: 1 } } },
      '!cols': [{ wch: 20 }],
      '!freeze': { ySplit: 1 },
    }
    const warnings = collectXlsxWarnings(workbook({ Sheet1: ws }))
    expect(warnings).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ kind: 'style_dropped', sheet: 'Sheet1', cell: 'A1' }),
        expect.objectContaining({ kind: 'sheet_metadata_dropped', sheet: 'Sheet1' }),
      ]),
    )
  })

  it('reports number formats that can only be preserved verbatim', () => {
    const ws = { A1: { t: 'n', v: 1, z: 'qqq-custom-z' } }
    expect(collectXlsxWarnings(workbook({ Sheet1: ws }))).toEqual(
      expect.arrayContaining([expect.objectContaining({ kind: 'custom_number_format', sheet: 'Sheet1', cell: 'A1' })]),
    )
  })

  it('aggregates repeated warnings into counts instead of one row per cell', () => {
    const ws = {}
    for (let i = 1; i <= 50; i++) ws[`A${i}`] = { t: 'n', v: i, f: 'INDIRECT("A1")' }
    const warnings = collectXlsxWarnings(workbook({ Sheet1: ws }))
    const formulaWarning = warnings.find((w) => w.kind === 'unsupported_formula')
    expect(formulaWarning.count).toBe(50)
    expect(warnings.filter((w) => w.kind === 'unsupported_formula')).toHaveLength(1)
  })

  it('returns an empty list for a clean workbook', () => {
    expect(collectXlsxWarnings(workbook({ Sheet1: { A1: { t: 's', v: 'plain' } } }))).toEqual([])
  })
})

describe('summarizeWarnings', () => {
  it('groups warnings into readable lines with counts', () => {
    const lines = summarizeWarnings([
      { kind: 'unsupported_formula', sheet: 'Sheet1', count: 3 },
      { kind: 'style_dropped', sheet: 'Sheet1', count: 7 },
    ])
    expect(lines.length).toBe(2)
    expect(lines[0]).toMatch(/3/)
    expect(lines[1]).toMatch(/7/)
  })

  it('returns an empty list when nothing was lost', () => {
    expect(summarizeWarnings([])).toEqual([])
  })
})
