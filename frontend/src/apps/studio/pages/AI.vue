<script setup lang="ts">
import { Badge, usePageMeta } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { appDocumentTitle } from '@/utils/documentTitle'

/**
 * AI Documents landing page.
 *
 * Honest placeholder: the AI proposal/confirm plumbing exists in the backend
 * (api.ai_propose / ai_confirm, bound to user + digest), but the first-batch
 * document workflow (parse / interpret / outline / report draft) is not wired
 * into a Studio page yet. This page states the planned capabilities without
 * presenting a mock as a working feature.
 */
usePageMeta(() => ({ title: appDocumentTitle(__('AI Documents'), 'Document Studio') }))

const capabilities = [
  { key: 'parse', label: __('Document parsing'), hint: __('Extract text and tables from uploaded standards.') },
  { key: 'interpret', label: __('Standard interpretation'), hint: __('Summarise clause requirements into readable notes.') },
  { key: 'outline', label: __('Test-outline drafting'), hint: __('Draft a test outline from an approved template and source record.') },
  { key: 'report', label: __('Report conclusion drafting'), hint: __('Draft a conclusion from real results — never invent data.') },
]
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
        <Badge :label="__('Planned · P3')" theme="blue" variant="subtle" />
      </header>

      <section class="grid gap-3 sm:grid-cols-2">
        <div
          v-for="item in capabilities"
          :key="item.key"
          class="rounded-lg border border-outline-gray-2 bg-surface-white p-4"
        >
          <div class="font-medium text-ink-gray-9">{{ item.label }}</div>
          <p class="mt-1 text-xs text-ink-gray-6">{{ item.hint }}</p>
        </div>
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
