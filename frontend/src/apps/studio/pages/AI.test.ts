import { createApp, defineComponent, h, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

const processingResource = vi.hoisted(() => ({
  data: { available: false, route: undefined as string | undefined },
}))

vi.mock('vue-router', () => ({
  RouterLink: defineComponent({
    props: ['to'],
    setup: (p, { slots }) => () => h('a', { 'data-to': JSON.stringify(p.to) }, slots.default?.()),
  }),
}))

vi.mock('frappe-ui', () => ({
  Badge: defineComponent({
    props: ['label'],
    setup: (p) => () => h('span', { 'data-badge': p.label }, p.label),
  }),
  createResource: () => processingResource,
  usePageMeta: vi.fn(),
}))

vi.mock('@/boot/translation', () => ({
  translate: (msg: string, args?: unknown[]) =>
    args ? args.reduce<string>((acc, v, i) => acc.replace(`{${i}}`, String(v)), msg) : msg,
}))
vi.mock('@/utils/documentTitle', () => ({ appDocumentTitle: (t: string) => t }))

import AI from './AI.vue'

const apps: ReturnType<typeof createApp>[] = []

async function mountAI() {
  const root = document.createElement('div')
  document.body.append(root)
  const app = createApp(AI)
  apps.push(app)
  app.mount(root)
  await nextTick()
  return root
}

afterEach(() => {
  apps.splice(0).forEach((a) => a.unmount())
  document.body.replaceChildren()
  processingResource.data = { available: false, route: undefined }
})

describe('Studio AI Documents capability matrix', () => {
  it('preserves all four capability cards and reports 1 of 4 when processing workbench is unavailable', async () => {
    const root = await mountAI()
    expect(root.textContent).toContain('1 of 4 available')
    expect(root.textContent).toContain('Test-outline drafting')
    expect(root.textContent).toContain('Document parsing')
    expect(root.textContent).toContain('Standard interpretation')
    expect(root.textContent).toContain('Report conclusion drafting')
  })

  it('lights up Document parsing with workbench link when eligible', async () => {
    processingResource.data = {
      available: true,
      route: '/desk/wekona-documents/document-workbench',
    }
    const root = await mountAI()
    expect(root.textContent).toContain('2 of 4 available')
    const link = root.querySelector('a[href="/desk/wekona-documents/document-workbench"]')
    expect(link).not.toBeNull()
    expect(link?.textContent).toContain('Document parsing')
  })
})
