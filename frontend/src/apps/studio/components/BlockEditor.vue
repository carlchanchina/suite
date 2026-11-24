<script setup lang="ts">
/**
 * Block list editor for a Document Studio template.
 *
 * Blocks are a child table, and until now they could only be created through
 * the API — which meant the tokens a base DOCX asks for had no way to get a
 * block behind them. This component closes that gap: it lists the existing
 * blocks, edits them in place, and offers a one-click block for every token
 * the document references but nothing answers yet.
 *
 * It is a controlled component: it never mutates `blocks`, it emits a new
 * array, and the parent decides when to save.
 */
import { computed, ref } from 'vue'
import { Badge, Button, FormControl } from 'frappe-ui'
// frappe-ui marks this family experimental; mail already ships it, so it is
// the editor this build actually carries. The menu is narrowed to the tags
// the server sanitiser keeps (see suite/document_studio/richtext.py) -- an
// offered button whose markup gets stripped on print would be a lie.
import { TextEditor } from 'frappe-ui/experimental'
import { translate as __ } from '@/boot/translation'
import {
  BLOCK_TYPE_HINTS,
  type BlockOptions,
  type BlockRow,
  type BlockSource,
  blockFromToken,
  emptyBlock,
  humanLabel,
  tokensWithoutBlock,
} from '../blocks'

const props = defineProps<{
  blocks: BlockRow[]
  tokens?: string[]
  options?: BlockOptions | null
  mode?: string
  baseDocument?: boolean
}>()

const emit = defineEmits<{ 'update:blocks': [BlockRow[]] }>()

const expanded = ref(-1)
const fieldFilter = ref('')

// Kept out of the template: an inline `{{block:key}}` literal inside a Vue
// interpolation confuses the SFC tokenizer.
const blockKeyExample = '{{block:key}}'
const keyUsageHint = __('Used as {{block:key}} in the document.')

const missing = computed(() => tokensWithoutBlock(props.tokens, props.blocks))
const active = computed(() => (expanded.value >= 0 ? props.blocks[expanded.value] : null))

/** Menu items the server keeps. Anything else would print as plain text. */
const richMenu = [
  'Paragraph',
  'Separator',
  ['Bold', 'Italic', 'Underline', 'Strikethrough'],
  'Separator',
  ['Bullet List', 'Numbered List'],
]

/**
 * Blocks saved before this editor existed hold plain text. Feeding that
 * straight into the editor collapses every newline, so blank lines become
 * paragraphs and single ones become line breaks -- the shape the print path
 * gives them anyway.
 */
function toEditorHtml(content: unknown): string {
  const raw = String(content ?? '')
  if (!raw) return ''
  if (/<\/?[a-z][^>]*>/i.test(raw)) return raw
  return raw
    .split(/\n{2,}/)
    .map((paragraph) => {
      const escaped = paragraph
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/\n/g, '<br>')
      return `<p>${escaped}</p>`
    })
    .join('')
}

const typeOptions = computed(() =>
  (props.options?.block_types || ['fixed', 'fact', 'quote', 'ai', 'review']).map((type) => ({
    label: type,
    value: type,
    description: __(BLOCK_TYPE_HINTS[type] || ''),
  })),
)

const formatOptions = computed(() =>
  (props.options?.formats || ['text', 'date', 'datetime', 'number']).map((value) => ({
    label: value,
    value,
  })),
)

const sourceOptions = computed(() => [
  { label: __('No source'), value: '' },
  ...(props.options?.sources || []).map((source) => ({
    label: source.available ? source.doctype : `${source.doctype} (${__('unavailable')})`,
    value: source.doctype,
    disabled: !source.available,
  })),
])

const TYPE_THEME: Record<string, string> = {
  fixed: 'gray',
  fact: 'blue',
  quote: 'violet',
  ai: 'amber',
  review: 'red',
}

function toggle(index: number) {
  expanded.value = expanded.value === index ? -1 : index
  fieldFilter.value = ''
}

