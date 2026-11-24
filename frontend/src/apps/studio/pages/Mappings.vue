<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import {
  Badge,
  Button,
  Dialog,
  FormControl,
  createResource,
  usePageMeta,
} from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { appDocumentTitle } from '@/utils/documentTitle'
import { extractPlaceholderNames } from '../placeholders'

/**
 * Data mappings — the Document Studio list + editor for `DS Data Mapping`
 * documents, through the whitelisted `suite.document_studio.api.*` methods.
 */
interface MappingRow {
  name: string
  title: string
  template: string
  data_source: string
  fields?: MappingField[] | null
}
interface MappingField {
  placeholder: string
  source_field: string
  format?: string | null
  default_value?: string | null
}
interface TemplateRow {
  name: string
  title: string
  placeholders?: string[] | null
  content?: string | null
}
interface SourceField {
  fieldname: string
  label?: string | null
  fieldtype?: string | null
}

const mappings = createResource({ url: 'suite.document_studio.api.list_mappings' })
mappings.fetch()

const templates = createResource({ url: 'suite.document_studio.api.list_templates' })
templates.fetch()

/** Allowlisted sources only: a free-text DocType could never be generated from. */
const sourceDoctypes = createResource({ url: 'suite.document_studio.api.list_source_doctypes' })
sourceDoctypes.fetch()

const SOURCE_LABELS: Record<string, string> = {
  Customer: '客户 Customer',
  Quotation: '报价单 Quotation',
  'Test Request': '委托单 Test Request',
}

const sourceOptions = computed(() =>
  (sourceDoctypes.data ?? [])
    .filter((row: { available: boolean }) => row.available)
    .map((row: { doctype: string }) => ({
      label: SOURCE_LABELS[row.doctype] ?? row.doctype,
      value: row.doctype,
    })),
)

const templateTitle = computed(() => {
  const byName = new Map((templates.data ?? []).map((t: TemplateRow) => [t.name, t.title]))
  return (name: string) => byName.get(name) ?? name
})

const templateOptions = computed(() =>
  (templates.data ?? []).map((t: TemplateRow) => ({ label: t.title, value: t.name })),
)

/** Tokens of the selected template: server-stored first, local extraction fallback. */
function templatePlaceholders(templateName: string): string[] {
  const template = (templates.data ?? []).find((t: TemplateRow) => t.name === templateName)
  if (!template) return []
  return template.placeholders?.length ? template.placeholders : extractPlaceholderNames(template.content)
}

const FORMATS = [
  { label: __('Text'), value: 'text' },
  { label: __('Date'), value: 'date' },
  { label: __('Datetime'), value: 'datetime' },
  { label: __('Number'), value: 'number' },
]

// --- Editor dialog ---

const showEditor = ref(false)
const editingName = ref<string | null>(null)
const form = reactive({ title: '', template: '', data_source: '' })
const rows = ref<MappingField[]>([])
const saving = ref(false)
const error = ref('')

const placeholderOptions = computed(() =>
  templatePlaceholders(form.template).map((token) => ({ label: token, value: token })),
)

// --- Source fields for the chosen DocType ---

const sourceFields = ref<SourceField[]>([])
const loadingFields = ref(false)

const getSourceFields = createResource({ url: 'suite.document_studio.api.get_source_fields' })

const sourceFieldOptions = computed(() =>
  sourceFields.value.map((field) => ({
    label: field.label ? `${field.label} (${field.fieldname})` : field.fieldname,
    value: field.fieldname,
  })),
)

watch(
  () => form.template,
  (templateName) => {
    // Pre-fill one row per template token, keeping rows already mapped by placeholder.
    const tokens = templatePlaceholders(templateName)
    if (!tokens.length) return
    const mapped = new Map(rows.value.map((row) => [row.placeholder, row]))
    rows.value = tokens.map(
      (token) =>
        mapped.get(token) ?? { placeholder: token, source_field: '', format: 'text', default_value: '' },
    )
  },
)

watch(
  () => form.data_source,
  (doctype) => {
    sourceFields.value = []
    if (doctype) loadSourceFields(doctype)
  },
)

async function loadSourceFields(doctype: string) {
  loadingFields.value = true
  try {
    sourceFields.value = (await getSourceFields.submit({ doctype })) ?? []
  } catch (e: any) {
    error.value = e?.message || String(e)
  } finally {
    loadingFields.value = false
  }
}

function openCreate() {
  editingName.value = null
  Object.assign(form, { title: '', template: '', data_source: '' })
  rows.value = []
  sourceFields.value = []
  error.value = ''
  showEditor.value = true
}

