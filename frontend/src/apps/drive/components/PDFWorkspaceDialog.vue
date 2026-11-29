<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Button, Dialog, FormControl, createResource } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { pdfjs } from '@/utils/pdfjs'
import { movePDF } from '@/apps/drive/utils/pdfTools'

const props = defineProps({
  file: { type: Object, required: true },
  initialTab: { type: String, default: 'pages' },
  initialOperation: { type: String, default: '' },
  editEnabled: { type: Boolean, default: false },
})
const open = defineModel({ type: Boolean })
const router = useRouter()

const tabs = computed(() => [
  { key: 'pages', label: __('Organize pages') },
  { key: 'convert', label: __('Convert & process') },
  { key: 'stirling', label: __('Edit in Stirling') },
])
const activeTab = ref(['pages', 'convert', 'stirling'].includes(props.initialTab) ? props.initialTab : 'pages')

// --- Tab 1: Page-level organization & preview (no overlap with Tab 2) ---
const pageOperations = computed(() => [
  { label: __('Reorder, rotate or delete pages'), value: 'pages' },
  { label: __('Rotate all pages'), value: 'rotate' },
  { label: __('Merge PDFs'), value: 'merge' },
  { label: __('Split PDF'), value: 'split' },
])
const pageOperation = ref(
  ['pages', 'rotate', 'merge', 'split'].includes(props.initialOperation) ? props.initialOperation : 'pages'
)
const pages = ref([])
const initialPageCount = ref(0)
const positionMessage = ref('')
const angle = ref('90')
const split = ref('all')
const files = ref([props.file])
const query = ref('')
const matches = ref([])
const pageBusy = ref(false)
const searching = ref(false)
const pageAlert = ref('')
const pageLoadError = ref('')
const receipt = ref('')
const outputCount = ref(0)
const pageOutputs = ref([])
const preview = shallowRef(null)
const previewPage = ref(1)
const canvas = ref(null)
let sourceLoading
let previewLoading
let previewRequest

const rotations = ['90', '180', '270'].map((value) => ({ label: value + '°', value }))
const search = createResource({ url: 'suite.drive.api.files.search', method: 'GET' })
const changedPages = computed(
  () =>
    pages.value.length !== initialPageCount.value ||
    pages.value.some((page, index) => page.number !== index + 1 || page.angle !== 0)
)
const canPreview = computed(
  () =>
    (pageOperation.value !== 'pages' || (pages.value.length > 0 && changedPages.value)) &&
    (pageOperation.value !== 'merge' || files.value.length > 1) &&
    (pageOperation.value !== 'split' || Boolean(split.value.trim()))
)
const availableMatches = computed(() =>
  matches.value.filter((item) => !files.value.some((selected) => selected.name === item.name))
)

// --- Tab 2: Format conversion & async batch processing (no overlap with Tab 1) ---
const convertOperations = computed(() => [
  { label: __('PDF to Word'), value: 'word' },
  { label: __('PDF to Excel'), value: 'excel' },
  { label: __('Compress PDF'), value: 'compress' },
  { label: __('OCR'), value: 'ocr' },
  { label: __('Add watermark'), value: 'watermark' },
])
const convertOperation = ref(
  ['word', 'excel', 'compress', 'ocr', 'watermark'].includes(props.initialOperation)
    ? props.initialOperation
    : 'word'
)
const outputName = ref('')
const watermark = ref('')
const language = ref('chi_sim,eng')
const personal = ref(false)
const convertPending = ref(false)
const convertError = ref('')
const convertOutputs = ref([])
const jobName = ref('')
let pollTimer
let disposed = false
const startJob = createResource({ url: 'suite.drive.api.stirling_pdf.start_job', method: 'POST' })
const getJob = createResource({ url: 'suite.drive.api.stirling_pdf.get_job', method: 'GET' })

// --- Tab 3: Authenticated Stirling PDF content editing handoff ---
const editSession = ref(null)
const editCandidate = ref(null)
const editResult = ref(null)
const editError = ref('')
const editBusy = ref(false)
const csrfToken = typeof window !== 'undefined' ? window.csrf_token : ''
const beginEdit = createResource({ url: 'suite.drive.api.pdf_edit.begin', method: 'POST' })

