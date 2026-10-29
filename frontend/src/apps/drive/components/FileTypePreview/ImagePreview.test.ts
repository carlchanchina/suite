import { createApp, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ImagePreview from './ImagePreview.vue'

vi.mock('@/apps/drive/utils/useEmitter', () => ({ useEmitter: vi.fn() }))

let app: ReturnType<typeof createApp> | undefined

afterEach(() => {
  app?.unmount()
  document.body.replaceChildren()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('redirected public image preview', () => {
  it('loads an external JPEG without headers that require a CORS preflight', async () => {
    const blob = new Blob(['jpeg'], { type: 'image/jpeg' })
    vi.stubGlobal('fetch', vi.fn(async (_url, options) => {
      const headers = new Headers(options?.headers)
      if (headers.has('X-Frappe-Site-Name') || headers.get('Content-Type')?.includes('application/json')) {
        throw new TypeError('Public image server rejects CORS preflight')
      }
      return { ok: true, blob: async () => blob }
    }))
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:public-jpeg')
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    const root = document.createElement('div')
    document.body.append(root)
    app = createApp(ImagePreview, { previewEntity: { name: '98b1f8e43d' } })
    app.mount(root)
    for (let i = 0; i < 12; i++) await Promise.resolve()
    await nextTick()
    expect(root.querySelector('img')?.getAttribute('src')).toBe('blob:public-jpeg')
    expect(root.querySelector('.animate-pulse')).toBeNull()
  })
})
