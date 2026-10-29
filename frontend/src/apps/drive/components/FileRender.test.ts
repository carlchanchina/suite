import { createSSRApp, defineComponent, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { describe, expect, it, vi } from 'vitest'

vi.mock('frappe-ui', () => ({
  Button: defineComponent({ setup: (_, { slots }) => () => h('button', slots.default?.()) }),
}))
vi.mock('@/apps/drive/resources/permissions', () => ({
  diskSettings: { data: { preview_size: 100 } },
}))
vi.mock('@/apps/drive/components/FileTypePreview/ImagePreview.vue', () => ({
  __esModule: true,
  default: defineComponent({ setup: () => () => h('img', { 'data-preview': 'image' }) }),
}))
vi.mock('@/apps/drive/components/FileTypePreview/MSOfficePreview.vue', () => ({
  __esModule: true,
  default: defineComponent({ setup: () => () => h('div', { 'data-preview': 'office' }) }),
}))

import FileRender from './FileRender.vue'

const image = {
  name: '98b1f8e43d',
  file_name: 'pexels-photo-8059376.jpeg',
  file_type: 'JPG',
  mime_type: null,
  file_size: 0,
  is_private: 0,
}

async function render(overrides = {}) {
  const previewEntity = Object.freeze({ ...image, ...overrides })
  return renderToString(createSSRApp(FileRender, { previewEntity }))
}

describe('Drive file preview selection', () => {
  it.each(['JPG', 'JPEG', 'Image'])('renders %s attachments as images', async (file_type) => {
    const html = await render({ file_type })
    expect(html).toContain('data-preview="image"')
    expect(html).not.toContain('Previews are not supported')
  })

  it('keeps the size limit for legacy JPEG attachments', async () => {
    const html = await render({ file_size: 101 * 1024 * 1024 })
    expect(html).toContain('This is too large to preview')
    expect(html).not.toContain('data-preview="image"')
  })

  it('keeps unsupported files on the download fallback', async () => {
    const html = await render({ file_type: 'BIN' })
    expect(html).toContain('Previews are not supported')
    expect(html).not.toContain('data-preview="image"')
  })

  it('keeps uploaded spreadsheets on the Office preview path', async () => {
    expect(await render({ file_type: 'Spreadsheet' })).toContain('data-preview="office"')
  })
})
