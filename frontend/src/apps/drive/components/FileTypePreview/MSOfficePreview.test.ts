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
