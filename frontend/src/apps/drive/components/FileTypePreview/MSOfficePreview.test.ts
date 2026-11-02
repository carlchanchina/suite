import { createApp, defineComponent, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import MSOfficePreview from './MSOfficePreview.vue'

vi.mock('frappe-ui', () => ({
  Button: defineComponent({ setup: (_, { slots, attrs }) => () => h('button', attrs, slots.default?.()) }),
}))

const apps: ReturnType<typeof createApp>[] = []
const destroy = vi.fn()
let options: any
let target: unknown

async function flush() {
  for (let i = 0; i < 12; i++) await Promise.resolve()
  await nextTick()
}

async function mountPreview(name = 'uploaded-xlsx') {
  const root = document.createElement('div')
  document.body.append(root)
  const app = createApp(MSOfficePreview, { previewEntity: { name } })
  apps.push(app)
  app.mount(root)
  await flush()
  return root
}

describe('Office editor lifecycle', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    destroy.mockClear()
    target = null
    options = null
    vi.stubGlobal('DocsAPI', { DocEditor: vi.fn(function (id, config) {
      target = id
      options = config
      return { destroyEditor: destroy }
    }) })
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => ({
      message: { serverUrl: 'https://office.example', config: {
        type: 'desktop', documentType: 'cell', document: { key: 'revision', fileType: 'xlsx' },
      } },
    }) })))
  })

  afterEach(() => {
    apps.splice(0).forEach(app => app.unmount())
    document.body.replaceChildren()
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('passes the ID of an existing container, not a DOM object', async () => {
    await mountPreview()
    expect(typeof target).toBe('string')
    expect(document.getElementById(target as string)).not.toBeNull()
  })

  it.each([
    ['iPhone portrait', 390, 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)', 5, 'mobile'],
    ['Android landscape', 915, 'Mozilla/5.0 (Linux; Android 15) Mobile', 5, 'mobile'],
    ['iPad desktop user agent', 1024, 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15) AppleWebKit/605.1.15', 5, 'mobile'],
    ['desktop', 1440, 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15)', 0, 'desktop'],
  ])('requests a signed %s editor configuration', async (_, width, userAgent, maxTouchPoints, type) => {
    vi.stubGlobal('innerWidth', width)
    vi.stubGlobal('navigator', { userAgent, maxTouchPoints })
    await mountPreview()
    const url = new URL(vi.mocked(fetch).mock.calls[0][0] as string, window.location.origin)
    expect(url.searchParams.get('editor_type')).toBe(type)
  })

  it('waits for document readiness and disposes the editor on exit', async () => {
    const root = await mountPreview()
    expect(root.querySelector('[role="status"]')).not.toBeNull()
    options.events.onDocumentReady()
    await flush()
    expect(root.querySelector('[role="status"]')).toBeNull()
    apps.pop()!.unmount()
    expect(destroy).toHaveBeenCalledOnce()
  })

  it('falls back after an asynchronous editor error', async () => {
    const root = await mountPreview()
    options.events.onError({ data: { errorCode: -4 } })
    await flush()
    expect(root.textContent).toContain('Microsoft')
    expect(destroy).toHaveBeenCalledOnce()
  })

  it('falls back if the editor never becomes ready', async () => {
    const root = await mountPreview()
    await vi.advanceTimersByTimeAsync(45_000)
    expect(root.textContent).toContain('Microsoft')
    expect(destroy).toHaveBeenCalledOnce()
  })

  it('falls back when Office is not configured', async () => {
    vi.mocked(fetch).mockResolvedValue({ ok: false, json: async () => ({ exc_type: 'ValidationError' }) } as Response)
    const root = await mountPreview()
    expect(root.textContent).toContain('Microsoft')
    expect((window as any).DocsAPI.DocEditor).not.toHaveBeenCalled()
  })
})
