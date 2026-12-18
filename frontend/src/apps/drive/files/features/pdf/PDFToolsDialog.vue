<template>
  <AdaptiveDialog
    :open="open"
    :title="__('Process PDF')"
    :dismissible="!pending"
    :show-close-button="!pending"
    @update:open="setOpen"
  >
    <div class="space-y-4 text-base text-ink-gray-8">
      <p>{{ __('Results are saved as new files. Originals are never overwritten.') }}</p>
      <FormControl
        v-model="operation"
        type="select"
        :label="__('Operation')"
        :options="operationOptions"
        :disabled="pending"
      />
      <div v-if="operation === 'merge'" class="space-y-2">
        <p>{{ __('Merge order') }}</p>
        <div v-for="(file, index) in mergeFiles" :key="file.name" class="flex items-center gap-2">
          <span class="min-w-0 flex-1 truncate">{{ index + 1 }}. {{ file.title }}</span>
          <Button
            :label="__('Move up')"
            :disabled="pending || index === 0"
            @click="moveMergeFile(index, -1)"
          />
          <Button
            :label="__('Move down')"
            :disabled="pending || index === mergeFiles.length - 1"
            @click="moveMergeFile(index, 1)"
          />
          <Button
            :label="__('Remove')"
            :disabled="pending || mergeFiles.length <= 1"
            @click="removeMergeFile(index)"
          />
        </div>
        <div v-for="file in availableCandidates" :key="file.name" class="flex items-center gap-2">
          <span class="min-w-0 flex-1 truncate text-ink-gray-6">{{ file.title }}</span>
          <Button :label="__('Add')" :disabled="pending" @click="addMergeFile(file)" />
        </div>
      </div>
      <FormControl v-model="outputName" :label="__('Output file name')" :disabled="pending" />
      <FormControl
        v-if="operation === 'split'"
        v-model="pages"
        :label="__('Split after pages')"
        :description="__('Use all, or page numbers such as 2,5. Each part is saved as a new PDF.')"
        :disabled="pending"
      />
      <FormControl
        v-if="operation === 'ocr'"
        v-model="language"
        type="select"
        :label="__('OCR language')"
        :options="[
          { label: __('English'), value: 'eng' },
          { label: __('Simplified Chinese and English'), value: 'chi_sim,eng' },
        ]"
        :disabled="pending"
      />
      <FormControl
        v-if="operation === 'watermark'"
        v-model="watermark"
        :label="__('Watermark text')"
        :disabled="pending"
      />
      <FormControl
        v-model="personal"
        type="checkbox"
        :label="__('Save to my files instead of the current folder')"
        :disabled="pending"
      />
      <p v-if="pending" role="status">
        {{ __('Processing PDF. You can keep this dialog open to follow progress.') }}
      </p>
      <p v-if="error" role="alert" class="text-ink-red-6">{{ error }}</p>
      <div v-if="outputs.length" class="space-y-2">
        <p>{{ __('PDF processing completed') }}</p>
        <a
          v-for="file in outputs"
          :key="file.name"
          class="block text-ink-blue-6 underline"
          :href="driveNodeRoute({ name: file.name, title: file.file_name, kind: 'file' }).path"
        >
          {{ file.file_name }}
        </a>
      </div>
    </div>
    <template #actions>
      <Button :label="__('Close')" :disabled="pending" @click="setOpen(false)" />
      <Button
        v-if="!outputs.length"
        variant="solid"
        :label="jobName ? __('Check progress') : __('Process PDF')"
        :loading="pending"
        :disabled="!canSubmit"
        @click="submit"
      />
    </template>
  </AdaptiveDialog>
</template>

<script setup lang="ts">
import { Button, FormControl } from 'frappe-ui'
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { driveNodeRoute } from '@/apps/drive'
import AdaptiveDialog from '@/platform/feedback/AdaptiveDialog.vue'
import { translate as __ } from '@/platform/translation'

import { getPdfJob, startPdfJob } from '../integrations/api'

type PdfChoice = { name: string; title: string }

const props = defineProps<{
  open: boolean
  node: string
  title: string
  folder?: string | null
  candidates: PdfChoice[]
}>()
const emit = defineEmits<{
  'update:open': [value: boolean]
  completed: []
}>()

