<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Badge, Button, Icon as FeatherIcon, createResource, usePageMeta } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { driveReturnFromQuery, safeStudioPath } from '@/utils/appNavigation'
import { appDocumentTitle } from '@/utils/documentTitle'

interface Row {
  name: string
  title?: string
  category?: string
  data_source?: string
  state?: string
  editor_type?: string
  output_file?: string
  file_type?: string
  is_folder?: boolean
  modified?: string
}

interface Workbench {
  templates: Row[]
  mappings: Row[]
  sheets: Row[]
  generations: Row[]
  recent_files: Row[]
  favourite_files: Row[]
  is_admin: boolean
}

const router = useRouter()
const route = useRoute()
const workbench = createResource<Workbench>({
  url: 'suite.document_studio.api.get_workbench',
})
workbench.fetch()

const returnToDrive = computed(() => driveReturnFromQuery(route.query))
const studioReturnQuery = computed(() => {
  const studioPath = safeStudioPath(route.fullPath)
  return studioPath ? { return_to: studioPath } : {}
})

usePageMeta(() => ({ title: appDocumentTitle(__('Document Studio'), 'Document Studio') }))

const recent = computed(() => workbench.data?.recent_files ?? [])
const favourites = computed(() => workbench.data?.favourite_files ?? [])
const sheets = computed(() => workbench.data?.sheets ?? [])
const generations = computed(() => workbench.data?.generations ?? [])
const isAdmin = computed(() => Boolean(workbench.data?.is_admin))

interface SectionCard {
  key: string
  label: string
  description: string
  icon: string
  to?: { name: string; query?: Record<string, string> }
  href?: string
}

const sections = computed<SectionCard[]>(() => {
  const items: SectionCard[] = [
    {
      key: 'files',
      label: __('All Files'),
      description: __('Browse Drive — one file store, one permission model'),
      to: { name: 'drive-Home', query: studioReturnQuery.value },
      icon: '📁',
    },
    {
      key: 'processing',
      label: __('文档处理中心'),
      description: __('Review OCR, structured extraction and source documents'),
      href: '/desk/wekona-documents/document-workbench',
      icon: '🔍',
    },
    {
      key: 'outline',
      label: __('AI 试验大纲'),
      description: __('Draft or review trial outlines from authorized records'),
      to: { name: 'studio-trial-outline' },
      icon: '🧪',
    },
    {
      key: 'templates',
      label: __('Template Center'),
      description: __('Word, Excel, Univer and business templates'),
      to: { name: 'studio-templates' },
      icon: '📄',
    },
    {
      key: 'workbooks',
      label: __('Workbooks'),
      description: __('Univer spreadsheets and Writer drafts'),
      to: { name: 'studio-sheets' },
      icon: '📊',
    },
  ]
  if (isAdmin.value) {
    items.push({
      key: 'admin',
      label: __('Management'),
      description: __('Mappings, field dictionary, template versions, generation log'),
      to: { name: 'studio-mappings' },
      icon: '⚙️',
    })
  }
  return items
})

function when(value?: string) {
  if (!value) return ''
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString()
}

function openFile(row: Row) {
  if (!row.name) return
  router.push({
    name: row.is_folder ? 'drive-Folder' : 'drive-File',
    params: { entityName: row.name },
    query: studioReturnQuery.value,
  })
}

function openSheet(row: Row) {
  if (row.name) router.push({ name: 'studio-sheet-editor', params: { name: row.name } })
}
</script>

