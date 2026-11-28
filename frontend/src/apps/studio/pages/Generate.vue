<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Badge, Button, FormControl, createResource, usePageMeta } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { appDocumentTitle } from '@/utils/documentTitle'
import type { BlockOptions } from '../blocks'

/**
 * Generate — one document from one template and one business record.
 *
 * This is the missing front door of the block pipeline: `preview_blocks` and
 * `generate_blocks` existed but only the API could reach them, so a template
 * could be configured and still never produce a file. The page keeps the two
 * server calls in their intended order — preview first, publication second —
 * because publication is the step that stores a file and writes a timeline
 * entry on the source record.
 *
 * Mode D (a base-document template) previews the token table instead of the
 * body: the DOCX is the user's own file and cannot be rendered in the browser.
 */
interface TemplateRow {
  name: string
  title: string
  category?: string | null
  mode?: string | null
  block_count?: number
  base_document?: string | null
  content?: string | null
}

interface SourceOption {
  doctype: string
  available: boolean
  error?: string
}

interface SourceRecord {
  name: string
  modified: string
  title?: string
  party_name?: string
  customer?: string
  customer_name?: string
  transaction_date?: string
  request_date?: string
  business_stage?: string
  grand_total?: number
}

const route = useRoute()

usePageMeta(() => ({
  title: appDocumentTitle(__('Generate Document'), 'Document Studio'),
}))

const templates = createResource<TemplateRow[]>({ url: 'suite.document_studio.api.list_templates' })
const options = createResource<BlockOptions>({ url: 'suite.document_studio.api.get_block_options' })
const records = createResource<SourceRecord[]>({
  url: 'suite.document_studio.api.list_source_records',
})
const preview = createResource({ url: 'suite.document_studio.api.preview_blocks' })
const publish = createResource({ url: 'suite.document_studio.api.generate_blocks' })

templates.fetch()
options.fetch()

const form = reactive({
  template: '',
  doctype: String(route.query.doctype || 'Quotation'),
  record: '',
  search: '',
  outputFormat: 'pdf',
  reviewed: false,
})

const result = ref<any>(null)
const error = ref('')
const busy = ref(false)

const templateOptions = computed(() =>
  (templates.data || []).map((row) => ({
    value: row.name,
    label: [row.title, row.mode ? `· ${row.mode}` : '', row.block_count ? `· ${row.block_count} 块` : '']
      .filter(Boolean)
      .join(' '),
  })),
)

const sourceOptions = computed(() =>
  (options.data?.sources || [])
    .filter((source) => source.available)
    .map((source) => ({ value: source.doctype, label: source.doctype })),
)

const selectedTemplate = computed(
  () => (templates.data || []).find((row) => row.name === form.template) || null,
)

const isBaseDocument = computed(() => Boolean(selectedTemplate.value?.base_document))

const recordOptions = computed(() =>
  (records.data || []).map((row) => ({
    value: row.name,
    label: [row.title || row.customer_name || row.party_name || row.customer || row.name, `· ${row.name}`]
      .filter(Boolean)
      .join(' '),
  })),
)

const selectedRecord = computed(
  () => (records.data || []).find((row) => row.name === form.record) || null,
)

const previewData = ref<any>(null)

function loadRecords() {
  form.record = ''
  previewData.value = null
  result.value = null
  error.value = ''
  records.fetch({ doctype: form.doctype, search: form.search || null })
}

watch(() => form.doctype, loadRecords, { immediate: true })

// A record preselected by the quotation/commission form is not in the list yet,
// so the page keeps the name from the URL until the list arrives.
watch(
  () => records.data,
  () => {
    const wanted = String(route.query.name || '')
    if (wanted && !form.record && (records.data || []).some((row) => row.name === wanted)) {
      form.record = wanted
    }
  },
)

watch(
  () => form.template,
  () => {
    previewData.value = null
    result.value = null
    // A base document can only be published as DOCX; keep the choice honest
    // instead of letting the server reject it after the click.
    form.outputFormat = isBaseDocument.value ? 'docx' : 'pdf'
  },
)

function payload() {
  const record = selectedRecord.value
  if (!record) throw new Error(__('Select a record first.'))
  return {
    template: form.template,
    source_doctype: form.doctype,
    source_name: record.name,
    expected_modified: record.modified,
  }
}

