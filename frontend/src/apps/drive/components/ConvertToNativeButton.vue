<template>
  <Button
    v-if="target"
    class="hidden sm:inline-flex"
    :label="__('Convert to Suite document')"
    :title="__('Convert to Suite document')"
    @click="convert"
  />
</template>
<script setup>
import { computed } from 'vue'
import { Button } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { detectConversionTarget } from '@/apps/drive/utils/officeConversion'
import { requestConversion } from '@/apps/drive/utils/officeConversionRunner'

// The opener of an uploaded DOCX/XLSX is the place people look for "convert",
// so surface it there instead of only in the list context menu. The dialog
// itself lives app-wide (DriveLayout) and does the inspection.
const props = defineProps({ entity: { type: Object, default: null } })

const target = computed(() => detectConversionTarget(props.entity))

function convert() {
  if (props.entity) requestConversion(props.entity)
}
</script>
