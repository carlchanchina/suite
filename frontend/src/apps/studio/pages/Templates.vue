<script setup lang="ts">
import { reactive, ref } from 'vue'
import {
  Badge,
  Button,
  Dialog,
  FileUploader,
  FormControl,
  createResource,
  usePageMeta,
} from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { appDocumentTitle } from '@/utils/documentTitle'
import { extractPlaceholderNames } from '../placeholders'
import PrintOutput from '../components/PrintOutput.vue'

/**
 * Template Center — the Document Studio list + editor for `DS Template`
 * documents, through the whitelisted `suite.document_studio.api.*` methods.
 *
 * A template with a base document is mode D: the DOCX the user uploaded is kept
 * as-is and only its tokens are filled, so the HTML body becomes optional.
 */
interface TemplateRow {
  name: string
  title: string
  description?: string | null
  category?: string | null
  content?: string | null
  placeholders?: string[] | null
  base_document?: string | null
  is_active?: 0 | 1 | boolean
}

const templates = createResource({ url: 'suite.document_studio.api.list_templates' })
templates.fetch()

const showEditor = ref(false)
const showPrintOutput = ref(false)
const editingName = ref<string | null>(null)
const form = reactive({
  title: '',
  description: '',
  category: '',
  content: '',
  is_active: true,
  base_document: '',
})
const extracted = ref<string[]>([])
const extracting = ref(false)
const saving = ref(false)
const error = ref('')

// Mode D state: the Drive File name lives in form.base_document, the rest is
// display-only and re-derived from the file on every open.
const baseFileName = ref('')
const baseTokens = ref<string[]>([])
const inspecting = ref(false)
const tokenExample = '{{block:key}}'

const inspectBase = createResource({
  url: 'suite.document_studio.api.inspect_base_document',
})

function openCreate() {
  editingName.value = null
  Object.assign(form, {
    title: '',
    description: '',
    category: '',
    content: '',
    is_active: true,
    base_document: '',
  })
  extracted.value = []
  baseFileName.value = ''
  baseTokens.value = []
  error.value = ''
  showEditor.value = true
}

function openEdit(template: TemplateRow) {
  editingName.value = template.name
  Object.assign(form, {
    title: template.title ?? '',
    description: template.description ?? '',
    category: template.category ?? '',
    content: template.content ?? '',
    is_active: Boolean(template.is_active),
    base_document: template.base_document ?? '',
  })
  // Prefer the server-stored tokens; fall back to a local extraction pass.
  extracted.value = template.placeholders?.length
    ? template.placeholders
    : extractPlaceholderNames(template.content)
  baseFileName.value = ''
  baseTokens.value = []
  if (form.base_document) loadBaseTokens(form.base_document)
  error.value = ''
  showEditor.value = true
}

async function loadBaseTokens(file: string) {
  inspecting.value = true
  try {
    const info: any = await inspectBase.submit({ file })
    baseTokens.value = info?.keys ?? []
    baseFileName.value = info?.file_name || baseFileName.value
  } catch (e: any) {
    baseTokens.value = []
    error.value = e?.message || String(e)
  } finally {
    inspecting.value = false
  }
}

async function onBaseUploaded(file: any) {
  if (!file?.name) return
  form.base_document = file.name
  baseFileName.value = file.file_name || ''
  await loadBaseTokens(file.name)
}

function onBaseFailure(err: unknown) {
  error.value = err instanceof Error ? err.message : String(err)
}

function clearBaseDocument() {
  form.base_document = ''
  baseFileName.value = ''
  baseTokens.value = []
}

const extractPlaceholders = createResource({
  url: 'suite.document_studio.api.extract_placeholders',
})

async function extractTokens() {
  extracting.value = true
  error.value = ''
  try {
    extracted.value = await extractPlaceholders.submit({ content: form.content })
  } catch (e: any) {
    error.value = e?.message || String(e)
  } finally {
    extracting.value = false
  }
}

const saveTemplate = createResource({ url: 'suite.document_studio.api.save_template' })

async function save() {
  if (!form.title.trim()) {
    error.value = __('Title is required.')
    return
  }
  // A mode D template has no HTML body: its content is the uploaded file.
  if (!form.content.trim() && !form.base_document) {
    error.value = __('Write the content or choose a base document.')
    return
  }
  saving.value = true
  error.value = ''
  try {
    await saveTemplate.submit({
      name: editingName.value,
      title: form.title,
      description: form.description,
      category: form.category,
      content: form.content,
      is_active: form.is_active ? 1 : 0,
      base_document: form.base_document || '',
    })
    showEditor.value = false
    templates.fetch()
  } catch (e: any) {
    error.value = e?.message || String(e)
  } finally {
    saving.value = false
  }
}

usePageMeta(() => ({ title: appDocumentTitle(__('Templates'), 'Document Studio') }))
</script>

