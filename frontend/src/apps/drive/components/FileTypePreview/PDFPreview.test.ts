import { createApp, defineComponent, h, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('@vueuse/core', async () => {
  const { ref } = await import('vue')
  return { breakpointsTailwind: {}, useBreakpoints: () => ({ smaller: () => ref(false) }) }
})
vi.mock('frappe-ui', () => ({
  Button: defineComponent({ props: ['label'], setup: (p, { attrs }) => () => h('button', attrs, p.label) }),
  Skeleton: defineComponent({ setup: () => () => h('div') }),
}))
vi.mock('@/utils/pdfjs', () => ({ pdfjs: { getDocument: vi.fn() } }))
vi.mock('@/apps/drive/components/PDFToolsDialog.vue', () => ({
  __esModule: true,
  default: defineComponent({
    props: ['entities', 'initialOperation'],
    setup: (p) => () => h('div', {
      'data-testid': 'pdf-tools-dialog',
      'data-operation': p.initialOperation,
      'data-file': p.entities?.[0]?.name,
    }),
  }),
}))

const tools = vi.hoisted(() => ({ data: { enabled: true }, fetched: true, fetch: vi.fn() }))
vi.mock('@/apps/drive/resources/permissions', () => ({ pdfToolsConfig: tools }))

import PDFPreview from './PDFPreview.vue'

const apps: ReturnType<typeof createApp>[] = []

async function mount(entity = { name: 'pdf-1', file_name: 'Scan.pdf', folder: 'home' }) {
  const root = document.createElement('div')
  document.body.append(root)
  const app = createApp(PDFPreview, { previewEntity: entity })
  apps.push(app)
  app.mount(root)
  await nextTick()
  return root
}

afterEach(() => {
  apps.splice(0).forEach((app) => app.unmount())
  document.body.replaceChildren()
  tools.data = { enabled: true }
})

describe('PDF preview actions', () => {
  it('offers processing and every conversion next to the built-in PDF viewer', async () => {
    const root = await mount()
    const rail = root.querySelector('[data-testid="pdf-action-rail"]')
    expect(rail).not.toBeNull()
    expect(rail?.querySelectorAll('button')).toHaveLength(3)
    expect(rail?.textContent).toContain('Process PDF')
    expect(rail?.textContent).toContain('PDF to Word')
    expect(rail?.textContent).toContain('PDF to Excel')
  })

  it('stays hidden when the PDF engine is not configured', async () => {
    tools.data = { enabled: false }
    const root = await mount()
    expect(root.querySelector('[data-testid="pdf-action-rail"]')).toBeNull()
  })

  it('opens the process dialog preset to the clicked operation for that file', async () => {
    const root = await mount()
    expect(root.querySelector('[data-testid="pdf-tools-dialog"]')).toBeNull()

    const convert = root.querySelector('[data-testid="pdf-action-word"]') as HTMLButtonElement
    convert.click()
    await nextTick()

    const dialog = root.querySelector('[data-testid="pdf-tools-dialog"]') as HTMLElement
    expect(dialog).not.toBeNull()
    expect(dialog.dataset.operation).toBe('word')
    expect(dialog.dataset.file).toBe('pdf-1')
  })

  it('presets the Excel conversion from its own button', async () => {
    const root = await mount()
    const excel = root.querySelector('[data-testid="pdf-action-excel"]') as HTMLButtonElement
    excel.click()
    await nextTick()
    const dialog = root.querySelector('[data-testid="pdf-tools-dialog"]') as HTMLElement
    expect(dialog.dataset.operation).toBe('excel')
  })
})
