<script setup lang="ts">
import { computed, ref } from 'vue'
import { Badge, Button, Dialog, FormControl, createResource } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'

/**
 * Print Output panel — reuses Frappe's native Print Format renderer.
 *
 * The user picks an allowlisted business record (Quotation/Customer) and a
 * Print Format, previews the rendered HTML, then generates a PDF into Drive.
 * All rendering is server-side via suite.document_studio.api; this component
 * never renders business data itself and never touches source records.
 */
const open = defineModel<boolean>('open', { default: false })

const doctype = ref('Quotation')
const sourceName = ref('')
const printFormat = ref('')
const previewHtml = ref('')
const result = ref<any>(null)
const error = ref('')
const busy = ref(false)

const sourceOptions = createResource({ url: 'suite.document_studio.api.list_source_records' })
const formats = createResource({ url: 'suite.document_studio.api.list_print_formats' })
const preview = createResource({ url: 'suite.document_studio.api.preview_print_html' })
const generate = createResource({ url: 'suite.document_studio.api.generate_print_output' })

const sources = computed(() => sourceOptions.data ?? [])
const formatList = computed(() => formats.data ?? [])

const formatOptions = computed(() => [
  { value: '', label: __('Standard') },
  ...formatList.value.map((f: any) => ({ value: f.name, label: f.name })),
])

async function loadFormats() {
  try {
    await formats.fetch({ doctype: doctype.value })
    printFormat.value = ''
  } catch (e: any) {
    error.value = e?.message || String(e)
  }
}

async function loadSources() {
  try {
    await sourceOptions.fetch({ doctype: doctype.value })
    sourceName.value = ''
  } catch (e: any) {
    error.value = e?.message || String(e)
  }
}

async function doPreview() {
  if (!sourceName.value) {
    error.value = __('Select a record first.')
    return
  }
  busy.value = true
  error.value = ''
  try {
    const data = await preview.submit({
      doctype: doctype.value,
      name: sourceName.value,
      print_format: printFormat.value || null,
    })
    previewHtml.value = data.html || ''
  } catch (e: any) {
    error.value = e?.message || String(e)
    previewHtml.value = ''
  } finally {
    busy.value = false
  }
}

async function doGenerate() {
  if (!sourceName.value) {
    error.value = __('Select a record first.')
    return
  }
  busy.value = true
  error.value = ''
  result.value = null
  try {
    result.value = await generate.submit({
      doctype: doctype.value,
      name: sourceName.value,
      print_format: printFormat.value || null,
      output_type: 'PDF',
    })
    await loadSources()
  } catch (e: any) {
    error.value = e?.message || String(e)
  } finally {
    busy.value = false
  }
}

function onDoctypeChange() {
  previewHtml.value = ''
  result.value = null
  loadFormats()
  loadSources()
}

// Load defaults once when the dialog is first opened.
function onOpenChange(v: boolean) {
  if (v && !sources.value.length && !sourceOptions.loading) loadSources()
  if (v && !formatList.value.length && !formats.loading) loadFormats()
}
</script>

<template>
  <Dialog
    :open="open"
    @update:open="(v: boolean) => { open = v; onOpenChange(v) }"
    :title="__('Generate from Print Format')"
    size="4xl"
  >
    <div class="grid gap-4">
      <p class="text-xs text-ink-gray-6">
        {{ __('Renders the current business record with Frappe\'s native Print Format. No source data is modified. AI never fills these values.') }}
      </p>

      <div class="grid gap-4 sm:grid-cols-3">
        <FormControl
          v-model="doctype"
          type="select"
          :label="__('Source')"
          :options="[
            { value: 'Quotation', label: '报价单 Quotation' },
            { value: 'Test Request', label: '委托单 Test Request' },
            { value: 'Customer', label: '客户 Customer' },
          ]"
          @update:model-value="onDoctypeChange"
        />
        <FormControl
          v-model="sourceName"
          type="select"
          :label="__('Record')"
          :options="sources.map((s: any) => ({ value: s.name, label: s.title || s.party_name || s.customer_name || s.customer || s.name }))"
        />
        <FormControl
          v-model="printFormat"
          type="select"
          :label="__('Print Format')"
          :options="formatOptions"
        />
      </div>

      <div class="flex flex-wrap gap-2">
        <Button :loading="busy" :label="__('Preview')" @click="doPreview" />
        <Button variant="solid" :loading="busy" :label="__('Generate PDF in Drive')" @click="doGenerate" />
      </div>

      <p v-if="error" role="alert" class="text-sm text-ink-red-6">{{ error }}</p>

      <div v-if="result" class="rounded-lg border border-outline-gray-2 bg-surface-gray-1 p-3 text-sm">
        <div class="flex items-center gap-2">
          <Badge :label="__('Created')" theme="green" variant="subtle" />
          <span class="font-medium text-ink-gray-9">{{ result.file_name }}</span>
        </div>
        <div class="mt-1 text-xs text-ink-gray-6">
          {{ __('Drive file') }}: {{ result.drive_file }} · {{ result.file_size }} {{ __('bytes') }}
        </div>
        <RouterLink :to="{ name: 'drive-File', params: { entityName: result.drive_file } }" class="mt-1 inline-block text-xs text-ink-blue-3 hover:underline">
          {{ __('Open in Drive') }} →
        </RouterLink>
      </div>

      <div v-if="previewHtml" class="rounded-lg border border-outline-gray-2 bg-surface-white">
        <div class="border-b border-outline-gray-2 px-3 py-2 text-xs font-medium text-ink-gray-7">
          {{ __('Preview') }}
        </div>
        <!-- Server-rendered Print Format HTML; already permission-checked and print-escaped by Frappe. -->
        <div class="max-h-96 overflow-auto bg-white p-4" v-html="previewHtml"></div>
      </div>
    </div>

    <template #actions>
      <Button :label="__('Close')" @click="open = false" />
    </template>
  </Dialog>
</template>
