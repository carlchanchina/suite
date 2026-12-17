import { createApp, defineComponent, h, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/boot/translation', () => ({ translate: (text: string) => text }))
vi.mock('@vueuse/core', () => ({ onKeyDown: vi.fn() }))
vi.mock('../js/utils', () => ({ formatDate: (value: string) => value }))
vi.mock('frappe-ui', () => ({
  Dialog: defineComponent({
    setup(_, { slots }) {
      return () => h('div', [slots.title?.(), slots.default?.()])
    },
  }),
  Button: defineComponent({
    setup(_, { attrs, slots }) {
      return () => h('button', attrs, slots.default?.())
    },
  }),
  Skeleton: defineComponent({ setup: () => () => h('div') }),
  createResource: (options: { url: string }) => ({
    data: options.url.includes('get_general_access')
      ? { type: 'restricted' }
      : [],
  }),
}))

import InfoDialog from './InfoDialog.vue'

const entity = {
  name: 'file-1',
  file_name: 'acceptance.pdf',
  owner: 'carl@example.com',
  file_type: 'PDF',
  file_size: 123,
  file_size_pretty: '123 B',
  modified: '2026-12-17',
  creation: '2026-12-17',
  share: 1,
}

const apps: ReturnType<typeof createApp>[] = []

function mountDialog(options: {
  props?: Record<string, unknown>
  injectedEmitter?: { emit: ReturnType<typeof vi.fn> }
}) {
  const root = document.createElement('div')
  document.body.append(root)
  const app = createApp({
    render: () => h(InfoDialog, { entity, ...options.props }),
  })
  if (options.injectedEmitter) app.provide('emitter', options.injectedEmitter)
  apps.push(app)
  app.mount(root)
  return root
}

afterEach(() => {
  apps.splice(0).forEach((app) => app.unmount())
  document.body.replaceChildren()
})

describe('InfoDialog actions', () => {
  it('falls back to the injected Drive emitter when no emitter prop is passed', async () => {
    const emitter = { emit: vi.fn() }
    const root = mountDialog({ injectedEmitter: emitter })
    await nextTick()

    root.querySelector('h3')?.click()
    expect(emitter.emit).toHaveBeenCalledWith('rename')

    const manage = Array.from(root.querySelectorAll('button')).find(
      (button) => button.textContent?.trim() === 'Manage',
    )
    manage?.click()
    expect(emitter.emit).toHaveBeenCalledWith('share')
  })

  it('keeps an explicitly passed emitter ahead of the injected one', async () => {
    const explicit = { emit: vi.fn() }
    const injected = { emit: vi.fn() }
    const root = mountDialog({
      props: { emitter: explicit },
      injectedEmitter: injected,
    })
    await nextTick()

    root.querySelector('h3')?.click()
    const manage = Array.from(root.querySelectorAll('button')).find(
      (button) => button.textContent?.trim() === 'Manage',
    )
    manage?.click()

    expect(explicit.emit).toHaveBeenCalledWith('rename')
    expect(explicit.emit).toHaveBeenCalledWith('share')
    expect(injected.emit).not.toHaveBeenCalled()
  })
})
