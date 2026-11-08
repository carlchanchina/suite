// Orchestration for Drive → native Writer/Sheets conversion.
//
// Parsing is delegated to the existing browser-side engines (mammoth for DOCX,
// SheetJS for XLSX). This module only: fetches the original blob, collects the
// warnings the user must see, creates the empty native document through the
// official create APIs, and records the source→output link server-side.

import { call } from 'frappe-ui'
import emitter from '@/apps/drive/emitter'
import { translate as __ } from '@/boot/translation'
import {
  collectXlsxWarnings,
  detectConversionTarget,
  readAutoConvert,
  summarizeWarnings,
} from './officeConversion'

export const CONVERT_EVENT = 'convertToNative'

const CONTENT_URL = (name) =>
  `/api/method/suite.drive.api.files.get_file_content?entity_name=${encodeURIComponent(name)}`

export function requestConversion(entity, auto = false) {
  emitter.emit(CONVERT_EVENT, { entity, auto })
}

/** Called from the uploader's success callback. Off unless explicitly enabled. */
export function afterUpload(entity) {
  if (entity && readAutoConvert() && detectConversionTarget(entity)) {
    requestConversion(entity, true)
  }
}

export async function fetchSourceBlob(name) {
  const res = await fetch(CONTENT_URL(name), { credentials: 'same-origin' })
  if (!res.ok) throw new Error(`get_file_content returned ${res.status}`)
  return res.blob()
}

/** Read the original once and report everything the conversion cannot keep. */
export async function inspectConversion(entity) {
  const target = detectConversionTarget(entity)
  if (!target) throw new Error('This file cannot be converted')
  const blob = await fetchSourceBlob(entity.name)
  let warnings = []

  if (target === 'sheets') {
    const { read } = await import('xlsx')
    const wb = read(await blob.arrayBuffer(), {
      type: 'array',
      cellFormula: true,
      cellDates: true,
      cellNF: true,
      // Without this SheetJS drops cell.s / !cols, so style and column-width
      // losses could never be reported to the user before conversion.
      cellStyles: true,
    })
    warnings = collectXlsxWarnings(wb)
  } else {
    const { convertToHtml } = await import('mammoth')
    const result = await convertToHtml({ arrayBuffer: await blob.arrayBuffer() })
    warnings = (result.messages || [])
      .filter((m) => m.type === 'error' || m.type === 'warning')
      .map((m) => ({
        kind: 'docx_import_warning',
        sheet: 'Document',
        cell: null,
        detail: String(m.message || ''),
        count: 1,
      }))
  }

  return {
    target,
    warnings,
    lines: summarizeWarnings(warnings, __),
    kind: target === 'writer' ? 'docx' : 'xlsx',
  }
}

function baseName(fileName) {
  return String(fileName || 'Untitled').replace(/\.[^.]+$/, '')
}

/** Create the native document in the SAME folder, then record the link. */
export async function runConversion(entity, inspection) {
  const title = baseName(entity.file_name)
  const parent = entity.folder || undefined
  let id

  if (inspection.target === 'writer') {
    const created = await call('suite.writer.api.docs.create_document', { title, parent })
    id = created?.name ?? created // Drive File name
  } else {
    id = await call('suite.sheets.api.create_sheet', { title, parent }) // Sheet id
  }
  if (!id) throw new Error('Could not create the native document')

  await call('suite.drive.api.office_conversion.record', {
    source: entity.name,
    output: id,
    kind: inspection.kind,
    warnings: JSON.stringify(inspection.warnings || []),
    status: 'Completed',
  })
  return { target: inspection.target, id }
}