<template>
  <div class="h-full overflow-y-auto">
    <div class="mx-auto max-w-6xl px-6 py-8">
      <RouterLink
        v-if="returnToDrive"
        :to="returnToDrive"
        class="mb-4 inline-flex items-center gap-1.5 text-sm text-ink-gray-6 transition hover:text-ink-gray-9"
      >
        <FeatherIcon name="arrow-left" class="size-4" />
        {{ __('Back to Drive') }}
      </RouterLink>

      <header class="mb-8">
        <h1 class="text-2xl font-semibold text-ink-gray-9">{{ __('Document Studio') }}</h1>
        <p class="mt-1 text-sm text-ink-gray-6">
          {{ __('One workbench for Drive files, templates, workbooks and AI documents.') }}
        </p>
      </header>

      <!-- Section entries -->
      <section class="mb-10">
        <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <template v-for="item in sections" :key="item.key">
            <a
              v-if="item.href"
              :href="item.href"
              class="rounded-lg border border-outline-gray-2 bg-surface-white p-4 transition hover:border-outline-gray-3 hover:shadow-sm"
            >
              <div class="flex items-start gap-3">
                <span class="text-xl" aria-hidden="true">{{ item.icon }}</span>
                <div>
                  <div class="font-medium text-ink-gray-9">{{ item.label }}</div>
                  <div class="mt-0.5 text-xs text-ink-gray-6">{{ item.description }}</div>
                </div>
              </div>
            </a>
            <RouterLink
              v-else-if="item.to"
              :to="item.to"
              class="rounded-lg border border-outline-gray-2 bg-surface-white p-4 transition hover:border-outline-gray-3 hover:shadow-sm"
            >
              <div class="flex items-start gap-3">
                <span class="text-xl" aria-hidden="true">{{ item.icon }}</span>
                <div>
                  <div class="font-medium text-ink-gray-9">{{ item.label }}</div>
                  <div class="mt-0.5 text-xs text-ink-gray-6">{{ item.description }}</div>
                </div>
              </div>
            </RouterLink>
          </template>
        </div>
      </section>

      <div class="grid gap-6 lg:grid-cols-2">
        <!-- Recent files -->
        <section class="rounded-lg border border-outline-gray-2 bg-surface-white">
          <div class="flex items-center justify-between border-b border-outline-gray-2 px-4 py-3">
            <h2 class="text-sm font-semibold text-ink-gray-9">{{ __('Recently opened') }}</h2>
            <RouterLink
              :to="{ name: 'drive-Recents', query: studioReturnQuery }"
              class="text-xs text-ink-blue-3 hover:underline"
            >
              {{ __('View all') }}
            </RouterLink>
          </div>
          <ul v-if="recent.length" class="divide-y divide-outline-gray-1">
            <li v-for="file in recent" :key="file.name">
              <button
                type="button"
                class="flex w-full items-center justify-between px-4 py-2.5 text-left hover:bg-surface-gray-1"
                @click="openFile(file)"
              >
                <span class="truncate text-sm text-ink-gray-8">{{ file.title }}</span>
                <span class="ml-3 shrink-0 text-xs text-ink-gray-5">{{ when(file.modified) }}</span>
              </button>
            </li>
          </ul>
          <p v-else-if="!workbench.loading" class="px-4 py-6 text-center text-xs text-ink-gray-5">
            {{ __('No recently opened files.') }}
          </p>
          <p v-else class="px-4 py-6 text-center text-xs text-ink-gray-5">{{ __('Loading…') }}</p>
        </section>

        <!-- Favourites -->
        <section class="rounded-lg border border-outline-gray-2 bg-surface-white">
          <div class="flex items-center justify-between border-b border-outline-gray-2 px-4 py-3">
            <h2 class="text-sm font-semibold text-ink-gray-9">{{ __('My favourites') }}</h2>
            <RouterLink
              :to="{ name: 'drive-Favourites', query: studioReturnQuery }"
              class="text-xs text-ink-blue-3 hover:underline"
            >
              {{ __('View all') }}
            </RouterLink>
          </div>
          <ul v-if="favourites.length" class="divide-y divide-outline-gray-1">
            <li v-for="file in favourites" :key="file.name">
              <button
                type="button"
                class="flex w-full items-center justify-between px-4 py-2.5 text-left hover:bg-surface-gray-1"
                @click="openFile(file)"
              >
                <span class="truncate text-sm text-ink-gray-8">{{ file.title }}</span>
                <span class="ml-3 shrink-0 text-xs text-ink-gray-5">{{ when(file.modified) }}</span>
              </button>
            </li>
          </ul>
          <p v-else-if="!workbench.loading" class="px-4 py-6 text-center text-xs text-ink-gray-5">
            {{ __('No favourite files yet.') }}
          </p>
          <p v-else class="px-4 py-6 text-center text-xs text-ink-gray-5">{{ __('Loading…') }}</p>
        </section>

        <!-- Workbooks -->
        <section class="rounded-lg border border-outline-gray-2 bg-surface-white">
          <div class="flex items-center justify-between border-b border-outline-gray-2 px-4 py-3">
            <h2 class="text-sm font-semibold text-ink-gray-9">{{ __('Workbooks') }}</h2>
            <RouterLink :to="{ name: 'studio-sheets' }" class="text-xs text-ink-blue-3 hover:underline">
              {{ __('View all') }}
            </RouterLink>
          </div>
          <ul v-if="sheets.length" class="divide-y divide-outline-gray-1">
            <li v-for="sheet in sheets" :key="sheet.name">
              <button
                type="button"
                class="flex w-full items-center justify-between px-4 py-2.5 text-left hover:bg-surface-gray-1"
                @click="openSheet(sheet)"
              >
                <span class="truncate text-sm text-ink-gray-8">{{ sheet.title || sheet.name }}</span>
                <span class="ml-3 shrink-0 text-xs text-ink-gray-5">{{ when(sheet.modified) }}</span>
              </button>
            </li>
          </ul>
          <p v-else-if="!workbench.loading" class="px-4 py-6 text-center text-xs text-ink-gray-5">
            {{ __('No workbooks yet. Create one in the Workbooks page.') }}
          </p>
        </section>

        <!-- Generated documents -->
        <section class="rounded-lg border border-outline-gray-2 bg-surface-white">
          <div class="flex items-center justify-between border-b border-outline-gray-2 px-4 py-3">
            <h2 class="text-sm font-semibold text-ink-gray-9">{{ __('Recent generations') }}</h2>
            <RouterLink
              v-if="isAdmin"
              :to="{ name: 'studio-mappings' }"
              class="text-xs text-ink-blue-3 hover:underline"
            >
              {{ __('Manage') }}
            </RouterLink>
          </div>
          <ul v-if="generations.length" class="divide-y divide-outline-gray-1">
            <li
              v-for="generation in generations"
              :key="generation.name"
              class="flex items-center justify-between px-4 py-2.5"
            >
              <span class="truncate text-sm text-ink-gray-8">{{ generation.title || generation.name }}</span>
              <div class="ml-3 flex shrink-0 items-center gap-2">
                <Badge v-if="generation.state" :label="generation.state" theme="gray" variant="subtle" />
                <span class="text-xs text-ink-gray-5">{{ when(generation.modified) }}</span>
              </div>
            </li>
          </ul>
          <p v-else-if="!workbench.loading" class="px-4 py-6 text-center text-xs text-ink-gray-5">
            {{ __('No generated documents yet.') }}
          </p>
        </section>
      </div>

      <!-- AI documents status -->
      <section class="mt-6 rounded-lg border border-outline-gray-2 bg-surface-white p-5">
        <div class="flex items-start justify-between gap-4">
          <div>
            <h2 class="text-sm font-semibold text-ink-gray-9">{{ __('AI documents') }}</h2>
            <p class="mt-1 text-xs text-ink-gray-6">
              {{ __('Test-outline drafting works today; parsing, interpretation and report drafting are still being prepared. AI output is always marked for review and never overwrites a signed report.') }}
            </p>
          </div>
          <Button :label="__('AI Documents')" @click="router.push({ name: 'studio-ai' })" />
        </div>
        <div class="mt-4 flex flex-wrap gap-2">
          <Button :label="__('AI 试验大纲')" @click="router.push({ name: 'studio-trial-outline' })" />
          <Button :label="__('Template Center')" @click="router.push({ name: 'studio-templates' })" />
          <Button :label="__('Workbooks')" @click="router.push({ name: 'studio-sheets' })" />
        </div>
      </section>

      <p class="mt-8 text-center text-xs text-ink-gray-4">
        {{ __('Studio is the workbench · Drive is the file store · Frappe is the business source.') }}
      </p>
    </div>
  </div>
</template>
