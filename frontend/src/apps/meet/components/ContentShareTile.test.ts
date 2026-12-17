import { fromPartial } from '@total-typescript/shoehorn'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, reactive, ref, type App } from 'vue'

import type { DocumentSession } from '@/apps/drive'
import { DOCUMENT_TYPES_KEY } from '@/platform/contracts'
import { TransportError } from '@/platform/transport'

import type { ContentShare } from '../composables/useContentShare'
import { useGridLayout, type GridLayout } from '../composables/useGridLayout'
import { provideMeetingStage } from '../composables/useMeetingStage'
import ContentShareTile from './ContentShareTile.vue'

const drive = vi.hoisted(() => ({
  opened: new Array<string>(),
  disposed: 0,
  remembered: new Array<string>(),
  refuse: false,
  states: new Array<{ value: string }>(),
}))

vi.mock('@/apps/drive', async () => {
  const { ref } = await import('vue')
  return {
    driveNodeRoute: (node: string) => ({ path: `/d/${node}` }),
    rememberDriveLink: (token: string) => drive.remembered.push(token),
    openDocumentSession: async (node: string) => {
      drive.opened.push(node)
      if (drive.refuse) {
        throw new TransportError({ type: 'DriveNotFound', message: 'no', status: 404 })
      }
      const state = ref<string>('Active')
      drive.states.push(state)
      return fromPartial<DocumentSession>({
        nodeId: node,
        state,
        dispose: () => (drive.disposed += 1),
      })
    },
  }
})
const dropdownOptions = vi.hoisted(() => ({
  latest: new Array<{ label: string; onClick: () => void }>(),
  all: new Array<Array<{ label: string; onClick: () => void }>>(),
}))
vi.mock('@/platform/feedback', async () => {
  const { defineComponent, h } = await import('vue')
  return {
    Dropdown: defineComponent({
      props: ['options'],
      setup(props, { slots }) {
        return () => {
          if (Array.isArray(props.options)) {
            dropdownOptions.latest = props.options
            dropdownOptions.all.push(props.options)
          }
          return h('div', { 'data-dropdown': '' }, slots.default?.())
        }
      },
    }),
    toast: { error: vi.fn() },
  }
})
vi.mock('../composables/useContentShare', () => ({
  useContentShare: () => focus.controller,
}))
vi.mock('../composables/useE2EEState', () => ({
  useE2EEState: () => ({ isContextReady: ref(false) }),
}))

const focus = vi.hoisted(() => ({
  controller: {
    isSharer: { value: false },
    canStop: { value: false },
  },
}))

let app: App | null = null

afterEach(() => {
  app?.unmount()
  app = null
  dropdownOptions.all = []
  Object.defineProperty(document, 'fullscreenElement', { configurable: true, value: null })
  Object.assign(drive, { opened: [], disposed: 0, remembered: [], refuse: false, states: [] })
})

function mounted(
  share: ContentShare,
  options: {
    pinned?: boolean
    interactive?: boolean
    grid?: GridLayout
    participants?: Record<string, { user_id: string; user_name: string; is_guest?: boolean }>
  } = {},
) {
  const props = reactive({
    share,
    pinned: options.pinned ?? true,
    interactive: options.interactive ?? true,
  })
  const root = document.createElement('div')
  app = createApp({
    setup() {
      if (options.grid || options.participants) {
        provideMeetingStage(
          fromPartial({
            grid: options.grid,
            participants: ref(options.participants ?? {}),
          }),
        )
      }
      return () => h(ContentShareTile, props)
    },
  })
  const followed: Array<string | null> = []
  app.provide(DOCUMENT_TYPES_KEY, [
    fromPartial({
      contentDoctype: 'Writer Document',
      focusable: true,
      loadSurface: async () => ({
        props: ['follow'],
        setup: (surfaceProps: { follow?: string | null }) => () => {
          followed.push(surfaceProps.follow ?? null)
          return h('div', { 'data-surface': '', 'data-follow': surfaceProps.follow ?? '' })
        },
      }),
    }),
  ])
  app.mount(root)
  return { props, root, followed }
}

const settle = async () => {
  for (let tick = 0; tick < 5; tick++) await nextTick()
}

function shared(changes: Partial<ContentShare> = {}): ContentShare {
  return {
    name: 'share-1',
    version: 1,
    sharer: 'ana@example.com',
    sharer_name: 'Ana',
    node: 'node-1',
    content_doctype: 'Writer Document',
    title: 'Agenda',
    role: 'edit',
    granted: true,
    token: 'token-1',
    ...changes,
  }
}

