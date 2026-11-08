<template>
  <Dialog v-model:open="open" :title="__('Convert to Suite document')" size="lg"
    :dismissible="!busy" :show-close-button="!busy">
    <div class="space-y-4 text-base text-ink-gray-8">
      <p v-if="entity" class="font-medium truncate">{{ entity.file_name }}</p>
      <p>{{ __('The original file is kept. A new native document is created in the same folder and opened in its editor.') }}</p>
      <p v-if="inspection">
        {{ __('Target') }}:
        <strong>{{ inspection.target === 'writer' ? __('Writer document') : __('Sheets spreadsheet') }}</strong>
      </p>

      <p v-if="inspecting" role="status">{{ __('Checking what may be lost...') }}</p>
      <template v-else-if="inspection">
        <div v-if="inspection.lines.length" class="space-y-1">
          <p class="font-medium">{{ __('The following will not be preserved:') }}</p>
          <ul class="list-disc pl-5">
            <li v-for="(line, i) in inspection.lines" :key="i">{{ line }}</li>
          </ul>
        </div>
        <p v-else>{{ __('No compatibility issues detected.') }}</p>
        <FormControl v-model="autoFromNowOn" type="checkbox"
          :label="__('Automatically convert uploaded DOCX/XLSX from now on')"
          :description="__('Files with formulas or formatting that cannot be preserved will still ask for confirmation.')" />
      </template>

      <p v-if="error" role="alert" class="text-ink-red-6">{{ error }}</p>
    </div>
    <template #actions>
      <Button :label="__('Cancel')" :disabled="busy" @click="open = false" />
      <Button variant="solid" :label="__('Convert')" :loading="busy"
        :disabled="busy || inspecting || !inspection || !!error" @click="submit" />
    </template>
  </Dialog>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Button, Dialog, FormControl } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { useEmitter } from '@/apps/drive/utils/useEmitter'
import { readAutoConvert, writeAutoConvert } from '@/apps/drive/utils/officeConversion'
import {
  CONVERT_EVENT,
  inspectConversion,
  runConversion,
} from '@/apps/drive/utils/officeConversionRunner'

const router = useRouter()
const open = ref(false)
const entity = ref(null)
const inspection = ref(null)
const inspecting = ref(false)
const busy = ref(false)
const error = ref('')
const autoFromNowOn = ref(readAutoConvert())

useEmitter(CONVERT_EVENT, async (payload = {}) => {
  const picked = payload.entity
  if (!picked) return
  entity.value = picked
  inspection.value = null
  error.value = ''
  inspecting.value = true
  open.value = !payload.auto // auto mode stays quiet while inspecting
  try {
    inspection.value = await inspectConversion(picked)
  } catch (e) {
    error.value = __('Could not read the source file. Conversion is unavailable.') + ` (${e?.message || e})`
  } finally {
    inspecting.value = false
  }

  // Auto mode converts immediately only when nothing would be lost; anything
  // ambiguous (or a failed inspection) falls back to the confirmation dialog.
  if (payload.auto && !error.value && inspection.value && !inspection.value.lines.length) {
    await submit()
  } else {
    open.value = true
  }
})

async function submit() {
  if (!inspection.value || !entity.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    if (autoFromNowOn.value) writeAutoConvert(true)
    const { target, id } = await runConversion(entity.value, inspection.value)
    const query = { import_from: entity.value.name }
    if (target === 'writer') {
      router.push({ name: 'writer-document', params: { id }, query })
    } else {
      router.push({ name: 'sheets-editor', params: { id }, query })
    }
    open.value = false
  } catch (e) {
    // The original upload is never touched; a failed create leaves no output.
    error.value = __('Conversion failed. The original file was left untouched.') + ` (${e?.message || e})`
    open.value = true
  } finally {
    busy.value = false
  }
}
</script>
