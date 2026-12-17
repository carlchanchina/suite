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
  refreshed: new Array<string | undefined>(),
  roleByToken: new Map<string, number>(),
  refuse: false,
  states: new Array<{ value: string }>(),
  mounts: 0,
  unmounts: 0,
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
      const token = drive.remembered.at(-1)
      const access = ref<{ role?: number }>({
        role: (token && drive.roleByToken.get(token)) ?? 40,
      })
      drive.states.push(state)
      return fromPartial<DocumentSession>({
        nodeId: node,
        state,
        access,
        refreshAccess: async (nextToken?: string | null) => {
          drive.refreshed.push(nextToken ?? undefined)
          const role = nextToken ? drive.roleByToken.get(nextToken) : undefined
          if (role !== undefined) access.value = { role }
        },
        dispose: () => (drive.disposed += 1),
      })
    },
  }
})
const dropdownOptions = vi.hoisted(() => ({
  latest: new Array<{ label: string; onClick: () => void }>(),
}))
vi.mock('@/platform/feedback', async () => {
  const { defineComponent, h } = await import('vue')
  return {
    Dropdown: defineComponent({
      props: ['options'],
      setup(props, { slots }) {
        return () => {
          if (Array.isArray(props.options)) dropdownOptions.latest = props.options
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

afterEach(async () => {
  app?.unmount()
  app = null
  await nextTick()
  Object.defineProperty(document, 'fullscreenElement', { configurable: true, value: null })
  Object.assign(drive, {
    opened: [],
    disposed: 0,
    remembered: [],
    refreshed: [],
    roleByToken: new Map(),
    refuse: false,
    states: [],
    mounts: 0,
    unmounts: 0,
  })
})

function mounted(
  share: ContentShare,
  options: { pinned?: boolean; interactive?: boolean; grid?: GridLayout } = {},
) {
  const props = reactive({
    share,
    pinned: options.pinned ?? true,
    interactive: options.interactive ?? true,
  })
  const root = document.createElement('div')
  app = createApp({
    setup() {
      if (options.grid) provideMeetingStage(fromPartial({ grid: options.grid }))
      return () => h(ContentShareTile, props)
    },
  })
  app.provide(DOCUMENT_TYPES_KEY, [
    fromPartial({
      contentDoctype: 'Writer Document',
      focusable: true,
      loadSurface: async () => ({
        props: ['session', 'follow'],
        emits: ['update:follow'],
        mounted() {
          drive.mounts += 1
        },
        unmounted() {
          drive.unmounts += 1
        },
        render(this: {
          session: DocumentSession
          follow: string | null
          $emit: (event: string, value: unknown) => void
        }) {
          const editable = (this.session.access?.value.role ?? 0) >= 40
          return h('div', {
            'data-surface': this.session.nodeId,
            'data-editable': String(editable),
            'data-follow': this.follow ?? '',
            onClick: () => this.$emit('update:follow', null),
          })
        },
      }),
    }),
  ])
  app.mount(root)
  return { props, root }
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
  it('switches view and edit and rotates the link in place without remounting or disposing the session', async () => {
    drive.roleByToken = new Map([
      ['token-1', 40],
      ['token-2', 10],
      ['token-3', 10],
      ['token-4', 40],
    ])
    const { props, root } = mounted(shared())
    await settle()
    const surfaceEl = root.querySelector<HTMLElement>('[data-surface="node-1"]')!
    expect(surfaceEl.dataset.editable).toBe('true')
    expect(surfaceEl.dataset.follow).toBe('ana@example.com')

    surfaceEl.click()
    await settle()
    expect(surfaceEl.dataset.follow).toBe('')

    props.share = shared({ version: 2, role: 'view', token: 'token-2' })
    await settle()
    expect([
      drive.opened,
      drive.disposed,
      drive.mounts,
      drive.unmounts,
      drive.remembered.at(-1),
      drive.refreshed,
    ]).toEqual([['node-1'], 0, 1, 0, 'token-2', ['token-2']])
    expect(root.querySelector('[data-surface="node-1"]')).toBe(surfaceEl)
    expect(root.querySelector('[aria-label="Opening document"]')).toBeNull()
    expect(surfaceEl.dataset.editable).toBe('false')
    expect(surfaceEl.dataset.follow).toBe('')

    props.share = shared({ version: 3, role: 'view', token: 'token-3' })
    await settle()
    expect([drive.opened, drive.disposed, drive.mounts, drive.refreshed]).toEqual([
      ['node-1'],
      0,
      1,
      ['token-2', 'token-3'],
    ])
    expect(surfaceEl.dataset.editable).toBe('false')

    props.share = shared({ version: 4, role: 'edit', token: 'token-4' })
    await settle()
    expect([drive.opened, drive.disposed, drive.mounts, drive.unmounts, drive.refreshed]).toEqual([
      ['node-1'],
      0,
      1,
      0,
      ['token-2', 'token-3', 'token-4'],
    ])
    expect(root.querySelector('[data-surface="node-1"]')).toBe(surfaceEl)
    expect(surfaceEl.dataset.editable).toBe('true')
    expect(surfaceEl.dataset.follow).toBe('')
  })

  it('reopens the document when the shared node changes', async () => {
    const { props, root } = mounted(shared())
    await settle()
    const first = root.querySelector('[data-surface="node-1"]')
    expect(first).not.toBeNull()

    props.share = shared({ name: 'share-2', node: 'node-2', token: 'token-2' })
    await settle()
    expect([drive.opened, drive.disposed, drive.mounts, drive.unmounts]).toEqual([
      ['node-1', 'node-2'],
      1,
      2,
      1,
    ])
    expect(root.querySelector('[data-surface="node-2"]')).not.toBeNull()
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
})
