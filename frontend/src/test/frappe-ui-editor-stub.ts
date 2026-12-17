// The `frappe-ui` alias in vitest.config.ts also matches `frappe-ui/editor`, which would
// resolve to a path under the recorder stub. Tests that mount components importing from it
// get this instead, and vi.mock('frappe-ui/editor', ...) replaces it as needed.
import { defineComponent, h } from 'vue'

const stub = defineComponent({ render: () => h('div') })

export const Editor = stub
export const EditorFixedMenu = stub
export const EditorBubbleMenu = stub
export const EditorTableMenu = stub
export const EditorDropZone = stub
export const EditorContent = stub
export const RichTextKit = { configure: () => ({}) }