<template>
  <div class="flex h-full flex-col">
    <header class="flex items-center justify-between border-b border-outline-gray-2 px-5 py-2.5">
      <h2 class="text-lg font-semibold text-ink-gray-9">{{ __('Templates') }}</h2>
      <div class="flex items-center gap-2">
        <Button :label="__('Print Output')" @click="showPrintOutput = true" />
        <Button variant="solid" :label="__('New Template')" @click="openCreate" />
      </div>
    </header>

    <div class="flex-1 overflow-y-auto p-5">
      <div
        v-if="templates.data?.length"
        class="overflow-hidden rounded-lg border border-outline-gray-2 bg-surface-white"
      >
        <table class="w-full text-sm">
          <thead class="border-b border-outline-gray-2 text-left text-ink-gray-5">
            <tr>
              <th class="px-4 py-2.5 font-medium">{{ __('Title') }}</th>
              <th class="px-4 py-2.5 font-medium">{{ __('Category') }}</th>
              <th class="px-4 py-2.5 font-medium">{{ __('Mode') }}</th>
              <th class="px-4 py-2.5 font-medium">{{ __('Active') }}</th>
              <th class="w-20 px-4 py-2.5" />
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="template in templates.data"
              :key="template.name"
              class="border-b border-outline-gray-1 last:border-b-0 hover:bg-surface-gray-1"
            >
              <td class="px-4 py-2.5 font-medium text-ink-gray-9">{{ template.title }}</td>
              <td class="px-4 py-2.5 text-ink-gray-7">{{ template.category || '—' }}</td>
              <td class="px-4 py-2.5">
                <Badge
                  v-if="template.base_document"
                  :label="__('D · DOCX base')"
                  theme="orange"
                  variant="subtle"
                />
                <span v-else class="text-ink-gray-5">—</span>
              </td>
              <td class="px-4 py-2.5">
                <Badge v-if="template.is_active" :label="__('Active')" theme="green" variant="subtle" />
                <Badge v-else :label="__('Inactive')" theme="gray" variant="subtle" />
              </td>
              <td class="px-4 py-2.5 text-right">
                <Button :label="__('Edit')" @click="openEdit(template)" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else-if="!templates.loading" class="mt-10 text-center text-sm text-ink-gray-5">
        {{ __('No templates yet. Create the first one.') }}
      </p>
    </div>

    <Dialog
      v-model:open="showEditor"
      :title="editingName ? __('Edit Template') : __('New Template')"
      size="3xl"
    >
      <div class="grid gap-4">
        <div class="grid gap-4 sm:grid-cols-2">
          <FormControl v-model="form.title" :label="__('Title')" required />
          <FormControl v-model="form.category" :label="__('Category')" />
        </div>
        <FormControl v-model="form.description" type="textarea" :label="__('Description')" />

        <div class="rounded-lg border border-outline-gray-2 p-3">
          <div class="flex items-start justify-between gap-3">
            <div class="min-w-0">
              <p class="text-sm font-medium text-ink-gray-8">{{ __('Base document') }}</p>
              <p class="mt-0.5 text-xs text-ink-gray-5">
                {{ __('Optional. A Drive DOCX that keeps its own layout; only the tokens inside it are filled (mode D). Write them as') }}
                <code class="rounded bg-surface-gray-2 px-1 py-0.5">{{ tokenExample }}</code>
              </p>
              <p v-if="baseFileName" class="mt-1 truncate text-xs text-ink-gray-8">
                {{ baseFileName }}
              </p>
            </div>
            <div class="flex shrink-0 items-center gap-2">
              <FileUploader
                file-types=".docx"
                :private="true"
                @success="onBaseUploaded"
                @failure="onBaseFailure"
              >
                <template #default="{ uploading, openFileSelector }">
                  <Button
                    :loading="uploading"
                    :label="form.base_document ? __('Replace') : __('Upload DOCX')"
                    @click="openFileSelector"
                  />
                </template>
              </FileUploader>
              <Button v-if="form.base_document" :label="__('Remove')" @click="clearBaseDocument" />
            </div>
          </div>
          <div v-if="baseTokens.length" class="mt-2 flex flex-wrap gap-1.5">
            <Badge
              v-for="token in baseTokens"
              :key="token"
              :label="token"
              theme="orange"
              variant="subtle"
            />
          </div>
          <p v-else-if="form.base_document && !inspecting" class="mt-2 text-xs text-ink-red-6">
            {{ __('This DOCX has no tokens yet, so nothing would be filled.') }}
          </p>
        </div>

        <div>
          <FormControl
            v-model="form.content"
            type="textarea"
            :label="__('Content')"
            :description="
              form.base_document
                ? __('Ignored in mode D: the base document is the body.')
                : __('HTML body. Wrap data tokens as {{ token }}.')
            "
            :rows="10"
            class="font-mono text-xs"
            :required="!form.base_document"
          />
        </div>
        <div class="flex items-center justify-between">
          <FormControl v-model="form.is_active" type="checkbox" :label="__('Active')" />
          <Button :loading="extracting" :label="__('Extract placeholders')" @click="extractTokens" />
        </div>
        <div v-if="extracted.length" class="flex flex-wrap gap-1.5">
          <Badge v-for="token in extracted" :key="token" :label="token" theme="blue" variant="subtle" />
        </div>
        <p v-else-if="editingName || extracted.length === 0" class="text-xs text-ink-gray-5">
          {{ __('No placeholders extracted yet. Use the button above after writing the content.') }}
        </p>
        <p v-if="error" role="alert" class="text-sm text-ink-red-6">{{ error }}</p>
      </div>
      <template #actions>
        <Button :label="__('Cancel')" :disabled="saving" @click="showEditor = false" />
        <Button variant="solid" :loading="saving" :label="__('Save')" @click="save" />
      </template>
    </Dialog>

    <PrintOutput v-model:open="showPrintOutput" />
  </div>
</template>
