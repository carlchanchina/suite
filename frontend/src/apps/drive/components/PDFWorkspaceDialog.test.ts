import { createApp, defineComponent, h, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

const startJobSubmit = vi.hoisted(() => vi.fn(async () => ({ name: 'job-1' })))
const getJobFetch = vi.hoisted(() =>
  vi.fn(async () => ({ status: 'Completed', outputs: [{ name: 'out-1', file_name: 'Scan.docx' }] }))
)
const beginEditSubmit = vi.hoisted(() =>
  vi.fn(async () => ({ ticket: 'a'.repeat(64), editor_url: 'https://pdf.example.com' }))
)

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn() }),
  RouterLink: defineComponent({
    props: ['to'],
    setup: (_, { slots }) => () => h('a', {}, slots.default?.()),
  }),
}))

vi.mock('frappe-ui', () => ({
  Button: defineComponent({
    props: ['label', 'disabled', 'type'],
    setup: (p, { attrs }) => () =>
      h('button', { ...attrs, type: p.type || 'button', disabled: p.disabled }, p.label),
  }),
  Dialog: defineComponent({
    props: ['open', 'title'],
    setup: (p, { slots }) => () =>
      h('div', { 'data-testid': 'dialog', 'data-title': p.title }, [
        slots.default?.(),
        h('footer', {}, slots.actions?.()),
      ]),
  }),
  FormControl: defineComponent({
    props: ['label', 'options', 'modelValue', 'type'],
    emits: ['update:modelValue'],
    setup: (p, { emit }) => () =>
      p.type === 'select'
        ? h(
            'select',
            {
              'aria-label': p.label,
              value: p.modelValue,
              onChange: (e: Event) => emit('update:modelValue', (e.target as HTMLSelectElement).value),
            },
            (p.options || []).map((opt: { value: string; label: string }) =>
              h('option', { value: opt.value }, opt.label)
            )
          )
        : h('input', {
            'aria-label': p.label,
            value: p.modelValue,
            onInput: (e: Event) => emit('update:modelValue', (e.target as HTMLInputElement).value),
          }),
  }),
  createResource: ({ url }: { url: string }) => {
    if (url.endsWith('start_job')) return { submit: startJobSubmit, loading: false }
    if (url.endsWith('get_job')) return { fetch: getJobFetch, loading: false }
    if (url.endsWith('pdf_edit.begin')) return { submit: beginEditSubmit, loading: false }
    return { fetch: vi.fn(async () => []), submit: vi.fn(), loading: false }
  },
}))

vi.mock('@/utils/pdfjs', () => ({
  pdfjs: {
    getDocument: () => ({
      promise: Promise.resolve({ numPages: 3 }),
      destroy: () => Promise.resolve(),
    }),
  },
}))

import PDFWorkspaceDialog from './PDFWorkspaceDialog.vue'

const apps: ReturnType<typeof createApp>[] = []

async function mountDialog(extraProps: Record<string, unknown> = {}) {
  const root = document.createElement('div')
  document.body.append(root)
  const app = createApp(PDFWorkspaceDialog, {
    modelValue: true,
    file: { name: 'file-1', file_name: 'Report.pdf', folder: 'folder-1' },
    ...extraProps,
  })
  apps.push(app)
  app.mount(root)
  await nextTick()
  await nextTick()
  return root
}

afterEach(() => {
  apps.splice(0).forEach((app) => app.unmount())
  document.body.replaceChildren()
  vi.clearAllMocks()
})

describe('PDFWorkspaceDialog three-in-one modes', () => {
  it('separates page organization from conversion/batch operations without duplicate options', async () => {
    const root = await mountDialog({ initialTab: 'pages' })
    const tabs = root.querySelectorAll('[role="tab"]')
    expect(tabs).toHaveLength(3)

    const pageSelect = root.querySelector('select[aria-label="Operation"]') as HTMLSelectElement
    const pageValues = Array.from(pageSelect.options).map((o) => o.value)
    expect(pageValues).toEqual(['pages', 'rotate', 'merge', 'split'])

    const convertTab = root.querySelector('[data-testid="pdf-tab-convert"]') as HTMLButtonElement
    convertTab.click()
    await nextTick()

    const convertSelect = root.querySelector('select[aria-label="Operation"]') as HTMLSelectElement
    const convertValues = Array.from(convertSelect.options).map((o) => o.value)
    expect(convertValues).toEqual(['word', 'excel', 'compress', 'ocr', 'watermark'])
    for (const v of pageValues) {
      expect(convertValues).not.toContain(v)
    }
  })

  it('starts an async conversion job in Convert tab', async () => {
    const root = await mountDialog({ initialTab: 'convert', initialOperation: 'word' })
    const buttons = Array.from(root.querySelectorAll('footer button')) as HTMLButtonElement[]
    const startBtn = buttons.find((b) => b.textContent === 'Start processing')!
    startBtn.click()
    await Promise.resolve()
    await Promise.resolve()
    await nextTick()
    await nextTick()

    expect(startJobSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        operation: 'word',
        source_ids: ['file-1'],
        folder: 'folder-1',
      })
    )
    expect(root.textContent).toContain('Scan.docx')
  })

  it('offers fallback to Word conversion when Stirling editor URL is not configured, and ticket handoff when enabled', async () => {
    const disabledRoot = await mountDialog({ initialTab: 'stirling', editEnabled: false })
    expect(disabledRoot.textContent).toContain('External Stirling web editor is not configured')
    const switchBtn = Array.from(disabledRoot.querySelectorAll('button')).find(
      (b) => b.textContent === 'Switch to PDF to Word'
    ) as HTMLButtonElement
    switchBtn.click()
    await nextTick()
    const convertSelect = disabledRoot.querySelector('select[aria-label="Operation"]') as HTMLSelectElement
    expect(convertSelect.value).toBe('word')

    const enabledRoot = await mountDialog({ initialTab: 'stirling', editEnabled: true })
    const beginBtn = Array.from(enabledRoot.querySelectorAll('button')).find(
      (b) => b.textContent === 'Start editing session'
    ) as HTMLButtonElement
    beginBtn.click()
    await nextTick()
    await nextTick()
    expect(beginEditSubmit).toHaveBeenCalledWith({ file_id: 'file-1' })
    expect(enabledRoot.textContent).toContain('2. Open Stirling PDF ↗')
  })
})
