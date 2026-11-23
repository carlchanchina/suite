<script setup lang="ts">
import { reactive, ref } from 'vue'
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
import PrintOutput from '../components/PrintOutput.vue'

/**
 * Template Center — the Document Studio list + editor for `DS Template`
 * documents, through the whitelisted `suite.document_studio.api.*` methods.
 */
interface TemplateRow {
  name: string
  title: string
  description?: string | null
  category?: string | null
  content?: string | null
  placeholders?: string[] | null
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
})
const extracted = ref<string[]>([])
const extracting = ref(false)
const saving = ref(false)
const error = ref('')

function openCreate() {
  editingName.value = null
  Object.assign(form, { title: '', description: '', category: '', content: '', is_active: true })
  extracted.value = []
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
  })
  // Prefer the server-stored tokens; fall back to a local extraction pass.
  extracted.value = template.placeholders?.length
    ? template.placeholders
    : extractPlaceholderNames(template.content)
  error.value = ''
  showEditor.value = true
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
  if (!form.title.trim() || !form.content.trim()) {
    error.value = __('Title and content are required.')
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
        <div>
          <FormControl
            v-model="form.content"
            type="textarea"
            :label="__('Content')"
            :description="__('HTML body. Wrap data tokens as {{ token }}.')"
            :rows="10"
            class="font-mono text-xs"
            required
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