async function doPreview() {
  if (!form.template) {
    error.value = __('Select a template first.')
    return
  }
  busy.value = true
  error.value = ''
  result.value = null
  try {
    previewData.value = await preview.submit(payload())
    form.reviewed = false
  } catch (e: any) {
    previewData.value = null
    error.value = e?.message || String(e)
  } finally {
    busy.value = false
  }
}

async function doGenerate() {
  if (!form.template) {
    error.value = __('Select a template first.')
    return
  }
  if (previewData.value?.requires_review && !form.reviewed) {
    error.value = __('This template has blocks that need review. Preview, check it, then confirm.')
    return
  }
  busy.value = true
  error.value = ''
  try {
    result.value = await publish.submit({
      ...payload(),
      approved: previewData.value?.requires_review && form.reviewed ? 1 : 0,
      output_format: isBaseDocument.value ? 'docx' : form.outputFormat,
    })
    if (!result.value?.published) {
      error.value =
        result.value?.reason || __('Nothing was published; check the warnings below.')
    }
  } catch (e: any) {
    result.value = null
    error.value = e?.message || String(e)
  } finally {
    busy.value = false
  }
}

function statusTheme(status: string) {
  if (status === 'ok') return 'green'
  if (status === 'partial') return 'amber'
  return 'red'
}
</script>

