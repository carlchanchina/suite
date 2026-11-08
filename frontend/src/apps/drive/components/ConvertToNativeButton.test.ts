import { createApp, defineComponent, h, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('frappe-ui', () => ({
  Button: defineComponent({
    props: ['label'],
    setup: (p, { attrs }) => () => h('button', attrs, p.label),
  }),
}))
vi.mock('@/boot/translation', () => ({ translate: (text: string) => text }))
const requestConversion = vi.hoisted(() => vi.fn())
vi.mock('@/apps/drive/utils/officeConversionRunner', () => ({ requestConversion }))

import ConvertToNativeButton from './ConvertToNativeButton.vue'

const apps: ReturnType<typeof createApp>[] = []

async function mount(entity: Record<string, unknown> | null) {
  const root = document.createElement('div')
  document.body.append(root)
  const app = createApp(ConvertToNativeButton, { entity })
  apps.push(app)
  app.mount(root)
  await nextTick()
  return root
}

afterEach(() => {
  apps.splice(0).forEach((app) => app.unmount())
  document.body.replaceChildren()
  requestConversion.mockClear()
})

describe('opened-file convert entry', () => {
  it.each([
    ['uploaded.docx', 'writer'],
    ['报价单.xlsx', 'sheets'],
  ])('offers conversion for %s', async (file_name) => {
    const entity = { name: 'file-1', file_name }
    const root = await mount(entity)
    const button = root.querySelector('button')
    expect(button?.textContent).toBe('Convert to Suite document')

    button?.click()
    expect(requestConversion).toHaveBeenCalledWith(entity)
  })

  it.each([
    ['scan.pdf'],
    ['native.docx'],
    ['notes.txt'],
  ])('stays hidden for %s', async (file_name) => {
    const entity = { name: 'file-2', file_name, content_doctype: file_name === 'native.docx' ? 'Writer' : null }
    const root = await mount(entity)
    expect(root.querySelector('button')).toBeNull()
  })

  it('stays hidden while the entity is still loading', async () => {
    const root = await mount(null)
    expect(root.querySelector('button')).toBeNull()
  })
})