function openEdit(mapping: MappingRow) {
  editingName.value = mapping.name
  Object.assign(form, {
    title: mapping.title ?? '',
    template: mapping.template ?? '',
    data_source: mapping.data_source ?? '',
  })
  rows.value = (mapping.fields ?? []).map((field) => ({
    placeholder: field.placeholder ?? '',
    source_field: field.source_field ?? '',
    format: field.format || 'text',
    default_value: field.default_value ?? '',
  }))
  error.value = ''
  showEditor.value = true
}

function addRow() {
  rows.value.push({ placeholder: '', source_field: '', format: 'text', default_value: '' })
}

function removeRow(index: number) {
  rows.value.splice(index, 1)
}

const saveMapping = createResource({ url: 'suite.document_studio.api.save_mapping' })

async function save() {
  if (!form.title.trim() || !form.template || !form.data_source.trim()) {
    error.value = __('Title, template and data source are required.')
    return
  }
  const fields = rows.value.filter((row) => row.placeholder.trim() || row.source_field.trim())
  if (fields.some((row) => !row.placeholder.trim() || !row.source_field.trim())) {
    error.value = __('Each mapping row needs both a placeholder and a source field.')
    return
  }
  saving.value = true
  error.value = ''
  try {
    await saveMapping.submit({
      name: editingName.value,
      title: form.title,
      template: form.template,
      data_source: form.data_source,
      fields: fields.map((row) => ({
        placeholder: row.placeholder,
        source_field: row.source_field,
        format: row.format || 'text',
        default_value: row.default_value,
      })),
    })
    showEditor.value = false
    mappings.fetch()
  } catch (e: any) {
    error.value = e?.message || String(e)
  } finally {
    saving.value = false
  }
}

// --- Preview dialog ---

const preview = reactive({
  open: false,
  mappingName: '',
  mappingTitle: '',
  record: '',
  html: '',
  unresolved: [] as string[],
  loading: false,
  error: '',
})

function openPreview(mapping: MappingRow) {
  Object.assign(preview, {
    open: true,
    mappingName: mapping.name,
    mappingTitle: mapping.title,
    record: '',
    html: '',
    unresolved: [],
    loading: false,
    error: '',
  })
}

const previewMapping = createResource({ url: 'suite.document_studio.api.preview_mapping' })

async function runPreview() {
  if (!preview.record.trim()) {
    preview.error = __('Enter a record ID to preview.')
    return
  }
  preview.loading = true
  preview.error = ''
  try {
    const result = await previewMapping.submit({
      mapping: preview.mappingName,
      record: preview.record,
    })
    preview.html = result?.html ?? ''
    preview.unresolved = result?.unresolved ?? []
  } catch (e: any) {
    preview.error = e?.message || String(e)
  } finally {
    preview.loading = false
  }
}

usePageMeta(() => ({ title: appDocumentTitle(__('Mappings'), 'Document Studio') }))
</script>

