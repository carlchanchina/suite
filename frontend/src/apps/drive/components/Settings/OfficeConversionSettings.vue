<template>
  <div class="space-y-2">
    <h3 class="font-semibold text-md mt-4">{{ __('Office conversion') }}</h3>
    <FormControl v-model="enabled" type="checkbox"
      :label="__('Automatically convert uploaded DOCX/XLSX into Suite documents')"
      :description="__('Off by default. Files with formulas or formatting that cannot be preserved still ask for confirmation.')" />
    <p class="text-sm text-ink-gray-7">
      {{ __('This preference is kept on this device. The original upload is always preserved.') }}
    </p>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { FormControl } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { readAutoConvert, writeAutoConvert } from '@/apps/drive/utils/officeConversion'

const enabled = ref(readAutoConvert())
watch(enabled, (value) => writeAutoConvert(value))
</script>
