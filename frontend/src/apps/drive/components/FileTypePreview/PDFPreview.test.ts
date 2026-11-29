import { createApp, defineComponent, h, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('@vueuse/core', async () => {
  const { ref } = await import('vue')
  return { breakpointsTailwind: {}, useBreakpoints: () => ({ smaller: () => ref(false) }) }
})
const availability = vi.hoisted(() => ({ data: { enabled: false } }))
vi.mock('frappe-ui', () => ({
  Button: defineComponent({ props: ['label'], setup: (p, { attrs }) => () => h('button', attrs, p.label) }),
  Skeleton: defineComponent({ setup: () => () => h('div') }),
  createResource: () => availability,
}))
vi.mock('@/utils/pdfjs', () => ({ pdfjs: { getDocument: vi.fn() } }))
vi.mock('@/apps/drive/components/PDFWorkspaceDialog.vue', () => ({
  __esModule: true,
  default: defineComponent({
    props: ['file', 'initialTab', 'initialOperation', 'editEnabled'],
    setup: (p) => () =>
      h('div', {
        'data-testid': 'pdf-workspace-dialog',
        'data-tab': p.initialTab,
        'data-operation': p.initialOperation,
        'data-file': p.file?.name,
        'data-edit-enabled': String(Boolean(p.editEnabled)),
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
  availability.data = { enabled: false }
})

describe('PDF preview unified actions', () => {
  it('offers one unified PDF workspace and quick conversions without duplicate dialogs', async () => {
    const root = await mount()
    const rail = root.querySelector('[data-testid="pdf-action-rail"]')
    expect(rail).not.toBeNull()
    expect(rail?.querySelectorAll('button')).toHaveLength(3)
    expect(rail?.textContent).toContain('Edit & process PDF')
    expect(rail?.textContent).toContain('PDF to Word')
    expect(rail?.textContent).toContain('PDF to Excel')
  })

  it('includes the direct Stirling tab shortcut when external editor handoff is enabled', async () => {
    availability.data = { enabled: true }
    const root = await mount()
    const rail = root.querySelector('[data-testid="pdf-action-rail"]')
    expect(rail?.querySelectorAll('button')).toHaveLength(4)
    expect(rail?.textContent).toContain('Edit in Stirling')

    const stirlingBtn = root.querySelector('[data-testid="pdf-action-stirling"]') as HTMLButtonElement
    stirlingBtn.click()
    await nextTick()

    const dialog = root.querySelector('[data-testid="pdf-workspace-dialog"]') as HTMLElement
    expect(dialog).not.toBeNull()
    expect(dialog.dataset.tab).toBe('stirling')
    expect(dialog.dataset.editEnabled).toBe('true')
  })

  it('stays hidden when the PDF engine is not configured', async () => {
    tools.data = { enabled: false }
    const root = await mount()
    expect(root.querySelector('[data-testid="pdf-action-rail"]')).toBeNull()
  })

  it('opens the unified workspace preset to Word or Excel conversion', async () => {
    const root = await mount()
    expect(root.querySelector('[data-testid="pdf-workspace-dialog"]')).toBeNull()

    const convert = root.querySelector('[data-testid="pdf-action-word"]') as HTMLButtonElement
    convert.click()
    await nextTick()

    let dialog = root.querySelector('[data-testid="pdf-workspace-dialog"]') as HTMLElement
    expect(dialog).not.toBeNull()
    expect(dialog.dataset.tab).toBe('convert')
    expect(dialog.dataset.operation).toBe('word')
    expect(dialog.dataset.file).toBe('pdf-1')

    const excel = root.querySelector('[data-testid="pdf-action-excel"]') as HTMLButtonElement
    excel.click()
    await nextTick()
    dialog = root.querySelector('[data-testid="pdf-workspace-dialog"]') as HTMLElement
    expect(dialog.dataset.tab).toBe('convert')
    expect(dialog.dataset.operation).toBe('excel')
  })
})
