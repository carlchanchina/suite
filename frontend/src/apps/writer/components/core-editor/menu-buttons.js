import { translate as __ } from '@/boot/translation'
import { h, defineAsyncComponent } from 'vue'
import ManageFont from '@/apps/writer/components/ManageFont.vue'
import DropdownMenuGroup from '@/apps/writer/components/core-editor/DropdownMenuGroup.vue'
import {
  Bold,
  Italic,
  Strike,
  InsertLink,
  FontColor,
  AlignLeft,
  AlignCenter,
  AlignRight,
  BulletList,
  OrderedList,
  Blockquote,
  InlineCode,
  InsertImage,
  InsertVideo,
  InsertIframe,
  InsertTable,
  Paragraph,
  H1,
  H2,
  H3,
  H4,
  Separator,
} from 'frappe-ui/editor'

import LucidePaintRoller from '~icons/lucide/paint-roller'
import LucideBrushCleaning from '~icons/lucide/brush-cleaning'
import LucideSettings from '~icons/lucide/settings'
import LucideForm from '~icons/lucide/sticky-note'
import LucideAlignVerticalSpacingAround from '~icons/lucide/align-vertical-space-around'
import LucideHeading from '~icons/lucide/heading'
import LucideAlignLeft from '~icons/lucide/align-left'

const SpacingDialogAsync = defineAsyncComponent(() =>
  import('@/apps/writer/components/SpacingDialog.vue'),
)

const Underline = {
  label: __('Underline'),
  icon: 'lucide-underline',
  action: (e) => e.chain().focus().toggleUnderline().run(),
  isActive: (e) => e.isActive('underline'),
  isAvailable: (e) => !!e.can().toggleUnderline?.(),
}

const TaskListItem = {
  label: __('Task List'),
  icon: 'lucide-list-checks',
  action: (e) => e.chain().focus().toggleTaskList().run(),
  isActive: (e) => e.isActive('taskList'),
}

const TableOfContentsItem = {
  label: __('Table of Contents'),
  icon: 'lucide-table-of-contents',
  action: (e) => { e.commands.insertTableOfContentsNode(); return true },
  isAvailable: (e) => typeof e.commands.insertTableOfContentsNode === 'function',
}

const DedentList = {
  label: __('Dedent'),
  icon: 'lucide-indent-decrease',
  action: (e) => e.chain().focus().liftListItem('listItem').run(),
  isAvailable: (e) => e.can().liftListItem('listItem'),
}

const IndentList = {
  label: __('Indent'),
  icon: 'lucide-indent-increase',
  action: (e) => e.chain().focus().sinkListItem('listItem').run(),
  isAvailable: (e) => e.can().sinkListItem('listItem'),
}

// Dropdown group items
const headingItems = [
  { ...Paragraph, label: __('Paragraph') },
  { ...H1, label: __('Heading 1') },
  { ...H2, label: __('Heading 2') },
  { ...H3, label: __('Heading 3') },
  { ...H4, label: __('Heading 4') },
]
const alignItems = [
  { ...AlignLeft, label: __('Align Left') },
  { ...AlignCenter, label: __('Align Center') },
  { ...AlignRight, label: __('Align Right') },
]

export function buildMenuButtons({ editor, settings, isPainting, openSettings }) {
  return [
    // Heading type selector — dropdown group
    {
      label: __('Heading'),
      icon: LucideHeading,
      component: h(DropdownMenuGroup, {
        items: headingItems,
        defaultIcon: LucideHeading,
        defaultLabel: __('Heading'),
      }),
      action: () => {},
    },
    Separator,
    { ...Bold, label: __('Bold') },
    { ...Italic, label: __('Italic') },
    Underline,
    { ...Strike, label: __('Strike') },
    { ...InsertLink, label: __('Link') },
    { ...FontColor, label: __('Font Color') },
    // Alignment — dropdown group
    {
      label: __('Align'),
      icon: LucideAlignLeft,
      component: h(DropdownMenuGroup, {
        items: alignItems,
        defaultIcon: LucideAlignLeft,
        defaultLabel: __('Align'),
      }),
      action: () => {},
    },
    {
      label: __('Paint Styles'),
      icon: LucidePaintRoller,
      isActive: () => isPainting.value,
      action: (e) => {
        e.commands.focus()
        e.commands.storeStyles()
      },
    },
    {
      label: __('Clear formatting'),
      icon: LucideBrushCleaning,
      isActive: () => false,
      action: (e) => {
        e.commands.focus()
        e.commands.clearStyles()
        e.commands.cleanStyles()
      },
    },
    Separator,
    {
      label: __('FontOptions'),
      component: h(ManageFont, {
        editor,
        font_size: +settings.font_size || 15,
        font_family: settings.font_family || 'inter',
      }),
      action: () => {},
    },
    Separator,
    { ...BulletList, label: __('Bullet List') },
    { ...OrderedList, label: __('Ordered List') },
    TaskListItem,
    { ...Blockquote, label: __('Blockquote') },
    { ...InlineCode, label: __('Code') },
    Separator,
    { ...InsertImage, label: __('Image / Gallery') },
    { ...InsertVideo, label: __('Video') },
    { ...InsertIframe, label: __('Embed') },
    Separator,
    { ...InsertTable, label: __('Table') },
    TableOfContentsItem,
    Separator,
    {
      label: __('Page Break'),
      icon: LucideForm,
      action: (e) => e.commands.setPageBreak(),
    },
    {
      label: __('Custom Spacing'),
      icon: LucideAlignVerticalSpacingAround,
      component: h(SpacingDialogAsync, {
        settings,
        editor,
        icon: LucideAlignVerticalSpacingAround,
      }),
      action: () => {},
    },
    {
      icon: LucideSettings,
      label: __('Settings'),
      action: openSettings,
    },
    Separator,
    DedentList,
    IndentList,
  ]
}