const operation = ref('compress')
const outputName = ref('')
const pages = ref('all')
const watermark = ref('')
const language = ref('eng')
const personal = ref(false)
const pending = ref(false)
const error = ref('')
const outputs = ref<{ name: string; file_name: string }[]>([])
const jobName = ref('')
const mergeFiles = ref<PdfChoice[]>([])
let timer: ReturnType<typeof setTimeout> | undefined
let disposed = false

const operationOptions = computed(() => [
  { label: __('Compress'), value: 'compress' },
  { label: __('Merge'), value: 'merge' },
  { label: __('Split'), value: 'split' },
  { label: __('OCR'), value: 'ocr' },
  { label: __('PDF to Word'), value: 'word' },
  { label: __('PDF to Excel'), value: 'excel' },
  { label: __('Add watermark'), value: 'watermark' },
])

const allCandidates = computed(() => {
  const seen = new Map<string, PdfChoice>()
  seen.set(props.node, { name: props.node, title: props.title })
  for (const candidate of props.candidates) {
    if (!seen.has(candidate.name)) seen.set(candidate.name, candidate)
  }
  return [...seen.values()]
})

const availableCandidates = computed(() =>
  allCandidates.value.filter(
    (candidate) => !mergeFiles.value.some((selected) => selected.name === candidate.name),
  ),
)

const canSubmit = computed(() => {
  if (operation.value === 'merge' && mergeFiles.value.length < 2) return false
  if (operation.value === 'watermark' && !watermark.value.trim()) return false
  return !pending.value
})

function reset() {
  clearTimeout(timer)
  operation.value = 'compress'
  outputName.value = ''
  pages.value = 'all'
  watermark.value = ''
  language.value = 'eng'
  personal.value = false
  pending.value = false
  error.value = ''
  outputs.value = []
  jobName.value = ''
  mergeFiles.value = [{ name: props.node, title: props.title }]
}

watch(
  () => props.open,
  (open) => {
    if (open) reset()
    else {
      clearTimeout(timer)
      pending.value = false
    }
  },
  { immediate: true },
)

function setOpen(value: boolean) {
  if (!value && pending.value) return
  emit('update:open', value)
}

function addMergeFile(file: PdfChoice) {
  mergeFiles.value.push(file)
}

function removeMergeFile(index: number) {
  if (mergeFiles.value.length > 1) mergeFiles.value.splice(index, 1)
}

function moveMergeFile(index: number, delta: number) {
  const target = index + delta
  if (target < 0 || target >= mergeFiles.value.length) return
  const next = [...mergeFiles.value]
  const [item] = next.splice(index, 1)
  if (item) next.splice(target, 0, item)
  mergeFiles.value = next
}

async function poll(name: string) {
  if (disposed) return
  try {
    const result = await getPdfJob(name)
    if (disposed) return
    if (result.status === 'Completed') {
      outputs.value = result.outputs ?? []
      pending.value = false
      jobName.value = ''
      emit('completed')
    } else if (result.status === 'Failed') {
      error.value = result.error ? __(result.error) : __('PDF processing failed')
      pending.value = false
      jobName.value = ''
    } else {
      timer = setTimeout(() => void poll(name), 2000)
    }
  } catch {
    if (!disposed) {
      pending.value = false
      error.value = __(
        'Could not read PDF job status. Please check your connection and permissions.',
      )
    }
  }
}

async function submit() {
  if (!canSubmit.value) return
  pending.value = true
  error.value = ''
  try {
    if (jobName.value) {
      await poll(jobName.value)
      return
    }
    const sourceIds = (
      operation.value === 'merge' ? mergeFiles.value : [{ name: props.node, title: props.title }]
    ).map((file) => file.name)
    const result = await startPdfJob({
      operation: operation.value,
      source_ids: JSON.stringify(sourceIds),
      output_name: outputName.value.trim(),
      folder: personal.value ? '__personal__' : (props.folder ?? ''),
      options: JSON.stringify({
        pages: pages.value,
        languages: language.value.split(','),
        text: watermark.value,
      }),
    })
    jobName.value = result.name
    await poll(result.name)
  } catch (caught) {
    pending.value = false
    error.value =
      caught instanceof Error
        ? caught.message
        : __(
            'Could not start PDF processing. Check the PDF tools settings and output folder permissions.',
          )
  }
}

onBeforeUnmount(() => {
  disposed = true
  clearTimeout(timer)
})
</script>
