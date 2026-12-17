import { createApp, defineComponent, h } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

const { capturedConfig } = vi.hoisted(() => ({ capturedConfig: [] as any[] }))

vi.mock('frappe-ui/editor', async () => {
  const { defineComponent, h } = await import('vue')
  return {
    RichTextKit: {
      configure: (options: Record<string, unknown>) => {
        capturedConfig.push(options)
        return { name: 'richTextKit', options }
      },
    },
    Editor: defineComponent({
      setup(_, { slots }) {
        return () => h('div', slots.default?.({ editor: null }))
      },
    }),
    EditorFixedMenu: defineComponent({ setup: () => () => h('div') }),
    EditorBubbleMenu: defineComponent({ setup: () => () => h('div') }),
    EditorTableMenu: defineComponent({ setup: () => () => h('div') }),
    EditorDropZone: defineComponent({
      setup(_, { slots }) {
        return () => h('div', slots.default?.())
      },
    }),
    EditorContent: defineComponent({ setup: () => () => h('div') }),
  }
})

vi.mock('frappe-ui', async () => {
  const { defineComponent, h } = await import('vue')
  const stub = { setup: () => () => h('div') }
  return {
    Button: defineComponent(stub),
    Dropdown: defineComponent({
      setup(_, { slots }) {
        return () => h('div', slots.default?.())
      },
    }),
    toast: { error: vi.fn(), success: vi.fn(), warning: vi.fn() },
    useFileUpload: () => ({ upload: vi.fn() }),
  }
})

vi.mock('@/boot/translation', () => ({ translate: (text: string) => text }))
vi.mock('@/boot/session', () => ({
  useSessionStore: () => ({ user: 'carl@example.com' }),
}))
vi.mock('@/stores/root', () => ({
  useRootStore: () => ({ paletteOpen: false }),
}))
vi.mock('@/apps/drive/sdk', () => ({
  rename: { submit: vi.fn() },
  allUsers: { data: [] },
}))
vi.mock('@/apps/writer/emitter', () => ({
  default: { on: vi.fn(), off: vi.fn(), emit: vi.fn() },
}))
vi.mock('@/apps/writer/utils', () => ({
  COMMON_EXTENSIONS: [],
  isModKey: () => false,
  printDoc: vi.fn(),
  updateURLSlug: vi.fn(),
}))
vi.mock('@/apps/writer/utils/typography', () => ({
  cssLineHeight: () => '1.5',
}))
vi.mock('@/apps/writer/extensions/core-editor', () => ({
  CoreEditorExtension: { name: 'core-editor' },
}))
vi.mock('@/apps/writer/extensions/page-break', () => ({
  PageBreakExtension: { name: 'page-break' },
}))
vi.mock('@/apps/writer/extensions/clean-styles', () => ({
  default: { configure: () => ({ name: 'clean-styles' }) },
}))
vi.mock('@/apps/writer/extensions/media-download', () => ({
  default: { name: 'media-download' },
}))
vi.mock('@/apps/writer/extensions/old-comment', () => ({
  default: { configure: () => ({ name: 'old-comment' }) },
}))
vi.mock('@/apps/writer/extensions/tabs', () => ({
  TabsExtension: { name: 'tabs' },
}))
vi.mock('@/apps/writer/extensions/tab-trailing-node', () => ({
  default: { name: 'tab-trailing-node' },
}))
vi.mock('@/apps/writer/extensions/join-adjacent-lists', () => ({
  JoinAdjacentLists: { name: 'join-adjacent-lists' },
}))
vi.mock('@/apps/writer/extensions/comments', () => ({
  CommentExtension: { configure: () => ({ name: 'comments' }) },
  rebuild: vi.fn(),
}))
vi.mock('@tiptap/pm/state', () => ({
  TextSelection: { create: vi.fn() },
}))
vi.mock('@tiptap/extensions', () => ({
  CharacterCount: { name: 'character-count' },
  Selection: { name: 'selection' },
}))
vi.mock('@tiptap/extension-table-of-contents', () => ({
  default: { configure: () => ({ name: 'toc' }) },
  getHierarchicalIndexes: vi.fn(),
}))
vi.mock('@vueuse/core', () => ({ onKeyDown: vi.fn() }))
vi.mock('uuid', () => ({ v4: () => 'test-uuid' }))
vi.mock('./FloatingComments.vue', () => ({
  default: { render: () => null },
}))
vi.mock('./ToC.vue', () => ({ default: { render: () => null } }))
vi.mock('./ToCMobile.vue', () => ({ default: { render: () => null } }))
vi.mock('./core-editor/menu-buttons', () => ({
  buildMenuButtons: () => [],
}))
vi.mock('./core-editor/bubble-menu', () => ({
  bubbleMenuOptions: () => ({}),
}))

import CoreEditor from './CoreEditor.vue'

const apps: ReturnType<typeof createApp>[] = []

afterEach(() => {
  apps.splice(0).forEach((app) => app.unmount())
  document.body.replaceChildren()
  capturedConfig.length = 0
})

describe('CoreEditor extensions', () => {
  it('opts into styleClipboard so the paintable selection storage exists', () => {
    const root = document.createElement('div')
    document.body.append(root)
    const app = createApp({
      render: () =>
        h(CoreEditor, {
          file: { doc: { name: 'doc-1', file_name: 'Untitled Document' } },
          document: { newVersion: { submit: vi.fn() } },
          settings: {},
          rawContent: '',
        }),
    })
    apps.push(app)
    app.mount(root)

    expect(capturedConfig).toHaveLength(1)
    expect(capturedConfig[0].styleClipboard).toEqual({})
  })
})