function patch(index: number, changes: Partial<BlockRow>) {
  emit(
    'update:blocks',
    props.blocks.map((row, position) => (position === index ? { ...row, ...changes } : row)),
  )
}

function setKey(index: number, value: string) {
  const row = props.blocks[index]
  const changes: Partial<BlockRow> = { key: String(value || '').trim() }
  // Only auto-fill the label while it is still the one we generated, so a
  // hand-written label is never overwritten by a later key edit.
  if (!row.label || row.label === humanLabel(row.key)) {
    changes.label = humanLabel(changes.key as string)
  }
  patch(index, changes)
}

function setType(index: number, value: string) {
  const row = props.blocks[index]
  const changes: Partial<BlockRow> = { block_type: value }
  if (value !== 'fact' && value !== 'quote') {
    changes.source_doctype = ''
    changes.source_field = ''
    changes.table_fields = ''
  }
  if (value !== 'fact') changes.table_fields = ''
  if (value !== 'fact' && value !== 'quote') changes.format = 'text'
  if (value === 'ai') changes.requires_review = 1
  else changes.ai_editable = 0
  patch(index, changes)
}

function setSourceDoctype(index: number, doctype: string) {
  const row = props.blocks[index]
  const keepField = row.source_field.startsWith(`${doctype}.`) || !row.source_field
  patch(index, {
    source_doctype: doctype,
    source_field: keepField ? row.source_field : '',
    table_fields: keepField ? row.table_fields : '',
  })
}

function addBlock(key = '') {
  const row = blockFromToken(key, props.options || null)
  emit('update:blocks', [...props.blocks, row])
  expanded.value = props.blocks.length
  fieldFilter.value = ''
}

function addAllMissing() {
  const rows = missing.value.map((key) => blockFromToken(key, props.options || null))
  emit('update:blocks', [...props.blocks, ...rows])
  expanded.value = props.blocks.length
}

function removeBlock(index: number) {
  emit(
    'update:blocks',
    props.blocks.filter((_, position) => position !== index),
  )
  if (expanded.value >= index) expanded.value = expanded.value - 1
}

function moveBlock(index: number, delta: number) {
  const target = index + delta
  if (target < 0 || target >= props.blocks.length) return
  const next = [...props.blocks]
  const [row] = next.splice(index, 1)
  next.splice(target, 0, row)
  emit('update:blocks', next)
  expanded.value = target
}

/** The source definition of the block currently being edited. */
const activeSource = computed<BlockSource | null>(
  () => props.options?.sources?.find((source) => source.doctype === active.value?.source_doctype) || null,
)

/** `items.item_name` → `items`; empty when the field is not a child field. */
const activeChildTable = computed(() => {
  const field = active.value?.source_field || ''
  return field.includes('.') ? field.split('.')[0] : ''
})

/** Parent fields plus `table.field` entries, filterable in the editor. */
const fieldChoices = computed(() => {
  const source = activeSource.value
  if (!source) return [] as { label: string; value: string; hint: string }[]
  const choices = (source.fields || []).map((field) => ({
    label: field.label || field.fieldname,
    value: field.fieldname,
    hint: field.fieldtype,
  }))
  for (const child of source.children || []) {
    if (!child.available || !child.parent_field) continue
    for (const field of child.fields || []) {
      choices.push({
        label: `${child.parent_field} · ${field.label || field.fieldname}`,
        value: `${child.parent_field}.${field.fieldname}`,
        hint: `${child.doctype} · ${field.fieldtype}`,
      })
    }
  }
  const needle = fieldFilter.value.trim().toLowerCase()
  if (!needle) return choices.slice(0, 12)
  return choices
    .filter(
      (choice) =>
        choice.value.toLowerCase().includes(needle) || choice.label.toLowerCase().includes(needle),
    )
    .slice(0, 40)
})