<template>
  <div class="flex h-full flex-col">
    <header class="flex items-center justify-between border-b border-outline-gray-2 px-5 py-2.5">
      <h2 class="text-lg font-semibold text-ink-gray-9">{{ __('Mappings') }}</h2>
      <Button variant="solid" :label="__('New Mapping')" @click="openCreate" />
    </header>

    <div class="flex-1 overflow-y-auto p-5">
      <div
        v-if="mappings.data?.length"
        class="overflow-hidden rounded-lg border border-outline-gray-2 bg-surface-white"
      >
        <table class="w-full text-sm">
          <thead class="border-b border-outline-gray-2 text-left text-ink-gray-5">
            <tr>
              <th class="px-4 py-2.5 font-medium">{{ __('Title') }}</th>
              <th class="px-4 py-2.5 font-medium">{{ __('Template') }}</th>
              <th class="px-4 py-2.5 font-medium">{{ __('Data Source') }}</th>
              <th class="w-32 px-4 py-2.5" />
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="mapping in mappings.data"
              :key="mapping.name"
              class="border-b border-outline-gray-1 last:border-b-0 hover:bg-surface-gray-1"
            >
              <td class="px-4 py-2.5 font-medium text-ink-gray-9">{{ mapping.title }}</td>
              <td class="px-4 py-2.5 text-ink-gray-7">{{ templateTitle(mapping.template) }}</td>
              <td class="px-4 py-2.5 text-ink-gray-7">{{ mapping.data_source }}</td>
              <td class="px-4 py-2.5 text-right">
                <div class="flex justify-end gap-1">
                  <Button :label="__('Preview')" @click="openPreview(mapping)" />
                  <Button :label="__('Edit')" @click="openEdit(mapping)" />
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else-if="!mappings.loading" class="mt-10 text-center text-sm text-ink-gray-5">
        {{ __('No mappings yet. Create the first one.') }}
      </p>
    </div>

    <!-- Mapping editor -->
    <Dialog
      v-model:open="showEditor"
      :title="editingName ? __('Edit Mapping') : __('New Mapping')"
      size="5xl"
    >
      <div class="grid gap-4">
        <div class="grid gap-4 sm:grid-cols-2">
          <FormControl v-model="form.title" :label="__('Title')" required />
          <FormControl
            v-model="form.template"
            type="select"
            :label="__('Template')"
            :options="templateOptions"
            required
          />
        </div>
        <FormControl
          v-model="form.data_source"
          type="select"
          :label="__('Data Source DocType')"
          :options="sourceOptions"
          :description="__('Allowlisted source documents a generation may read from.')"
          required
        />

        <div class="rounded-lg border border-outline-gray-2 p-3">
          <div class="mb-2 flex items-center justify-between">
            <span class="text-base font-medium text-ink-gray-8">{{ __('Field Mappings') }}</span>
            <Button size="sm" :label="__('Add Field')" @click="addRow" />
          </div>
          <div v-if="rows.length" class="grid gap-2">
            <div class="hidden grid-cols-[minmax(0,2fr)_minmax(0,3fr)_minmax(0,1.5fr)_minmax(0,2fr)_2rem] gap-2 px-1 text-xs font-medium text-ink-gray-5 sm:grid">
              <span>{{ __('Placeholder') }}</span>
              <span>{{ __('Source Field') }}</span>
              <span>{{ __('Format') }}</span>
              <span>{{ __('Default Value') }}</span>
              <span />
            </div>
            <div
              v-for="(row, index) in rows"
              :key="index"
              class="grid grid-cols-1 gap-2 sm:grid-cols-[minmax(0,2fr)_minmax(0,3fr)_minmax(0,1.5fr)_minmax(0,2fr)_2rem] sm:items-center"
            >
              <FormControl
                v-if="placeholderOptions.length"
                v-model="row.placeholder"
                type="select"
                :options="placeholderOptions"
              />
              <FormControl v-else v-model="row.placeholder" />
              <FormControl
                v-model="row.source_field"
                type="select"
                :options="sourceFieldOptions"
                :disabled="loadingFields"
              />
              <FormControl v-model="row.format" type="select" :options="FORMATS" />
              <FormControl v-model="row.default_value" />
              <Button icon="lucide-x" variant="ghost" @click="removeRow(index)" />
            </div>
          </div>
          <p v-else class="text-xs text-ink-gray-5">
            {{
              form.template
                ? __('This template has no placeholders. Add rows manually.')
                : __('Pick a template to pre-fill its placeholders.')
            }}
          </p>
        </div>

        <p v-if="error" role="alert" class="text-sm text-ink-red-6">{{ error }}</p>
      </div>
      <template #actions>
        <Button :label="__('Cancel')" :disabled="saving" @click="showEditor = false" />
        <Button variant="solid" :loading="saving" :label="__('Save')" @click="save" />
      </template>
    </Dialog>

    <!-- Mapping preview -->
    <Dialog v-model:open="preview.open" :title="__('Preview') + ' — ' + preview.mappingTitle" size="4xl">
      <div class="grid gap-3">
        <div class="flex items-end gap-2">
          <FormControl
            v-model="preview.record"
            :label="__('Record ID')"
            class="flex-1"
            :placeholder="__('e.g. CUST-0001')"
            @keyup.enter="runPreview"
          />
          <Button variant="solid" :loading="preview.loading" :label="__('Render')" @click="runPreview" />
        </div>
        <div v-if="preview.unresolved.length" class="flex flex-wrap items-center gap-1.5">
          <span class="text-xs font-medium text-ink-amber-6">{{ __('Unresolved:') }}</span>
          <Badge
            v-for="token in preview.unresolved"
            :key="token"
            :label="token"
            theme="amber"
            variant="subtle"
          />
        </div>
        <p v-if="preview.error" role="alert" class="text-sm text-ink-red-6">{{ preview.error }}</p>
        <div
          v-if="preview.html"
          class="max-h-[28rem] overflow-auto rounded-lg border border-outline-gray-2 bg-surface-gray-1 p-4 text-sm text-ink-gray-9 [&_img]:max-w-full"
          v-html="preview.html"
        />
        <p
          v-else-if="!preview.loading && !preview.error"
          class="text-xs text-ink-gray-5"
        >
          {{ __('Enter a record ID and render to see the filled document.') }}
        </p>
      </div>
    </Dialog>
  </div>
</template>
