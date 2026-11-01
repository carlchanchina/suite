import { FileCog, Files } from 'lucide-vue-next'
import { translate as __ } from '@/boot/translation'

export const pdfOperations = () => [
  { value: 'compress', label: __('Compress PDF') },
  { value: 'split', label: __('Split PDF') },
  { value: 'ocr', label: __('OCR') },
  { value: 'word', label: __('PDF to Word') },
  { value: 'watermark', label: __('Add watermark') },
]

export function isPDF(file) {
  return !file.is_folder && file.file_type !== 'Link' && !file.content_doctype && /\.pdf$/i.test(file.file_name || '')
    && file.status !== 'Trash' && file.status !== 'Trashed'
}

export function pdfActions(open, enabled) {
  if (!enabled) return []
  return [
    {
      label: __('PDF tools'), icon: FileCog, important: true,
      isEnabled: (file, multi) => !multi && isPDF(file),
      action: (files) => open('compress', files),
      submenu: pdfOperations().map(({ value, label }) => ({ label, action: (files) => open(value, files) })),
    },
    {
      label: __('Merge PDFs'), icon: Files, important: true, multi: true,
      isEnabled: (file, multi) => Boolean(multi) && isPDF(file),
      action: (files) => open('merge', files),
    },
  ]
}

export function movePDF(files, index, direction) {
  const target = index + direction
  if (target < 0 || target >= files.length) return [...files]
  const result = [...files]
  ;[result[index], result[target]] = [result[target], result[index]]
  return result
}
