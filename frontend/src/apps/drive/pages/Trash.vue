<template>
  <GenericPage
    :get-entities="getTrash"
    :empty="{
      icon: LucideTrash,
      title: __('Trash is empty'),
      description: __('Trashed files will show up here - you can restore them.'),
    }"
  />
</template>

<script setup>
import { translate as __ } from '@/boot/translation'
import GenericPage from '@/apps/drive/components/GenericPage.vue'
import { getTrash } from '@/apps/drive/resources/files'
import LucideTrash from '~icons/lucide/trash'
</script>