describe('a shared document on the stage', () => {
  it('reopens the document when the link rotates or the role changes without rotation', async () => {
    const { props } = mounted(shared())
    await settle()
    expect(drive.opened).toEqual(['node-1'])

    props.share = shared({ version: 2, token: 'token-2' })
    await settle()
    expect([drive.opened, drive.remembered.at(-1), drive.disposed]).toEqual([
      ['node-1', 'node-1'],
      'token-2',
      1,
    ])

    props.share = shared({ version: 3, token: 'token-2', role: 'view' })
    await settle()
    expect([drive.opened, drive.remembered.at(-1), drive.disposed]).toEqual([
      ['node-1', 'node-1', 'node-1'],
      'token-2',
      2,
    ])
  })

  it('tries again once a link arrives for a document it could not open', async () => {
    drive.refuse = true
    const { props, root } = mounted(shared({ granted: false, token: null }))
    await settle()
    expect(root.textContent).toContain('Ask Ana for access')

    drive.refuse = false
    props.share = shared({ version: 2 })
    await settle()
    expect(root.querySelector('[data-surface]')).not.toBeNull()
  })

  it('opens again when the first link arrives after an open session becomes refused', async () => {
    const { props } = mounted(shared({ granted: false, token: null }))
    await settle()
    expect(drive.opened).toEqual(['node-1'])
    drive.states[0]!.value = 'Refused'

    props.share = shared({ version: 2, granted: true, token: 'token-1' })
    await settle()

    expect([drive.opened, drive.remembered]).toEqual([['node-1', 'node-1'], ['token-1']])
  })

  it('marks only the document body, not the tile header, as the document surface', async () => {
    const { root } = mounted(shared())
    await settle()
    const region = root.querySelector('[data-content-share-document]')
    expect(region).not.toBeNull()
    expect(region?.contains(root.querySelector('button[aria-label="More actions"]'))).toBe(false)
    expect(root.querySelector('[data-content-share]')?.contains(region!)).toBe(true)
  })

  it('pins and unpins the document and toggles native fullscreen via the overflow menu', async () => {
    const grid = useGridLayout()
    grid.resetGridLayout()
    const { root } = mounted(shared(), { pinned: false, grid })
    await settle()
    expect(root.querySelector('[inert]')).not.toBeNull()

    root.querySelector<HTMLButtonElement>('button[aria-label="Pin document"]')!.click()
    await settle()
    expect(grid.pinnedTiles.value).toEqual([{ type: 'content', id: 'share-1' }])
    expect(root.querySelector('[inert]')).toBeNull()
    expect(root.querySelector('button[aria-label="More actions"]')).not.toBeNull()

    const tile = root.querySelector<HTMLElement>('[data-content-share="share-1"]')!
    const setFullscreen = (el: Element | null) => {
      Object.defineProperty(document, 'fullscreenElement', { configurable: true, value: el })
      document.dispatchEvent(new Event('fullscreenchange'))
    }
    const requestFullscreen = vi.fn(async () => setFullscreen(tile))
    const exitFullscreen = vi.fn(async () => setFullscreen(null))
    tile.requestFullscreen = requestFullscreen
    document.exitFullscreen = exitFullscreen

    const action = (label: string) => dropdownOptions.latest.find((o) => o.label === label)!
    action('Fullscreen').onClick()
    await settle()
    expect(requestFullscreen).toHaveBeenCalledTimes(1)
    expect(root.querySelector('button[aria-label="More actions"]')).toBeNull()
    const exitButton = root.querySelector<HTMLButtonElement>('button[label="Exit fullscreen"]')
    expect(exitButton).not.toBeNull()

    exitButton!.click()
    await settle()
    expect(exitFullscreen).toHaveBeenCalledTimes(1)
    expect(root.querySelector('button[aria-label="More actions"]')).not.toBeNull()

    action('Unpin document').onClick()
    await settle()
    expect(grid.pinnedTiles.value).toEqual([])
    expect(root.querySelector('[inert]')).not.toBeNull()
  })

  it('defaults to following the sharer and lets any signed-in participant be followed from their avatar', async () => {
    const { root } = mounted(shared(), {
      participants: {
        'ana@example.com': { user_id: 'ana@example.com', user_name: 'Ana' },
        'bob@example.com': { user_id: 'bob@example.com', user_name: 'Bob' },
        'guest-1': { user_id: 'guest-1', user_name: 'Guest', is_guest: true },
      },
    })
    await settle()
    const follow = () => root.querySelector('[data-surface]')?.getAttribute('data-follow')
    const avatar = (label: string) =>
      root.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)
    expect(root.textContent).not.toContain('is sharing')
    expect(root.textContent).not.toContain('Can edit')
    expect(root.textContent).not.toContain('Following')
    expect(follow()).toBe('ana@example.com')
    expect(avatar('Stop following Ana')?.getAttribute('aria-pressed')).toBe('true')
    expect(avatar('Follow Guest')).toBeNull()

    avatar('Follow Bob')!.click()
    await settle()
    expect(follow()).toBe('bob@example.com')
    expect(avatar('Follow Ana')?.getAttribute('aria-pressed')).toBe('false')

    avatar('Stop following Bob')!.click()
    await settle()
    expect(follow()).toBe('')
  })

  it('keeps extra participants in a compact overflow menu and surfaces whoever is followed', async () => {
    const people = ['Ana', 'Bob', 'Cy', 'Dee', 'Eve']
    const { root } = mounted(shared(), {
      participants: Object.fromEntries(
        people.map((name) => {
          const id = `${name.toLowerCase()}@example.com`
          return [id, { user_id: id, user_name: name }]
        }),
      ),
    })
    await settle()
    const shown = () =>
      [...root.querySelectorAll('[role="group"] button[aria-pressed]')].map((b) =>
        b.getAttribute('aria-label'),
      )
    expect(shown()).toEqual(['Stop following Ana', 'Follow Bob', 'Follow Cy'])
    const overflow = root.querySelector('button[aria-label="Follow someone else"]')
    expect(overflow?.textContent?.trim()).toBe('+2')

    const menu = dropdownOptions.all.find((opts) => opts.some((o) => o.label === 'Eve'))!
    expect(menu.map((o) => o.label)).toEqual(['Dee', 'Eve'])
    menu.find((o) => o.label === 'Eve')!.onClick()
    await settle()
    expect(root.querySelector('[data-surface]')?.getAttribute('data-follow')).toBe(
      'eve@example.com',
    )
    expect(shown()).toEqual(['Follow Ana', 'Follow Bob', 'Stop following Eve'])
  })
})