const anyBusy = computed(() => pageBusy.value || convertPending.value || editBusy.value || beginEdit.loading)

onMounted(async () => {
  try {
    sourceLoading = pdfjs.getDocument(
      '/api/method/suite.drive.api.files.get_file_content?entity_name=' +
        encodeURIComponent(props.file.name)
    )
    const pdf = await sourceLoading.promise
    if (pdf.numPages > 500) {
      pageLoadError.value = __('Page organization supports up to 500 pages.')
      return
    }
    initialPageCount.value = pdf.numPages
    pages.value = Array.from({ length: pdf.numPages }, (_, index) => ({
      number: index + 1,
      angle: 0,
    }))
  } catch {
    pageLoadError.value = __('Could not read the original PDF pages.')
  }
})

onBeforeUnmount(() => {
  disposed = true
  clearTimeout(pollTimer)
  previewRequest?.abort()
  sourceLoading?.destroy?.().catch(() => {})
  previewLoading?.destroy?.().catch(() => {})
})

watch(
  [pageOperation, pages, files, angle, split],
  () => {
    receipt.value = ''
    preview.value = null
    pageAlert.value = ''
    previewLoading?.destroy?.().catch(() => {})
  },
  { deep: true }
)

watch(convertOperation, () => {
  outputName.value = ''
  convertError.value = ''
})

watch(
  [preview, previewPage, canvas],
  async ([pdf, number, element], _, onCleanup) => {
    if (!pdf || !element) return
    let cancelled = false
    let render
    onCleanup(() => {
      cancelled = true
      render?.cancel()
    })
    try {
      const page = await pdf.getPage(number)
      if (cancelled) return
      const intrinsic = page.getViewport({ scale: 1 })
      const viewport = page.getViewport({
        scale: Math.min(760 / intrinsic.width, 1050 / intrinsic.height),
      })
      element.width = viewport.width
      element.height = viewport.height
      render = page.render({ canvasContext: element.getContext('2d'), viewport })
      await render.promise
    } catch {
      if (!cancelled) {
        receipt.value = ''
        pageAlert.value = __('Could not display the PDF preview.')
      }
    }
  },
  { flush: 'post' }
)

function reorder(index, delta) {
  const page = pages.value[index]
  pages.value = movePDF(pages.value, index, delta)
  positionMessage.value = __('Page {0} is now at position {1}.', [page.number, index + delta + 1])
}

async function findFiles() {
  if (!query.value.trim() || searching.value) return
  searching.value = true
  pageAlert.value = ''
  try {
    const rows = await search.fetch({ query: query.value.trim() })
    if (!Array.isArray(rows)) throw new Error()
    matches.value = rows.filter((row) => !row.is_folder && row.file_name?.toLowerCase().endsWith('.pdf'))
  } catch {
    pageAlert.value = __('Could not search Drive files.')
  } finally {
    searching.value = false
  }
}

async function generatePreview() {
  pageBusy.value = true
  pageAlert.value = ''
  receipt.value = ''
  preview.value = null
  previewLoading?.destroy?.().catch(() => {})
  previewRequest = new AbortController()
  const options =
    {
      pages: { order: pages.value.map(({ number, angle: deg }) => [number, deg]) },
      rotate: { angle: Number(angle.value) },
      split: { pages: split.value.trim() },
    }[pageOperation.value] || {}
  try {
    const response = await fetch('/api/method/suite.drive.api.pdf_workspace.preview', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Frappe-CSRF-Token': window.csrf_token,
      },
      body: JSON.stringify({
        operation: pageOperation.value,
        source_ids:
          pageOperation.value === 'merge' ? files.value.map((item) => item.name) : [props.file.name],
        options,
      }),
      signal: previewRequest.signal,
    })
    const token = response.headers.get('X-PDF-Preview')
    if (!response.ok || !token) throw new Error()
    previewLoading = pdfjs.getDocument({ data: await response.arrayBuffer() })
    preview.value = await previewLoading.promise
    previewPage.value = 1
    outputCount.value = Number(response.headers.get('X-PDF-Output-Count'))
    receipt.value = token
  } catch (exception) {
    if (exception.name !== 'AbortError') {
      pageAlert.value = __(
        'Could not prepare the PDF. Check permissions, file size and PDF service availability.'
      )
    }
  } finally {
    pageBusy.value = false
  }
}

