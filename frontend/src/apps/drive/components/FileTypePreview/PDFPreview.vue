<template>
  <div v-if="isMobile" class="flex flex-col gap-3 w-96 h-full justify-between grow">
    <div v-if="toolsEnabled" class="flex flex-wrap gap-2 justify-center items-center">
      <Button :label="__('Process PDF')" @click="openTools('compress')" />
      <Button :label="__('PDF to Word')" @click="openTools('word')" />
      <Button :label="__('PDF to Excel')" @click="openTools('excel')" />
    </div>
    <div class="flex gap-2 justify-center items-center">
      <Button @click="scale -= 0.25" :disabled="scale <= 0.25" label="-" />
      <span class="text-sm">{{ Math.round(scale * 100) }}%</span>
      <Button @click="scale += 0.25" :disabled="scale >= 2" label="+" />
    </div>
    <div class="grow flex items-center justify-center border rounded-1 max-h-[70vh] overflow-auto">
      <Skeleton v-if="loading" class="w-full h-[70vh] rounded-1" />
      <canvas ref="canvasRef" :class="{ hidden: loading }" class="rounded-1" />
    </div>
    <div v-if="totalPages" class="flex gap-2 justify-center items-center">
      <Button :label="__('Prev')" :disabled="currentPage <= 1" @click="currentPage--" />
      <span class="text-sm">{{ currentPage }} / {{ totalPages }}</span>
      <Button :label="__('Next')" :disabled="currentPage >= totalPages" @click="currentPage++" />
    </div>
  </div>
  <div v-else class="w-full h-full flex flex-col items-center">
    <!-- The built-in PDF viewer is a browser plugin: its print/download/rotate bar is
         outside the page and cannot take extra buttons. Ours sit right above it, so
         they are visible whenever the PDF is open instead of only in the list menu. -->
    <div
      v-if="toolsEnabled"
      data-testid="pdf-action-rail"
      role="toolbar"
      :aria-label="__('Process PDF')"
      class="flex items-center justify-end gap-2 w-full max-w-[80vw] pb-2"
    >
      <button
        v-for="action in actions"
        :key="action.operation"
        type="button"
        :data-testid="`pdf-action-${action.operation}`"
        class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-2 border border-outline-gray-2 bg-surface-base text-xs text-ink-gray-7 shadow-sm hover:bg-surface-gray-2 hover:text-ink-gray-9"
        @click="openTools(action.operation)"
      >
        <component :is="action.icon" class="size-3.5" />
        <span>{{ action.label }}</span>
      </button>
    </div>
    <embed
      :src
      type="application/pdf"
      class="w-full grow min-h-0 max-h-[80vh] max-w-[80vw] self-center"
    />
  </div>
  <PDFToolsDialog
    v-if="dialogOperation"
    :entities="[previewEntity]"
    :initial-operation="dialogOperation"
    @close="dialogOperation = ''"
  />
</template>

<script setup>
import { translate as __ } from '@/boot/translation'
import { ref, computed, watch, onMounted } from 'vue'
import { Skeleton, Button } from 'frappe-ui'
import { breakpointsTailwind, useBreakpoints } from '@vueuse/core'
// Shared with mail's attachment viewer: one pdf.js instance, one worker asset. That module wires
// up the worker too — workerSrc has to be set on the instance that opens the document.
import { pdfjs } from '@/utils/pdfjs'
import PDFToolsDialog from '@/apps/drive/components/PDFToolsDialog.vue'
import { pdfToolsConfig } from '@/apps/drive/resources/permissions'
import LucideFileCog from '~icons/lucide/file-cog'
import LucideFileText from '~icons/lucide/file-text'
import LucideFileSpreadsheet from '~icons/lucide/file-spreadsheet'

const breakpoints = useBreakpoints(breakpointsTailwind)
const isMobile = breakpoints.smaller('sm')

const props = defineProps({ previewEntity: Object })
const src = computed(
  () => `/api/method/suite.drive.api.files.get_file_content?entity_name=${props.previewEntity.name}`
)

const toolsEnabled = computed(() => Boolean(pdfToolsConfig.data?.enabled))
const actions = computed(() => [
  { operation: 'compress', label: __('Process PDF'), icon: LucideFileCog },
  { operation: 'word', label: __('PDF to Word'), icon: LucideFileText },
  { operation: 'excel', label: __('PDF to Excel'), icon: LucideFileSpreadsheet },
])
const dialogOperation = ref('')

function openTools(operation) {
  dialogOperation.value = operation
}

if (!pdfToolsConfig.fetched) pdfToolsConfig.fetch().catch(() => {})

const canvasRef = ref(null)
const currentPage = ref(1)
const totalPages = ref(0)
const scale = ref(1)
const loading = ref(true)
let pdfDoc = null

async function loadPDF() {
  loading.value = true
  const task = pdfjs.getDocument(src.value)
  pdfDoc = await task.promise
  totalPages.value = pdfDoc.numPages
  await renderPage(currentPage.value)
  loading.value = false
}

async function renderPage(num) {
  if (!pdfDoc || !canvasRef.value) return
  const page = await pdfDoc.getPage(num)
  const viewport = page.getViewport({ scale: scale.value })
  const canvas = canvasRef.value
  canvas.height = viewport.height
  canvas.width = viewport.width
  await page.render({ canvasContext: canvas.getContext('2d'), viewport }).promise
}

watch(currentPage, (num) => renderPage(num))
watch(scale, () => renderPage(currentPage.value))

onMounted(() => {
  if (isMobile.value) loadPDF()
})
</script>
