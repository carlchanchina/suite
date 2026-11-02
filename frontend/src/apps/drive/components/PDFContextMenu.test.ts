import { createApp, defineComponent, h, nextTick, ref } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/boot/translation', () => ({ translate: (text: string) => text }))
vi.mock('@/apps/drive/utils/disable-scroll', () => ({ default: { on: vi.fn(), off: vi.fn() } }))
vi.mock('frappe-ui', () => ({
  Button: defineComponent({ props: ['label'], setup: p => () => h('button', p.label) }),
  Dropdown: defineComponent({ setup: (_, { slots }) => () => h('div', slots.trigger?.()) }),
}))

import ContextMenu from './ContextMenu.vue'
import { pdfActions } from '@/apps/drive/utils/pdfTools'

let app: ReturnType<typeof createApp>
let root: HTMLDivElement
afterEach(() => { app?.unmount(); root?.remove() })

describe('PDF context menu entry', () => {
  it('shows a named action that closes the menu and opens processing with one click', async () => {
    const file = { name: 'pdf-1', file_name: 'Scan.pdf' }
    const open = vi.fn()
    const close = vi.fn()
    const Harness = defineComponent({
      setup() {
        const menuOpen = ref(true)
        const operation = ref('')
        const actions = pdfActions((value, files) => {
          open(value, files)
          operation.value = value
        }, true).filter(a => a.isEnabled(file, false)).map(a => ({
          ...a, handler: () => a.action([file]),
        }))
        return () => h('div', [
          menuOpen.value && h(ContextMenu, { actionItems: actions, event: { x: 40, y: 40 },
            close: () => { menuOpen.value = false; close() } }),
          operation.value && h('section', { role: 'dialog' }, 'PDF processing'),
        ])
      },
    })
    root = document.createElement('div')
    document.body.append(root)
    app = createApp(Harness)
    app.mount(root)

    const button = [...root.querySelectorAll('button')].find(b => b.textContent?.trim() === 'Process PDF')
    expect(button, 'The PDF action must have a visible label').toBeDefined()
    button!.click()
    await nextTick()

    expect(open).toHaveBeenCalledExactlyOnceWith('compress', [file])
    expect(close).toHaveBeenCalledOnce()
    expect(root.querySelector('[role="dialog"]')?.textContent).toBe('PDF processing')
    expect(root.querySelector('button')).toBeNull()
  })
})
