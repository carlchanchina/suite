import { createApp, defineComponent, h } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

const route = vi.hoisted(() => ({ query: {} as Record<string, unknown> }))

vi.mock('vue-router', () => ({
  useRoute: () => route,
  useRouter: () => ({ push: vi.fn() }),
}))
vi.mock('frappe-ui', () => ({
  Badge: defineComponent({
    props: ['label'],
    setup: (props) => () => h('span', props.label),
  }),
  Button: defineComponent({
    props: ['label'],
    setup: (props, { attrs }) => () => h('button', attrs, props.label),
  }),
  Icon: defineComponent({
    props: ['name'],
    setup: (props) => () => h('i', { 'data-icon': props.name }),
  }),
  createResource: () => ({
    data: null,
    loading: false,
    fetch: vi.fn(),
  }),
  usePageMeta: vi.fn(),
}))
vi.mock('@/boot/translation', () => ({ translate: (text: string) => text }))
vi.mock('@/utils/documentTitle', () => ({ appDocumentTitle: (title: string) => title }))

import Home from './Home.vue'

const RouterLink = defineComponent({
  props: ['to'],
  setup(props, { slots }) {
    return () =>
      h(
        'a',
        { 'data-to': typeof props.to === 'string' ? props.to : JSON.stringify(props.to) },
        slots.default?.(),
      )
  },
})

const apps: ReturnType<typeof createApp>[] = []

function mount() {
  const root = document.createElement('div')
  const app = createApp(Home)
  app.component('RouterLink', RouterLink)
  apps.push(app)
  app.mount(root)
  return root
}

afterEach(() => {
  apps.splice(0).forEach((app) => app.unmount())
  route.query = {}
  document.body.replaceChildren()
})

describe('Studio workbench return to Drive', () => {
  it('offers a safe Drive visit a way back to the same location', () => {
    route.query = { from: 'drive', returnTo: '/drive/d/folder-1?view=grid' }
    const root = mount()
    const back = root.querySelector('a[data-to="/drive/d/folder-1?view=grid"]')
    expect(back?.textContent).toContain('Back to Drive')
  })

  it('shows no return link for a plain Studio visit', () => {
    const root = mount()
    expect(root.textContent).not.toContain('Back to Drive')
  })

  it('does not turn a crafted returnTo into an off-app link', () => {
    route.query = { from: 'drive', returnTo: 'https://example.test/drive' }
    const root = mount()
    expect(root.textContent).not.toContain('Back to Drive')
    expect(root.querySelector('a[data-to*="example.test"]')).toBeNull()
  })
})
