<script setup lang="ts">
import { Badge, Button, createResource, usePageMeta } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { appDocumentTitle } from '@/utils/documentTitle'
import { useRouter } from 'vue-router'

/**
 * Spreadsheet Center — the Document Studio list of `DS Univer Sheet`
 * documents, through the whitelisted `suite.document_studio.univer_api.*`
 * methods. Opening a row mounts the Univer editor (SheetsEditor.vue).
 */
interface SheetRow {
  name: string
  title: string
  modified?: string | null
  creation?: string | null
}

const sheets = createResource({
  url: 'suite.document_studio.univer_api.list_univer_sheets',
})
sheets.fetch()

const router = useRouter()

function openNew() {
  router.push({ name: 'studio-sheet-new' })
}

function openSheet(row: SheetRow) {
  router.push({ name: 'studio-sheet-editor', params: { name: row.name } })
}

function formatWhen(value?: string | null) {
  if (!value) return ''
  return value.slice(0, 16).replace('T', ' ')
}

usePageMeta(() => ({ title: appDocumentTitle(__('Spreadsheets'), 'Document Studio') }))
</script>

<template>
  <div class="flex h-full flex-col">
    <header class="flex items-center justify-between border-b border-outline-gray-2 px-5 py-2.5">
      <h2 class="text-lg font-semibold text-ink-gray-9">{{ __('Spreadsheets') }}</h2>
      <Button variant="solid" :label="__('New Spreadsheet')" @click="openNew" />
    </header>

    <div class="flex-1 overflow-y-auto p-5">
      <div
        v-if="sheets.loading"
        class="text-sm text-ink-gray-6"
      >
        {{ __('Loading…') }}
      </div>

      <div
        v-else-if="!sheets.data?.length"
        class="flex flex-col items-center gap-3 py-20 text-center"
      >
        <p class="text-sm text-ink-gray-6">
          {{ __('No spreadsheets yet. Create a quotation workbook to get started.') }}
        </p>
        <Button variant="solid" :label="__('New Spreadsheet')" @click="openNew" />
      </div>

      <ul v-else class="flex flex-col divide-y divide-outline-gray-2 overflow-hidden rounded-lg border border-outline-gray-2 bg-surface-base">
        <li
          v-for="row in sheets.data"
          :key="row.name"
          class="flex cursor-pointer items-center justify-between px-4 py-3 transition hover:bg-surface-gray-1"
          @click="openSheet(row)"
        >
          <span class="truncate text-sm font-medium text-ink-gray-9">{{ row.title }}</span>
          <div class="flex items-center gap-3">
            <Badge variant="subtle" :label="row.name" />
            <span class="text-xs text-ink-gray-6">{{ formatWhen(row.modified) }}</span>
          </div>
        </li>
      </ul>
    </div>
  </div>
</template>
