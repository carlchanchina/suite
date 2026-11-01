import { createApp, defineComponent, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
const api = vi.hoisted(() => ({ start: vi.fn(), status: vi.fn() }))
vi.mock('@/boot/translation', () => ({ translate: (text: string) => text }))
vi.mock('frappe-ui', () => ({
  Dialog: defineComponent({ props: ['open', 'showCloseButton', 'dismissible'], setup: (p, { slots }) => () =>
    h('section', { 'data-close-button': String(p.showCloseButton) }, [slots.default?.(), slots.actions?.()]) }),
  Button: defineComponent({ props: ['label', 'disabled'], emits: ['click'], setup: (p, { emit }) => () =>
    h('button', { disabled: p.disabled, onClick: () => emit('click') }, p.label) }),
  FormControl: defineComponent({ setup: () => () => h('input') }),
  createResource: ({ url }) => url.endsWith('start_job') ? { submit: api.start } : { fetch: api.status },
}))
import PDFToolsDialog from './PDFToolsDialog.vue'
let app: ReturnType<typeof createApp>
let root: HTMLDivElement
async function flush() { for (let i = 0; i < 15; i++) await Promise.resolve(); await nextTick() }
function click(label: string) { [...root.querySelectorAll('button')].find(b => b.textContent === label)!.click() }
beforeEach(() => {
  vi.useFakeTimers(); api.start.mockReset(); api.status.mockReset()
  root = document.createElement('div'); document.body.append(root)
})
afterEach(() => { app?.unmount(); root.remove(); vi.useRealTimers() })
function mount() {
  app = createApp(PDFToolsDialog, { initialOperation: 'merge', entities: [
    { name: 'a', file_name: 'A.pdf', folder: 'folder' }, { name: 'b', file_name: 'B.pdf', folder: 'other-folder' },
  ] }); app.mount(root)
}
describe('PDF processing dialog', () => {
  it('submits reordered IDs only to Suite and shows persisted output links', async () => {
    api.start.mockResolvedValue({ name: 'job-1' })
    api.status.mockResolvedValue({ status: 'Completed', outputs: [{ name: 'new-file', file_name: 'Merged.pdf' }] })
    mount(); click('Move down'); await flush(); click('Process PDF'); await flush()
    expect(api.start.mock.calls[0][0].source_ids).toEqual(['b', 'a'])
    expect(api.start.mock.calls[0][0].folder).toBe('folder')
    expect(api.start.mock.calls[0][0]).not.toHaveProperty('api_key')
    expect(root.querySelector('a')?.getAttribute('href')).toBe('/drive/f/new-file')
  })
  it('blocks closing while running and stops polling after unmount', async () => {
    api.start.mockResolvedValue({ name: 'job-1' }); api.status.mockResolvedValue({ status: 'Running' })
    mount(); click('Process PDF'); await flush()
    expect(root.querySelector('section')?.dataset.closeButton).toBe('false')
    expect([...root.querySelectorAll('button')].find(b => b.textContent === 'Close')?.disabled).toBe(true)
    app.unmount(); await vi.advanceTimersByTimeAsync(5000)
    expect(api.status).toHaveBeenCalledTimes(1)
  })
  it('retries job status after a connection failure without submitting duplicate jobs', async () => {
    api.start.mockResolvedValue({ name: 'job-1' }); api.status.mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce({ status: 'Completed', outputs: [] })
    mount(); click('Process PDF'); await flush(); click('Check progress'); await flush()
    expect(api.start).toHaveBeenCalledTimes(1)
    expect(api.status).toHaveBeenCalledTimes(2)
  })
})