/** Columns selectable for a child-table fact block. */
const columnChoices = computed(() => {
  const source = activeSource.value
  const table = activeChildTable.value
  if (!source || !table) return [] as { label: string; value: string }[]
  const child = (source.children || []).find((item) => item.parent_field === table)
  if (!child?.available) return []
  return (child.fields || []).map((field) => ({
    label: field.label || field.fieldname,
    value: field.fieldname,
  }))
})

const activeColumns = computed(() =>
  String(active.value?.table_fields || '')
    .split(',')
    .map((column) => column.trim())
    .filter(Boolean),
)

function toggleColumn(fieldname: string) {
  if (expanded.value < 0) return
  const next = activeColumns.value.includes(fieldname)
    ? activeColumns.value.filter((column) => column !== fieldname)
    : [...activeColumns.value, fieldname]
  patch(expanded.value, { table_fields: next.join(',') })
}

function summary(row: BlockRow): string {
  if (row.block_type === 'fact' || row.block_type === 'quote') {
    if (!row.source_field) return __('Needs a source field')
    return `${row.source_doctype || '?'} · ${row.source_field}${
      row.table_fields ? ` (${row.table_fields})` : ''
    }`
  }
  const text = String(row.content || '').replace(/\s+/g, ' ').trim()
  if (!text) return row.block_type === 'ai' ? __('Needs an instruction') : __('No text yet')
  return text.length > 72 ? `${text.slice(0, 72)}…` : text
}

const needsSource = computed(
  () => active.value?.block_type === 'fact' || active.value?.block_type === 'quote',
)
</script>