<template>
  <div class="mx-auto grid max-w-5xl gap-5 p-6">
    <div>
      <h1 class="text-lg font-semibold text-ink-gray-9">{{ __('Generate Document') }}</h1>
      <RouterLink
        v-if="form.doctype === 'Test Request' && form.record"
        :to="{ name: 'studio-trial-outline', query: { doctype: 'Test Request', name: form.record } }"
        class="mt-2 inline-block text-sm text-ink-blue-6 underline"
      >
        {{ __('创建试验大纲') }}
      </RouterLink>
      <p class="mt-1 text-sm text-ink-gray-6">
        {{ __('Pick a template and a business record. Nothing on the record is modified; the generated file goes to your Drive and a link is left on the record.') }}
      </p>
    </div>

    <div class="grid gap-4 rounded-lg border border-outline-gray-2 bg-surface-white p-4">
      <div class="grid gap-4 sm:grid-cols-2">
        <FormControl
          v-model="form.template"
          type="select"
          :label="__('Template')"
          :options="templateOptions"
        />
        <FormControl
          v-model="form.doctype"
          type="select"
          :label="__('Source document type')"
          :options="sourceOptions"
        />
      </div>

      <div class="grid gap-4 sm:grid-cols-[1fr_auto] sm:items-end">
        <FormControl
          v-model="form.record"
          type="select"
          :label="__('Record')"
          :options="recordOptions"
          :description="
            selectedRecord?.modified
              ? __('Revision checked before generating: {0}', [selectedRecord.modified])
              : ''
          "
        />
        <div class="flex gap-2">
          <Button :label="__('Search')" @click="loadRecords" />
          <Button :label="__('Preview')" :loading="busy" @click="doPreview" />
          <Button
            variant="solid"
            :label="isBaseDocument ? __('Generate DOCX') : __('Generate')"
            :loading="busy"
            @click="doGenerate"
          />
        </div>
      </div>

      <div v-if="isBaseDocument" class="flex gap-2">
        <FormControl
          v-model="form.outputFormat"
          type="select"
          :label="__('Output')"
          :options="[{ value: 'docx', label: 'DOCX' }]"
        />
        <p class="self-end pb-2 text-xs text-ink-gray-5">
          {{ __('A base-document template keeps your own file; only its tokens are filled. PDF is not offered because it would replace your layout.') }}
        </p>
      </div>
      <div v-else class="max-w-xs">
        <FormControl
          v-model="form.outputFormat"
          type="select"
          :label="__('Output')"
          :options="[
            { value: 'pdf', label: 'PDF' },
            { value: 'docx', label: 'DOCX' },
          ]"
        />
      </div>

      <p v-if="error" role="alert" class="text-sm text-ink-red-6">{{ error }}</p>
    </div>

    <div
      v-if="previewData"
      class="grid gap-3 rounded-lg border border-outline-gray-2 bg-surface-white p-4"
    >
      <div class="flex flex-wrap items-center gap-2">
        <Badge :label="`${__('Mode')} ${previewData.mode || '—'}`" theme="blue" variant="subtle" />
        <Badge
          :label="previewData.status"
          :theme="statusTheme(previewData.status)"
          variant="subtle"
        />
        <Badge
          v-if="previewData.requires_review"
          :label="__('Needs review')"
          theme="amber"
          variant="subtle"
        />
        <span class="text-xs text-ink-gray-5">
          {{ __('{0} blocks · {1} placeholders', [previewData.blocks?.length || 0, previewData.base_placeholders?.length || 0]) }}
        </span>
      </div>

      <div v-if="previewData.warnings?.length" class="grid gap-1">
        <p class="text-xs font-medium text-ink-gray-7">{{ __('Warnings') }}</p>
        <p v-for="warning in previewData.warnings" :key="warning" class="text-xs text-ink-amber-7">
          · {{ warning }}
        </p>
      </div>

      <div v-if="previewData.base_placeholders?.length" class="overflow-auto">
        <table class="w-full text-sm">
          <thead class="text-left text-xs text-ink-gray-5">
            <tr>
              <th class="px-2 py-1.5 font-medium">{{ __('Token') }}</th>
              <th class="px-2 py-1.5 font-medium">{{ __('Value') }}</th>
              <th class="px-2 py-1.5 font-medium">{{ __('Status') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in previewData.base_placeholders" :key="row.key" class="border-t border-outline-gray-1">
              <td class="px-2 py-1.5 font-mono text-xs">{{ row.key }}</td>
              <td class="px-2 py-1.5">{{ row.value || '—' }}</td>
              <td class="px-2 py-1.5">
                <Badge
                  :label="row.status"
                  :theme="row.status === 'ok' ? 'green' : 'amber'"
                  variant="subtle"
                />
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="previewData.blocks?.length" class="overflow-auto">
        <table class="w-full text-sm">
          <thead class="text-left text-xs text-ink-gray-5">
            <tr>
              <th class="px-2 py-1.5 font-medium">{{ __('Block') }}</th>
              <th class="px-2 py-1.5 font-medium">{{ __('Type') }}</th>
              <th class="px-2 py-1.5 font-medium">{{ __('Value') }}</th>
              <th class="px-2 py-1.5 font-medium">{{ __('Status') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in previewData.blocks" :key="row.key" class="border-t border-outline-gray-1">
              <td class="px-2 py-1.5 font-mono text-xs">{{ row.key }}</td>
              <td class="px-2 py-1.5">{{ row.type }}</td>
              <td class="max-w-md truncate px-2 py-1.5">{{ row.value || '—' }}</td>
              <td class="px-2 py-1.5">
                <Badge
                  :label="row.status"
                  :theme="row.status === 'ok' ? 'green' : 'amber'"
                  variant="subtle"
                />
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- A preview rendered as HTML is only meaningful for modes A/B/C. -->
      <div
        v-if="previewData.html && previewData.mode !== 'D'"
        class="max-h-96 overflow-auto rounded border border-outline-gray-2 bg-white p-4"
        v-html="previewData.html"
      ></div>

      <FormControl
        v-if="previewData.requires_review"
        v-model="form.reviewed"
        type="checkbox"
        :label="__('I reviewed the preview and confirm publishing it')"
      />
    </div>

    <div
      v-if="result?.published"
      class="grid gap-1 rounded-lg border border-outline-gray-2 bg-surface-white p-4 text-sm"
    >
      <div class="flex flex-wrap items-center gap-2">
        <Badge :label="__('Saved')" theme="green" variant="subtle" />
        <span class="font-medium text-ink-gray-9">{{ result.file_name }}</span>
        <span class="text-xs text-ink-gray-5">{{ result.file_size }} {{ __('bytes') }}</span>
      </div>
      <div class="text-xs text-ink-gray-6">
        {{ __('Generation') }}: {{ result.generation }} ·
        {{
          result.attached_to_source?.attachment
            ? __('file attached to the record')
            : result.attached_to_source?.comment
              ? __('link added to the record')
              : __('record not updated')
        }}
      </div>
      <RouterLink
        :to="{ name: 'drive-File', params: { entityName: result.drive_file } }"
        class="text-xs text-ink-blue-3 hover:underline"
      >
        {{ __('Open in Drive') }} →
      </RouterLink>
    </div>
  </div>
</template>
