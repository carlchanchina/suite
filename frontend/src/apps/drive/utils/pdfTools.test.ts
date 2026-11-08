import { describe, expect, it, vi } from 'vitest'
vi.mock('@/boot/translation', () => ({ translate: (text: string) => text }))
import { isPDF, movePDF, pdfActions, pdfOperations } from './pdfTools'
const pdf = { name: 'pdf-1', file_name: 'fictional.PDF', folder: 'folder' }
describe('PDF tools selection and merge ordering', () => {
  it('offers one direct processing action and a separate merge action only when enabled', () => {
    expect(pdfActions(vi.fn(), false)).toEqual([])
    const [single, merge] = pdfActions(vi.fn(), true)
    expect(single.label).toBe('Process PDF')
    expect(single.submenu).toBeUndefined()
    expect(pdfOperations().map(x => x.label)).toEqual(['Compress PDF', 'Split PDF', 'OCR', 'PDF to Word', 'PDF to Excel', 'Add watermark'])
    expect(single.isEnabled(pdf, false)).toBe(true)
    expect(single.isEnabled(pdf, true)).toBe(false)
    expect(merge.isEnabled(pdf, true)).toBe(true)
    expect(merge.isEnabled(pdf, false)).toBe(false)
  })
  it('rejects folders, native documents and non-PDF selections', () => {
    expect(isPDF({ ...pdf, is_folder: true })).toBe(false)
    expect(isPDF({ ...pdf, content_doctype: 'Writer Document' })).toBe(false)
    expect(isPDF({ ...pdf, file_name: 'fictional.docx' })).toBe(false)
  })
  it('opens the processing dialog directly with the selected file', () => {
    const open = vi.fn()
    pdfActions(open, true)[0].action([pdf])
    expect(open).toHaveBeenCalledWith('compress', [pdf])
  })
  it('reorders without mutating source selection and preserves boundary order', () => {
    const list = [pdf, { ...pdf, name: 'pdf-2' }, { ...pdf, name: 'pdf-3' }]
    expect(movePDF(list, 2, -1).map(f => f.name)).toEqual(['pdf-1', 'pdf-3', 'pdf-2'])
    expect(list.map(f => f.name)).toEqual(['pdf-1', 'pdf-2', 'pdf-3'])
    expect(movePDF(list, 0, -1)).toEqual(list)
  })
})
