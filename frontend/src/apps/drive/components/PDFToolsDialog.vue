<template>
  <Dialog v-model:open="open" :title="__('Process PDF')" size="xl" :dismissible="!pending" :show-close-button="!pending" @close="emit('close')">
    <div class="space-y-4 text-base text-ink-gray-8">
      <p>{{ __('Results are saved as new files. Originals are never overwritten.') }}</p>
      <FormControl v-if="initialOperation !== 'merge'" v-model="operation" type="select"
        :label="__('Operation')" :options="pdfOperations()" :disabled="pending" />
      <div v-if="operation === 'merge'" class="space-y-2">
        <p>{{ __('Merge order') }}</p>
        <div v-for="(file, index) in files" :key="file.name" class="flex items-center gap-2">
          <span class="min-w-0 flex-1 truncate">{{ index + 1 }}. {{ file.file_name }}</span>
          <Button :label="__('Move up')" :disabled="pending || index === 0" @click="files = movePDF(files, index, -1)" />
          <Button :label="__('Move down')" :disabled="pending || index === files.length - 1" @click="files = movePDF(files, index, 1)" />
        </div>
      </div>
      <FormControl v-model="outputName" :label="__('Output file name')" :disabled="pending" />
      <FormControl v-if="operation === 'split'" v-model="pages" :label="__('Split after pages')"
        :description="__('Use all, or page numbers such as 2,5. Each part is saved as a new PDF.')" :disabled="pending" />
      <FormControl v-if="operation === 'ocr'" v-model="language" type="select" :label="__('OCR language')"
        :options="[{label: __('English'), value: 'eng'}, {label: __('Simplified Chinese and English'), value: 'chi_sim,eng'}]" :disabled="pending" />
      <FormControl v-if="operation === 'watermark'" v-model="watermark" :label="__('Watermark text')" :disabled="pending" />
      <FormControl v-model="personal" type="checkbox" :label="__('Save to my files instead of the current folder')" :disabled="pending" />
      <p v-if="pending" role="status">{{ __('Processing PDF. You can keep this dialog open to follow progress.') }}</p>
      <p v-if="error" role="alert" class="text-ink-red-6">{{ error }}</p>
      <div v-if="outputs.length" class="space-y-2">
        <p>{{ __('PDF processing completed') }}</p>
        <a v-for="file in outputs" :key="file.name" class="block underline text-ink-blue-6"
          :href="`/drive/f/${encodeURIComponent(file.name)}`">{{ file.file_name }}</a>
      </div>
    </div>
    <template #actions>
      <Button :label="__('Close')" :disabled="pending" @click="open = false" />
      <Button v-if="!outputs.length" variant="solid" :label="jobName ? __('Check progress') : __('Process PDF')" :loading="pending"
        :disabled="pending || (operation === 'watermark' && !watermark.trim())" @click="submit" />
    </template>
  </Dialog>
</template>
<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { Button, Dialog, FormControl, createResource } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { pdfOperations, movePDF } from '@/apps/drive/utils/pdfTools'

const props = defineProps({ entities: Array, initialOperation: String })
const emit = defineEmits(['close', 'success'])
const open = ref(true)
const files = ref([...props.entities])
const outputFolder = props.entities[0]?.folder
const operation = ref(props.initialOperation)
const outputName = ref('')
const pages = ref('all')
const watermark = ref('')
const language = ref('eng')
const personal = ref(false)
const pending = ref(false)
const error = ref('')
const outputs = ref([])
const jobName = ref('')
let timer
let disposed = false
const start = createResource({ url: 'suite.drive.api.stirling_pdf.start_job', method: 'POST' })
const status = createResource({ url: 'suite.drive.api.stirling_pdf.get_job', method: 'GET' })

watch(operation, () => { outputName.value = '' })
onBeforeUnmount(() => { disposed = true; clearTimeout(timer) })

async function poll(name) {
  if (disposed) return
  try {
    const result = await status.fetch({ job_name: name })
    if (disposed) return
    if (result.status === 'Completed') {
      outputs.value = result.outputs
      pending.value = false
      emit('success', result.outputs)
    } else if (result.status === 'Failed') {
      error.value = result.error ? __(result.error) : __('PDF processing failed')
      pending.value = false
      jobName.value = ''
    } else {
      timer = setTimeout(() => poll(name), 2000)
    }
  } catch {
    if (!disposed) {
      pending.value = false
      error.value = __('Could not read PDF job status. Please check your connection and permissions.')
    }
  }
}
async function submit() {
  pending.value = true
  error.value = ''
  try {
    if (jobName.value) { await poll(jobName.value); return }
    const result = await start.submit({ operation: operation.value, source_ids: files.value.map(f => f.name),
      output_name: outputName.value.trim(), folder: personal.value ? '__personal__' : outputFolder,
      options: { pages: pages.value, languages: language.value.split(','), text: watermark.value } })
    jobName.value = result.name
    await poll(result.name)
  } catch {
    pending.value = false
    error.value = __('Could not start PDF processing. Check the PDF tools settings and output folder permissions.')
  }
}
</script>