<template>
  <section class="rounded-lg border border-outline-gray-2">
    <header class="flex items-center justify-between gap-3 border-b border-outline-gray-2 px-3 py-2">
      <div class="min-w-0">
        <p class="text-sm font-medium text-ink-gray-8">{{ __('Content blocks') }}</p>
        <p class="mt-0.5 text-xs text-ink-gray-5">
          <template v-if="baseDocument">
            {{ __('The base document decides the layout; each block fills its token.') }}
          </template>
          <template v-else>
            {{ __('Write each block into the body as') }}
            <code class="rounded bg-surface-gray-2 px-1 py-0.5">{{ blockKeyExample }}</code>
          </template>
          <span class="ml-1">{{ mode ? `${__('Mode')} ${mode} · ` : '' }}{{ blocks.length }} {{ __('blocks') }}</span>
        </p>
      </div>
      <Button :label="__('Add block')" @click="addBlock()" />
    </header>

    <div v-if="missing.length" class="border-b border-outline-gray-2 bg-surface-gray-1 px-3 py-2">
      <p class="text-xs text-ink-gray-7">
        {{ __('The document references these keys, but no block answers them yet:') }}
      </p>
      <div class="mt-1.5 flex flex-wrap items-center gap-1.5">
        <button
          v-for="key in missing"
          :key="key"
          type="button"
          class="rounded border border-outline-gray-3 bg-surface-white px-1.5 py-0.5 font-mono text-xs text-ink-gray-8 hover:border-outline-gray-5"
          :title="__('Create a block for this key')"
          @click="addBlock(key)"
        >
          + {{ key }}
        </button>
        <Button v-if="missing.length > 1" size="sm" :label="__('Create all')" @click="addAllMissing" />
      </div>
    </div>

    <ul v-if="blocks.length" class="divide-y divide-outline-gray-1">
      <li v-for="(row, index) in blocks" :key="index">
        <div class="flex items-center gap-2 px-3 py-2 hover:bg-surface-gray-1">
          <button
            type="button"
            class="flex h-6 w-6 shrink-0 items-center justify-center rounded text-xs text-ink-gray-5 hover:bg-surface-gray-2"
            :aria-label="__('Edit block')"
            @click="toggle(index)"
          >
            {{ expanded === index ? '▾' : '▸' }}
          </button>
          <code class="shrink-0 rounded bg-surface-gray-2 px-1 py-0.5 text-xs text-ink-gray-9">
            {{ row.key || __('no key') }}
          </code>
          <Badge :label="row.block_type" :theme="TYPE_THEME[row.block_type] || 'gray'" variant="subtle" />
          <span class="min-w-0 flex-1 truncate text-xs text-ink-gray-5">{{ summary(row) }}</span>
          <span class="flex shrink-0 items-center gap-0.5">
            <button
              type="button"
              class="h-6 w-6 rounded text-xs text-ink-gray-5 hover:bg-surface-gray-2 disabled:opacity-30"
              :disabled="index === 0"
              :aria-label="__('Move up')"
              @click="moveBlock(index, -1)"
            >
              ↑
            </button>
            <button
              type="button"
              class="h-6 w-6 rounded text-xs text-ink-gray-5 hover:bg-surface-gray-2 disabled:opacity-30"
              :disabled="index === blocks.length - 1"
              :aria-label="__('Move down')"
              @click="moveBlock(index, 1)"
            >
              ↓
            </button>
            <button
              type="button"
              class="h-6 w-6 rounded text-xs text-ink-gray-5 hover:bg-surface-gray-2 hover:text-ink-red-6"
              :aria-label="__('Remove block')"
              @click="removeBlock(index)"
            >
              ×
            </button>
          </span>
        </div>

        <div v-if="expanded === index" class="grid gap-3 border-t border-outline-gray-1 bg-surface-gray-1 px-3 py-3 sm:grid-cols-2">
          <FormControl
            :model-value="row.key"
            :label="__('Key')"
            :description="keyUsageHint"
            required
            @update:model-value="(value: string) => setKey(index, value)"
          />
          <FormControl
            :model-value="row.block_type"
            type="select"
            :label="__('Type')"
            :options="typeOptions"
            :description="__(BLOCK_TYPE_HINTS[row.block_type] || '')"
            @update:model-value="(value: string) => setType(index, value)"
          />
          <FormControl
            :model-value="row.label"
            :label="__('Label')"
            :description="__('Shown to reviewers, not printed.')"
            @update:model-value="(value: string) => patch(index, { label: value })"
          />

          <template v-if="needsSource">
            <FormControl
              :model-value="row.source_doctype"
              type="select"
              :label="__('Source doctype')"
              :options="sourceOptions"
              @update:model-value="(value: string) => setSourceDoctype(index, value)"
            />
            <div class="grid gap-1.5">
              <FormControl
                :model-value="row.source_field"
                :label="__('Source field')"
                :description="__('Child table values use table.field.')"
                @update:model-value="(value: string) => patch(index, { source_field: value })"
              />
              <input
                v-if="activeSource"
                v-model="fieldFilter"
                type="text"
                class="w-full rounded border border-outline-gray-2 bg-surface-white px-2 py-1 text-xs text-ink-gray-8"
                :placeholder="__('Filter fields…')"
              />
              <div v-if="activeSource" class="flex max-h-24 flex-wrap gap-1 overflow-y-auto">
                <button
                  v-for="choice in fieldChoices"
                  :key="choice.value"
                  type="button"
                  class="rounded border px-1.5 py-0.5 text-xs"
                  :class="
                    row.source_field === choice.value
                      ? 'border-outline-gray-5 bg-surface-gray-3 text-ink-gray-9'
                      : 'border-outline-gray-2 bg-surface-white text-ink-gray-7 hover:border-outline-gray-4'
                  "
                  :title="`${choice.value} · ${choice.hint}`"
                  @click="patch(index, { source_field: choice.value })"
                >
                  {{ choice.label }}
                </button>
              </div>
              <p v-else-if="!row.source_doctype" class="text-xs text-ink-gray-5">
                {{ __('Pick a source doctype to choose a field.') }}
              </p>
            </div>

            <FormControl
              v-if="row.block_type === 'fact' || row.block_type === 'quote'"
              :model-value="row.format"
              type="select"
              :label="__('Format')"
              :options="formatOptions"
              @update:model-value="(value: string) => patch(index, { format: value })"
            />
            <FormControl
              :model-value="row.permlevel"
              type="number"
              :label="__('Permlevel')"
              :description="__('Blocks above your permission level stay hidden.')"
              @update:model-value="(value: string) => patch(index, { permlevel: Number(value) || 0 })"
            />

            <div v-if="columnChoices.length" class="grid gap-1.5 sm:col-span-2">
              <p class="text-xs font-medium text-ink-gray-7">
                {{ __('Render as a table with these columns') }}
              </p>
              <div class="flex flex-wrap gap-1">
                <button
                  v-for="column in columnChoices"
                  :key="column.value"
                  type="button"
                  class="rounded border px-1.5 py-0.5 text-xs"
                  :class="
                    activeColumns.includes(column.value)
                      ? 'border-outline-gray-5 bg-surface-gray-3 text-ink-gray-9'
                      : 'border-outline-gray-2 bg-surface-white text-ink-gray-7 hover:border-outline-gray-4'
                  "
                  @click="toggleColumn(column.value)"
                >
                  {{ column.label }}
                </button>
              </div>
              <p class="text-xs text-ink-gray-5">
                {{ __('Leave empty to print the value inline instead of a table.') }}
              </p>
            </div>
          </template>

          <div class="grid gap-3 sm:col-span-2 sm:grid-cols-2">
            <div v-if="row.block_type === 'fixed'" class="flex flex-col gap-1.5">
              <label class="block text-xs text-ink-gray-5">{{ __('Text') }}</label>
              <TextEditor
                :content="toEditorHtml(row.content)"
                :fixed-menu="richMenu"
                :placeholder="__('Write this clause here')"
                editor-class="prose-sm min-h-[6rem] max-w-none rounded-b-6 border border-t-0 border-outline-gray-2 p-2"
                @change="(value: string) => patch(index, { content: value })"
              />
              <p class="text-xs text-ink-gray-5">
                {{
                  __(
                    'Bold, italic and lists are kept; anything else is stripped when the document prints.',
                  )
                }}
              </p>
            </div>
            <FormControl
              v-else
              :model-value="row.content"
              type="textarea"
              :rows="3"
              :label="
                row.block_type === 'ai'
                  ? __('Instruction for the model')
                  : row.block_type === 'review'
                    ? __('What the reviewer must check')
                    : __('Text')
              "
              :description="
                row.block_type === 'fact' || row.block_type === 'quote'
                  ? __('Only used when the source value is empty.')
                  : ''
              "
              @update:model-value="(value: string) => patch(index, { content: value })"
            />
            <div class="grid content-start gap-3">
              <template v-if="row.block_type === 'ai'">
                <FormControl
                  :model-value="row.max_chars"
                  type="number"
                  :label="__('Max characters')"
                  @update:model-value="(value: string) => patch(index, { max_chars: Number(value) || 600 })"
                />
                <FormControl
                  :model-value="row.ai_editable"
                  type="checkbox"
                  :label="__('Allow the model to write this block')"
                  @update:model-value="(value: boolean) => patch(index, { ai_editable: value ? 1 : 0 })"
                />
              </template>
              <FormControl
                :model-value="row.requires_review"
                type="checkbox"
                :label="__('Requires human review')"
                :description="
                  row.block_type === 'ai' ? __('Always on for AI blocks.') : ''
                "
                :disabled="row.block_type === 'ai'"
                @update:model-value="(value: boolean) => patch(index, { requires_review: value ? 1 : 0 })"
              />
            </div>
          </div>
        </div>
      </li>
    </ul>

    <p v-else class="px-3 py-4 text-xs text-ink-gray-5">
      {{ __('No blocks yet. Add one, or create the keys the document asks for.') }}
    </p>
  </section>
</template>
