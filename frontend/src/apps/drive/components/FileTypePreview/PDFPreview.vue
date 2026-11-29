<template>
  <div v-if="isMobile" class="flex flex-col gap-3 w-96 h-full justify-between grow">
    <div v-if="toolsEnabled" class="flex flex-wrap gap-2 justify-center items-center">
      <Button :label="__('Edit & process PDF')" @click="openWorkspace('pages')" />
      <Button v-if="editEnabled" :label="__('Edit in Stirling')" @click="openWorkspace('stirling')" />
      <Button :label="__('PDF to Word')" @click="openWorkspace('convert', 'word')" />
      <Button :label="__('PDF to Excel')" @click="openWorkspace('convert', 'excel')" />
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
      :aria-label="__('Edit & process PDF')"
      class="flex items-center justify-end gap-2 w-full max-w-[80vw] pb-2"
    >
      <button
        v-for="action in actions"
        :key="action.key"
        type="button"
        :data-testid="`pdf-action-${action.key}`"
        class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-2 border border-outline-gray-2 bg-surface-base text-xs text-ink-gray-7 shadow-sm hover:bg-surface-gray-2 hover:text-ink-gray-9"
        @click="openWorkspace(action.tab, action.operation)"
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
  <PDFWorkspaceDialog
    v-if="workspaceOpen"
    :key="`${previewEntity.name}-${workspaceTab}-${workspaceOperation}`"
    v-model="workspaceOpen"
    :file="previewEntity"
    :initial-tab="workspaceTab"
    :initial-operation="workspaceOperation"
    :edit-enabled="editEnabled"
  />
</template>

<script setup>
import { translate as __ } from '@/boot/translation'
import { ref, computed, watch, onMounted } from 'vue'
import { Skeleton, Button, createResource } from 'frappe-ui'
import { breakpointsTailwind, useBreakpoints } from '@vueuse/core'
// Shared with mail's attachment viewer: one pdf.js instance, one worker asset. That module wires
// up the worker too — workerSrc has to be set on the instance that opens the document.
import { pdfjs } from '@/utils/pdfjs'
import PDFWorkspaceDialog from '@/apps/drive/components/PDFWorkspaceDialog.vue'
import { pdfToolsConfig } from '@/apps/drive/resources/permissions'
import LucideFileCog from '~icons/lucide/file-cog'
import LucideExternalLink from '~icons/lucide/external-link'
import LucideFileText from '~icons/lucide/file-text'
import LucideFileSpreadsheet from '~icons/lucide/file-spreadsheet'

const breakpoints = useBreakpoints(breakpointsTailwind)
const isMobile = breakpoints.smaller('sm')

const props = defineProps({ previewEntity: Object })
const src = computed(
  () => `/api/method/suite.drive.api.files.get_file_content?entity_name=${props.previewEntity.name}`
)

const toolsEnabled = computed(() => Boolean(pdfToolsConfig.data?.enabled))
const editAvailability = createResource({
  url: 'suite.drive.api.pdf_edit.availability',
  method: 'GET',
  auto: true,
})
const editEnabled = computed(() => Boolean(editAvailability.data?.enabled))

const actions = computed(() => {
  const list = [
    { key: 'workspace', tab: 'pages', operation: '', label: __('Edit & process PDF'), icon: LucideFileCog },
  ]
  if (editEnabled.value) {
    list.push({
      key: 'stirling',
      tab: 'stirling',
      operation: '',
      label: __('Edit in Stirling'),
      icon: LucideExternalLink,
    })
  }
  list.push(
    { key: 'word', tab: 'convert', operation: 'word', label: __('PDF to Word'), icon: LucideFileText },
    { key: 'excel', tab: 'convert', operation: 'excel', label: __('PDF to Excel'), icon: LucideFileSpreadsheet }
  )
  return list
})

const workspaceOpen = ref(false)
const workspaceTab = ref('pages')
const workspaceOperation = ref('')

function openWorkspace(tab, operation = '') {
  workspaceTab.value = tab
  workspaceOperation.value = operation
  workspaceOpen.value = true
}

onMounted(() => {
  if (!pdfToolsConfig.fetched) pdfToolsConfig.fetch()
})

const scale = ref(1)
const canvasRef = ref(null)
const currentPage = ref(1)
const totalPages = ref(0)
const loading = ref(true)
let pdfDoc = null

const renderPage = async (pageNum) => {
  if (!pdfDoc) return
  loading.value = true
  const page = await pdfDoc.getPage(pageNum)
  const viewport = page.getViewport({ scale: scale.value })
  const canvas = canvasRef.value
  const context = canvas.getContext('2d')
  canvas.height = viewport.height
  canvas.width = viewport.width
  await page.render({ canvasContext: context, viewport }).promise
  loading.value = false
}

watch(
  src,
  async (val) => {
    if (!isMobile.value) return
    pdfDoc = await pdfjs.getDocument(val).promise
    totalPages.value = pdfDoc.numPages
    currentPage.value = 1
    renderPage(1)
  },
  { immediate: true }
)

watch([currentPage, scale], () => renderPage(currentPage.value))
</script>