async function saveNewFiles() {
  pageBusy.value = true
  pageAlert.value = ''
  try {
    const response = await fetch('/api/method/suite.drive.api.pdf_workspace.save', {
      method: 'POST',
      headers: { 'X-Frappe-CSRF-Token': window.csrf_token, 'X-PDF-Preview': receipt.value },
    })
    if (!response.ok) throw new Error()
    const { message } = await response.json()
    pageOutputs.value = message.outputs
    if (pageOutputs.value.length === 1) {
      open.value = false
      await router.push({ name: 'drive-File', params: { entityName: pageOutputs.value[0].name } })
    }
  } catch {
    pageAlert.value = __(
      'Could not save the PDF. Check your folder permissions and quota, or regenerate an expired preview.'
    )
  } finally {
    pageBusy.value = false
  }
}

async function pollJob(name) {
  if (disposed) return
  try {
    const result = await getJob.fetch({ job_name: name })
    if (disposed) return
    if (result.status === 'Completed') {
      convertOutputs.value = result.outputs
      convertPending.value = false
    } else if (result.status === 'Failed') {
      convertError.value = result.error ? __(result.error) : __('PDF processing failed')
      convertPending.value = false
      jobName.value = ''
    } else {
      pollTimer = setTimeout(() => pollJob(name), 2000)
    }
  } catch {
    if (!disposed) {
      convertPending.value = false
      convertError.value = __(
        'Could not read PDF job status. Please check your connection and permissions.'
      )
    }
  }
}

async function submitConvert() {
  convertPending.value = true
  convertError.value = ''
  try {
    if (jobName.value) {
      await pollJob(jobName.value)
      return
    }
    const result = await startJob.submit({
      operation: convertOperation.value,
      source_ids: [props.file.name],
      output_name: outputName.value.trim(),
      folder: personal.value ? '__personal__' : props.file.folder,
      options: { languages: language.value.split(','), text: watermark.value },
    })
    jobName.value = result.name
    await pollJob(result.name)
  } catch {
    convertPending.value = false
    convertError.value = __(
      'Could not start PDF processing. Check the PDF tools settings and output folder permissions.'
    )
  }
}

async function startStirlingSession() {
  editError.value = ''
  try {
    editSession.value = await beginEdit.submit({ file_id: props.file.name })
    editCandidate.value = null
  } catch {
    editError.value = __('Could not start PDF editing. Check your file and folder permissions.')
  }
}

async function checkinStirlingPdf() {
  if (editBusy.value || !editSession.value || !editCandidate.value) return
  editBusy.value = true
  editError.value = ''
  try {
    const form = new FormData()
    form.append('ticket', editSession.value.ticket)
    form.append('file', editCandidate.value)
    const response = await fetch('/api/method/suite.drive.api.pdf_edit.checkin', {
      method: 'POST',
      headers: { 'X-Frappe-CSRF-Token': window.csrf_token },
      body: form,
    })
    if (!response.ok) throw new Error()
    editResult.value = (await response.json()).message
  } catch {
    editError.value = __(
      'Could not save the PDF copy. Check access and start a new session if it expired.'
    )
  } finally {
    editBusy.value = false
  }
}

function switchToWordConversion() {
  activeTab.value = 'convert'
  convertOperation.value = 'word'
}
</script>

