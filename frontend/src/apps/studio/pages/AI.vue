<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { Badge, createResource, usePageMeta } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { appDocumentTitle } from '@/utils/documentTitle'

/**
 * AI Documents — status and entry points.
 *
 * Preserves the full capability matrix while lighting up Document Parsing
 * dynamically when `wekona_documents` is installed and readable by the caller.
 */
usePageMeta(() => ({ title: appDocumentTitle(__('AI Documents'), 'Document Studio') }))

interface Capability {
  key: string
  label: string
  hint: string
  available: boolean
  to?: { name: string }
  href?: string
  note?: string
}

const processing = createResource<{ available: boolean; route?: string }>({
  url: 'suite.document_studio.api.document_processing_entry',
  method: 'GET',
  auto: true,
})

const capabilities = computed<Capability[]>(() => {
  const parsingReady = Boolean(processing.data?.available && processing.data?.route)
  return [
    {
      key: 'outline',
      label: __('Test-outline drafting'),
      hint: __('Draft a test outline from an approved template and source record.'),
      available: true,
      to: { name: 'studio-trial-outline' },
      note: __('Review required before it is written to Drive.'),
    },
    {
      key: 'parse',
      label: __('Document parsing'),
      hint: __('Extract text and tables from uploaded standards.'),
      available: parsingReady,
      href: parsingReady ? processing.data?.route : undefined,
      note: parsingReady ? __('Opens the Wekona document review workbench.') : undefined,
    },
    {
      key: 'interpret',
      label: __('Standard interpretation'),
      hint: __('Summarise clause requirements into readable notes.'),
      available: false,
    },
    {
      key: 'report',
      label: __('Report conclusion drafting'),
      hint: __('Draft a conclusion from real results — never invent data.'),
      available: false,
    },
  ]
})

const availableCount = computed(() => capabilities.value.filter((item) => item.available).length)
</script>

<template>
  <div class="h-full overflow-y-auto">
    <div class="mx-auto max-w-4xl px-6 py-8">
      <header class="mb-6 flex items-start justify-between gap-4">
        <div>
          <h1 class="text-2xl font-semibold text-ink-gray-9">{{ __('AI Documents') }}</h1>
          <p class="mt-1 text-sm text-ink-gray-6">
            {{ __('Assistive drafting, grounded in Frappe business data and always reviewed by a human.') }}
          </p>
        </div>
        <Badge
          :label="__('{0} of {1} available', [availableCount, capabilities.length])"
          theme="amber"
          variant="subtle"
        />
      </header>

      <section class="grid gap-3 sm:grid-cols-2">
        <template v-for="item in capabilities" :key="item.key">
          <a
            v-if="item.available && item.href"
            :href="item.href"
            class="block rounded-lg border border-outline-gray-2 bg-surface-white p-4 transition hover:border-outline-gray-3 hover:bg-surface-gray-1"
          >
            <div class="flex items-start justify-between gap-2">
              <div class="font-medium text-ink-gray-9">{{ item.label }}</div>
              <Badge :label="__('Available')" theme="green" variant="subtle" size="sm" />
            </div>
            <p class="mt-1 text-xs text-ink-gray-6">{{ item.hint }}</p>
            <p v-if="item.note" class="mt-2 text-xs text-ink-gray-5">{{ item.note }}</p>
          </a>
          <component
            v-else
            :is="item.available && item.to ? RouterLink : 'div'"
            :to="item.to"
            class="block rounded-lg border p-4"
            :class="
              item.available
                ? 'border-outline-gray-2 bg-surface-white transition hover:border-outline-gray-3 hover:bg-surface-gray-1'
                : 'border-dashed border-outline-gray-2 bg-surface-gray-1'
            "
          >
            <div class="flex items-start justify-between gap-2">
              <div class="font-medium text-ink-gray-9">{{ item.label }}</div>
              <Badge
                v-if="item.available"
                :label="__('Available')"
                theme="green"
                variant="subtle"
                size="sm"
              />
              <Badge v-else :label="__('Not implemented')" theme="gray" variant="subtle" size="sm" />
            </div>
            <p class="mt-1 text-xs text-ink-gray-6">{{ item.hint }}</p>
            <p v-if="item.note" class="mt-2 text-xs text-ink-gray-5">{{ item.note }}</p>
          </component>
        </template>
      </section>

      <section class="mt-6 rounded-lg border border-outline-gray-2 bg-surface-white p-5">
        <h2 class="text-sm font-semibold text-ink-gray-9">{{ __('Already available elsewhere') }}</h2>
        <p class="mt-2 text-xs text-ink-gray-6">
          {{ __('The propose/confirm backend also drives in-editor suggestions. Its only surface today is the workbook editor, not this page.') }}
        </p>
        <RouterLink
          :to="{ name: 'studio-sheets' }"
          class="mt-3 inline-block text-xs text-ink-blue-6 hover:underline"
        >
          {{ __('Open Workbooks') }} →
        </RouterLink>
      </section>

      <section class="mt-6 rounded-lg border border-outline-gray-2 bg-surface-white p-5">
        <h2 class="text-sm font-semibold text-ink-gray-9">{{ __('Non-negotiable rules') }}</h2>
        <ul class="mt-3 list-disc space-y-1.5 pl-5 text-xs text-ink-gray-7">
          <li>{{ __('Customer, sample and result values come from Frappe — AI never fabricates results.') }}</li>
          <li>{{ __('AI-generated content is marked for review before it is used.') }}</li>
          <li>{{ __('A signed report is never overwritten; every change creates a new version.') }}</li>
        </ul>
      </section>
    </div>
  </div>
</template>