<template>
  <Dialog
    v-model:open="open"
    :title="__('Edit & process PDF')"
    size="xl"
    :dismissible="!anyBusy"
    :show-close-button="!anyBusy"
  >
    <div class="space-y-4 text-sm text-ink-gray-8">
      <!-- Unified 3-mode tab bar -->
      <div
        data-testid="pdf-workspace-tabs"
        role="tablist"
        class="flex gap-1 rounded-lg bg-surface-gray-2 p-1"
      >
        <button
          v-for="tab in tabs"
          :key="tab.key"
          type="button"
          role="tab"
          :data-testid="`pdf-tab-${tab.key}`"
          :aria-selected="activeTab === tab.key"
          :disabled="anyBusy"
          class="flex-1 rounded-md px-3 py-1.5 text-xs font-medium transition"
          :class="
            activeTab === tab.key
              ? 'bg-surface-white text-ink-gray-9 shadow-sm'
              : 'text-ink-gray-6 hover:text-ink-gray-9'
          "
          @click="activeTab = tab.key"
        >
          {{ tab.label }}
        </button>
      </div>

      <p class="text-xs text-ink-gray-6">
        {{ __('Results are saved as new files. Originals are never overwritten.') }}
      </p>

      <!-- TAB 1: Page Organization & Preview -->
      <div v-if="activeTab === 'pages'" class="space-y-4">
        <div v-if="pageOutputs.length" class="space-y-2">
          <p role="status" class="font-medium text-ink-green-3">
            {{ __('Saved as new Drive files.') }}
          </p>
          <RouterLink
            v-for="output in pageOutputs"
            :key="output.name"
            class="block underline text-ink-blue-6"
            :to="{ name: 'drive-File', params: { entityName: output.name } }"
            @click="open = false"
          >
            {{ output.file_name }}
          </RouterLink>
        </div>
        <template v-else>
          <FormControl
            v-model="pageOperation"
            type="select"
            :label="__('Operation')"
            :options="pageOperations"
            :disabled="pageBusy"
          />
          <template v-if="pageOperation === 'pages'">
            <p v-if="pageLoadError" role="alert" class="text-ink-red-6">{{ pageLoadError }}</p>
            <p v-else-if="!pages.length" role="status">{{ __('Reading PDF pages…') }}</p>
            <ol
              v-else
              class="max-h-60 space-y-1 overflow-y-auto"
              :aria-label="__('Pages in output order')"
            >
              <li
                v-for="(page, index) in pages"
                :key="page.number"
                class="flex flex-wrap items-center gap-1 rounded border border-outline-gray-2 p-1.5"
              >
                <span class="min-w-20 flex-1 ps-1">
                  {{ __('Page {0}', [page.number]) }} · {{ page.angle }}°
                </span>
                <Button
                  size="sm"
                  :label="__('Rotate 90°')"
                  :disabled="pageBusy"
                  @click="page.angle = (page.angle + 90) % 360"
                />
                <Button
                  size="sm"
                  :label="__('Move up')"
                  :disabled="pageBusy || index === 0"
                  @click="reorder(index, -1)"
                />
                <Button
                  size="sm"
                  :label="__('Move down')"
                  :disabled="pageBusy || index === pages.length - 1"
                  @click="reorder(index, 1)"
                />
                <Button
                  size="sm"
                  :label="__('Remove')"
                  :disabled="pageBusy || pages.length === 1"
                  @click="pages.splice(index, 1)"
                />
              </li>
            </ol>
            <p class="sr-only" role="status">{{ positionMessage }}</p>
            <Button
              :label="__('Reset pages')"
              :disabled="pageBusy || !changedPages"
              @click="
                pages = Array.from({ length: initialPageCount }, (_, i) => ({
                  number: i + 1,
                  angle: 0,
                }))
              "
            />
          </template>
          <FormControl
            v-if="pageOperation === 'rotate'"
            v-model="angle"
            type="select"
            :label="__('Rotation')"
            :options="rotations"
            :disabled="pageBusy"
          />
          <FormControl
            v-if="pageOperation === 'split'"
            v-model="split"
            :label="__('Split after pages')"
            :description="__('Use all, or page numbers such as 2,5. Each part is saved as a new PDF.')"
            :disabled="pageBusy"
          />
          <template v-if="pageOperation === 'merge'">
            <ol class="space-y-1" :aria-label="__('Merge order')">
              <li
                v-for="(item, index) in files"
                :key="item.name"
                class="flex flex-wrap items-center gap-1"
              >
                <span class="min-w-24 flex-1 break-all">{{ index + 1 }}. {{ item.file_name }}</span>
                <Button
                  size="sm"
                  :label="__('Move up')"
                  :disabled="pageBusy || index <= 1"
                  @click="files = movePDF(files, index, -1)"
                />
                <Button
                  size="sm"
                  :label="__('Move down')"
                  :disabled="pageBusy || index === 0 || index === files.length - 1"
                  @click="files = movePDF(files, index, 1)"
                />
                <Button
                  size="sm"
                  :label="__('Remove')"
                  :disabled="pageBusy || index === 0"
                  @click="files.splice(index, 1)"
                />
              </li>
            </ol>
            <form class="flex items-end gap-2" @submit.prevent="findFiles">
              <FormControl
                v-model="query"
                class="flex-1"
                :label="__('Find PDFs in Drive')"
                :disabled="pageBusy"
              />
              <Button
                type="submit"
                :label="__('Search')"
                :loading="searching"
                :disabled="pageBusy || !query.trim()"
              />
            </form>
            <ul class="max-h-32 space-y-1 overflow-y-auto">
              <li
                v-for="match in availableMatches"
                :key="match.name"
                class="flex items-center justify-between gap-2"
              >
                <span class="break-all">{{ match.file_name }}</span>
                <Button
                  size="sm"
                  :label="__('Add')"
                  :disabled="pageBusy || files.length >= 20"
                  @click="files.push(match)"
                />
              </li>
            </ul>
          </template>
          <section v-if="preview" class="space-y-2" :aria-label="__('PDF result preview')">
            <div class="flex flex-wrap items-center gap-2">
              <Button :label="__('Prev')" :disabled="previewPage === 1" @click="previewPage--" />
              <span>{{ previewPage }} / {{ preview.numPages }}</span>
              <Button
                :label="__('Next')"
                :disabled="previewPage === preview.numPages"
                @click="previewPage++"
              />
              <span v-if="outputCount > 1">
                {{ __('This preview contains {0} output files.', [outputCount]) }}
              </span>
            </div>
            <div class="max-h-[50vh] overflow-auto rounded border border-outline-gray-2 bg-surface-gray-2">
              <canvas
                ref="canvas"
                class="mx-auto max-w-full bg-white"
                :aria-label="__('PDF preview page {0}', [previewPage])"
                role="img"
              />
            </div>
          </section>
          <p v-if="pageBusy" role="status">{{ __('Processing PDF…') }}</p>
          <p v-if="pageAlert" role="alert" class="text-ink-red-6">{{ pageAlert }}</p>
        </template>
      </div>

      <!-- TAB 2: Format Conversion & Async Batch Processing -->
      <div v-else-if="activeTab === 'convert'" class="space-y-4">
        <div v-if="convertOutputs.length" class="space-y-2">
          <p role="status" class="font-medium text-ink-green-3">
            {{ __('PDF processing completed') }}
          </p>
          <a
            v-for="output in convertOutputs"
            :key="output.name"
            class="block underline text-ink-blue-6"
            :href="`/drive/f/${encodeURIComponent(output.name)}`"
          >
            {{ output.file_name }}
          </a>
        </div>
        <template v-else>
          <FormControl
            v-model="convertOperation"
            type="select"
            :label="__('Operation')"
            :options="convertOperations"
            :disabled="convertPending"
          />
          <FormControl
            v-model="outputName"
            :label="__('Output file name')"
            :disabled="convertPending"
          />
          <FormControl
            v-if="convertOperation === 'ocr'"
            v-model="language"
            type="select"
            :label="__('OCR language')"
            :options="[
              { label: __('Simplified Chinese and English'), value: 'chi_sim,eng' },
              { label: __('English'), value: 'eng' },
            ]"
            :disabled="convertPending"
          />
          <FormControl
            v-if="convertOperation === 'watermark'"
            v-model="watermark"
            :label="__('Watermark text')"
            :disabled="convertPending"
            maxlength="200"
          />
          <FormControl
            v-model="personal"
            type="checkbox"
            :label="__('Save to my files instead of the current folder')"
            :disabled="convertPending"
          />
          <p v-if="convertPending" role="status">
            {{ __('Processing PDF. You can keep this dialog open to follow progress.') }}
          </p>
          <p v-if="convertError" role="alert" class="text-ink-red-6">{{ convertError }}</p>
        </template>
      </div>

      <!-- TAB 3: Stirling Content Editing Handoff -->
      <div v-else class="space-y-4">
        <template v-if="editEnabled">
          <p>
            {{
              __(
                'Edit page content, annotations or redactions in Stirling on a downloaded copy, then upload the exported PDF back to Drive.'
              )
            }}
          </p>
          <div v-if="editResult" class="space-y-2">
            <p role="status" class="font-medium text-ink-green-3">
              {{ __('Saved as new Drive files.') }}
            </p>
            <RouterLink
              class="inline-block underline text-ink-blue-6"
              :to="{ name: 'drive-File', params: { entityName: editResult.file } }"
              @click="open = false"
            >
              {{ __('Open saved copy') }}
            </RouterLink>
          </div>
          <div v-else-if="editSession" class="space-y-3 rounded-lg border border-outline-gray-2 p-3">
            <div class="flex flex-wrap items-center gap-3">
              <form method="post" action="/api/method/suite.drive.api.pdf_edit.download">
                <input type="hidden" name="ticket" :value="editSession.ticket" />
                <input type="hidden" name="csrf_token" :value="csrfToken" />
                <Button type="submit" :label="__('1. Download editing copy')" />
              </form>
              <a
                :href="editSession.editor_url"
                target="_blank"
                rel="noopener noreferrer"
                class="inline-flex items-center rounded-md border border-outline-gray-2 bg-surface-white px-3 py-1.5 text-xs font-medium text-ink-blue-6 hover:bg-surface-gray-2"
              >
                {{ __('2. Open Stirling PDF ↗') }}
              </a>
            </div>
            <label class="block space-y-1">
              <span class="block text-xs font-medium text-ink-gray-7">
                {{ __('3. Select exported PDF (32 MiB maximum)') }}
              </span>
              <input
                type="file"
                accept="application/pdf,.pdf"
                class="block w-full text-xs"
                @change="editCandidate = $event.target.files?.[0] || null"
              />
            </label>
          </div>
          <Button
            v-else
            variant="solid"
            :loading="beginEdit.loading"
            :label="__('Start editing session')"
            @click="startStirlingSession"
          />
          <p v-if="editError" role="alert" class="text-ink-red-6">{{ editError }}</p>
        </template>
        <div v-else class="space-y-3 rounded-lg border border-outline-gray-2 bg-surface-gray-1 p-3">
          <p>
            {{
              __(
                'External Stirling web editor is not configured on this site. You can convert this PDF to Word to edit text online, or ask an administrator to configure stirling_pdf_editor_url.'
              )
            }}
          </p>
          <Button
            :label="__('Switch to PDF to Word')"
            @click="switchToWordConversion"
          />
        </div>
      </div>
    </div>

    <template #actions>
      <Button :label="__('Close')" :disabled="anyBusy" @click="open = false" />
      <template v-if="activeTab === 'pages' && !pageOutputs.length">
        <Button :label="__('Preview result')" :disabled="pageBusy || !canPreview" @click="generatePreview" />
        <Button
          variant="solid"
          :label="__('Save as new Drive file')"
          :disabled="pageBusy || !receipt"
          @click="saveNewFiles"
        />
      </template>
      <template v-else-if="activeTab === 'convert' && !convertOutputs.length">
        <Button
          variant="solid"
          :label="jobName ? __('Check progress') : __('Start processing')"
          :loading="convertPending"
          :disabled="convertPending || (convertOperation === 'watermark' && !watermark.trim())"
          @click="submitConvert"
        />
      </template>
      <template v-else-if="activeTab === 'stirling' && editEnabled && editSession && !editResult">
        <Button
          variant="solid"
          :loading="editBusy"
          :disabled="!editCandidate || editBusy"
          :label="__('Save as new Drive file')"
          @click="checkinStirlingPdf"
        />
      </template>
    </template>
  </Dialog>
</template>
