<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, createResource, usePageMeta } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { appDocumentTitle } from '@/utils/documentTitle'
import type { WorkbookData } from '@univerjs/core'
import { UniverSheetsCorePreset } from '@univerjs/preset-sheets-core'
import UniverPresetSheetsCoreEnUS from '@univerjs/preset-sheets-core/locales/en-US'
import { createUniver, LocaleType, mergeLocales } from '@univerjs/presets'
import '@univerjs/preset-sheets-core/lib/index.css'

/**
 * Spreadsheet editor — mounts Univer (OSS Sheets core preset) into a
 * container div and persists the workbook snapshot through the whitelisted
 * `suite.document_studio.univer_api.save_univer_snapshot` method.
 *
 * The quotation-like seed workbook (customer/date/no header rows plus an
 * item table with a SUM formula) is only the starting snapshot for a NEW
 * spreadsheet; everything after that is real Univer editing state, saved
 * and restored via the Facade API's snapshot methods.
 */
const props = defineProps<{ name?: string }>()

const container = ref<HTMLElement | null>(null)
const title = ref(__('Untitled Quotation Workbook'))
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const status = ref('')
const aiIntent = ref('')
const aiCell = ref('A1')
const aiBusy = ref(false)
const aiResult = ref<any>(null)
const customers = ref<any[]>([])
const quotations = ref<any[]>([])
const templates = ref<any[]>([])
const selectedCustomer = ref('')
const selectedQuotation = ref('')
const selectedTemplate = ref('')
const sourceBusy = ref(false)
const writerBusy = ref(false)

// A facade handle from createUniver; recreated on every (re)mount.
type UniverHandle = ReturnType<typeof createUniver>
let univer: UniverHandle | null = null

function quotationWorkbook(): WorkbookData {
  const bold = { bl: 1 }
  return {
    id: 'studio-quotation-poc',
    name: 'Quotation',
    sheetOrder: ['quotation'],
    sheets: {
      quotation: {
        id: 'quotation',
        name: 'Quotation',
        rowCount: 120,
        columnCount: 8,
        columnData: {
          0: { width: 180 },
          1: { width: 90 },
          2: { width: 120 },
          3: { width: 140 },
        },
        cellData: {
          0: {
            0: { v: 'Customer', s: bold },
            1: { v: '' },
            3: { v: 'Date', s: bold },
            4: { v: '' },
          },
          1: {
            0: { v: 'Quotation No.', s: bold },
            1: { v: '' },
          },
          3: {
            0: { v: 'Item', s: bold },
            1: { v: 'Qty', s: bold },
            2: { v: 'Rate', s: bold },
            3: { v: 'Amount', s: bold },
          },
          4: {
            0: { v: '' },
            1: { v: null },
            2: { v: null },
            3: { v: null, f: '=B5*C5' },
          },
          5: {
            0: { v: '' },
            1: { v: null },
            2: { v: null },
            3: { v: null, f: '=B6*C6' },
          },
          6: {
            0: { v: '' },
            1: { v: null },
            2: { v: null },
            3: { v: null, f: '=B7*C7' },
          },
          7: {
            0: { v: '' },
            1: { v: null },
            2: { v: null },
            3: { v: null, f: '=B8*C8' },
          },
          8: {
            0: { v: 'Draft subtotal', s: bold },
            3: { v: null, f: '=SUM(D5:D8)', s: bold },
          },
        },
      },
    },
  }
}

const snapshotResource = createResource({
  url: 'suite.document_studio.univer_api.get_univer_snapshot',
})

const saveResource = createResource({
  url: 'suite.document_studio.univer_api.save_univer_snapshot',
})

const aiProposeResource = createResource({ url: 'suite.document_studio.api.ai_propose' })
const aiConfirmResource = createResource({ url: 'suite.document_studio.api.ai_confirm' })
const sourceListResource = createResource({ url: 'suite.document_studio.api.list_source_records' })
const quotationDataResource = createResource({ url: 'suite.document_studio.api.get_quotation_workbook_data' })
const templateListResource = createResource({ url: 'suite.document_studio.api.list_templates' })
const writerDraftResource = createResource({ url: 'suite.document_studio.generation.create_writer_draft' })

function destroyUniver() {
  univer?.univer.dispose()
  univer = null
}

async function mountUniver(initial: WorkbookData) {
  if (!container.value) return
  univer = createUniver({
    locale: LocaleType.EN_US,
    locales: {
      [LocaleType.EN_US]: mergeLocales(UniverPresetSheetsCoreEnUS),
    },
    presets: [
      UniverSheetsCorePreset({
        container: container.value,
      }),
    ],
  })
  univer.univerAPI.createWorkbook(initial)
}

async function init() {
  loading.value = true
  error.value = ''
  destroyUniver()
  try {
    if (props.name) {
      const result = await snapshotResource.submit({ name: props.name })
      title.value = result.title || result.name
      await mountUniver(JSON.parse(result.data) as WorkbookData)
      status.value = __('Loaded')
    } else {
      await mountUniver(quotationWorkbook())
      status.value = ''
    }
  } catch (e: any) {
    error.value = e?.message || String(e)
  } finally {
    loading.value = false
  }
}

async function loadCustomers() {
  try {
    customers.value = await sourceListResource.submit({ doctype: 'Customer' })
  } catch (e: any) {
    error.value = e?.message || String(e)
  }
}

async function loadTemplates() {
  try {
    templates.value = await templateListResource.submit()
  } catch (e: any) {
    error.value = e?.message || String(e)
  }
}

async function loadQuotations() {
  quotations.value = []
  selectedQuotation.value = ''
  if (!selectedCustomer.value) return
  try {
    quotations.value = await sourceListResource.submit({ doctype: 'Quotation', customer: selectedCustomer.value })
  } catch (e: any) {
    error.value = e?.message || String(e)
  }
}

onMounted(init)
onMounted(loadCustomers)
onMounted(loadTemplates)
// Route changes reuse this component (both editor routes map to it), so
// re-init whenever the target sheet identity changes instead of relying on
// remounting.
const router = useRouter()
const route = useRoute()
watch(
  () => `${route.name as string}:${props.name ?? ''}`,
  () => init(),
)

async function save() {
  saving.value = true
  error.value = ''
  try {
    const data = univer?.univerAPI.getActiveWorkbook()?.save()
    if (!data) {
      error.value = __('No workbook is open.')
      return
    }
    const result = await saveResource.submit({
      name: props.name || null,
      title: title.value,
      data: JSON.stringify(data),
    })
    status.value = __('Saved')
    if (!props.name && result?.name) {
      router.replace({ name: 'studio-sheet-editor', params: { name: result.name } })
    }
  } catch (e: any) {
    error.value = e?.message || String(e)
  } finally {
    saving.value = false
  }
}

async function fillFromQuotation() {
  const selected = quotations.value.find((quote) => quote.name === selectedQuotation.value)
  if (!selected || !univer) return
  sourceBusy.value = true
  error.value = ''
  try {
    const quotation = await quotationDataResource.submit({
      name: selected.name,
      expected_modified: selected.modified,
    })
    const sheet = univer.univerAPI.getActiveWorkbook()?.getSheetByName('Quotation')
    if (!sheet) throw new Error(__('The quotation worksheet was not found.'))
    sheet.getRange('B1').setValue(quotation.customer || '')
    sheet.getRange('E1').setValue(quotation.transaction_date || '')
    sheet.getRange('B2').setValue(quotation.name)
    const rows = Array.from({ length: 100 }, (_, index) => {
      const item = quotation.items?.[index]
      return item ? [item.item_name || item.item_code || item.description || '', item.qty ?? null, item.rate ?? null] : ['', null, null]
    })
    sheet.getRange('A5:C104').setValues(rows)
    sheet.getRange('D5:D104').setFormulas(
      Array.from({ length: 100 }, (_, index) => [`=B${index + 5}*C${index + 5}`]),
    )
    sheet.getRange('A105').setValue('Draft subtotal')
    sheet.getRange('D105').setFormula('=SUM(D5:D104)')
    title.value = `Quotation ${quotation.name}`
    status.value = __('Quotation data filled; review and save as a draft.')
  } catch (e: any) {
    error.value = e?.message || String(e)
  } finally {
    sourceBusy.value = false
  }
}

async function createWriterDraft(openInUniver = false) {
  const quotation = quotations.value.find((quote) => quote.name === selectedQuotation.value)
  if (!quotation || !selectedTemplate.value) return
  writerBusy.value = true
  error.value = ''
  try {
    const result = await writerDraftResource.submit({
      template: selectedTemplate.value,
      source_doctype: 'Quotation',
      source_name: quotation.name,
      expected_modified: quotation.modified,
      // The Univer Docs editor only round-trips text; the draft must be
      // created as plain text instead of flattening a rich draft later.
      plain_text: openInUniver ? 1 : 0,
    })
    status.value = __('Draft saved to Drive')
    await router.push(
      openInUniver
        ? { name: 'studio-docs-editor', params: { generation: result.generation } }
        : result.writer_route,
    )
  } catch (e: any) {
    error.value = e?.message || String(e)
  } finally {
    writerBusy.value = false
  }
}

async function proposeAI() {
  if (!props.name) {
    error.value = __('Save the workbook before asking AI to edit it.')
    return
  }
  if (!aiIntent.value.trim()) return
  aiBusy.value = true
  error.value = ''
  aiResult.value = null
  try {
    const snapshot = univer?.univerAPI.getActiveWorkbook()?.save() as WorkbookData | undefined
    const sheetId = snapshot?.sheetOrder?.[0] || ''
    aiResult.value = await aiProposeResource.submit({
      intent: aiIntent.value,
      editor_type: 'DS Univer Sheet',
      editor_name: props.name,
      selection: JSON.stringify({ cell: aiCell.value.trim().toUpperCase(), sheet_id: sheetId }),
    })
  } catch (e: any) {
    error.value = e?.message || String(e)
  } finally {
    aiBusy.value = false
  }
}

async function confirmAI() {
  if (!aiResult.value?.payload || !aiResult.value?.digest) return
  aiBusy.value = true
  error.value = ''
  try {
    const result = await aiConfirmResource.submit({
      proposal_digest: aiResult.value.digest,
      payload: aiResult.value.payload,
      apply: 1,
    })
    aiResult.value = result
    if (result.applied) {
      status.value = __('AI change applied')
      await init()
    }
  } catch (e: any) {
    error.value = e?.message || String(e)
  } finally {
    aiBusy.value = false
  }
}

onBeforeUnmount(destroyUniver)

usePageMeta(() => ({
  title: appDocumentTitle(title.value || __('Spreadsheets'), 'Document Studio'),
}))
</script>

<template>
  <div class="flex h-full flex-col">
    <header class="flex items-center gap-3 border-b border-outline-gray-2 px-5 py-2">
      <Button
        variant="ghost"
        :label="__('← Back')"
        @click="router.push({ name: 'studio-sheets' })"
      />
      <input
        v-model="title"
        class="min-w-0 flex-1 rounded border border-transparent bg-transparent px-2 py-1 text-base font-semibold text-ink-gray-9 outline-none transition hover:border-outline-gray-2 focus:border-outline-gray-4"
        :placeholder="__('Spreadsheet title')"
      />
      <span v-if="status" class="text-xs text-ink-gray-6">{{ status }}</span>
      <Button
        variant="solid"
        :label="__('Save')"
        :loading="saving"
        @click="save"
      />
    </header>

    <div v-if="error" class="px-5 py-2 text-sm text-ink-red-6">{{ error }}</div>

    <!-- Univer needs an explicit-sized container with stable dimensions. -->
    <div class="flex min-h-0 flex-1">
      <div class="min-w-0 flex-1">
        <div ref="container" class="h-full w-full" />
      </div>
      <aside class="flex w-80 shrink-0 flex-col gap-3 overflow-y-auto border-l border-outline-gray-2 p-4">
        <h3 class="text-sm font-semibold text-ink-gray-9">{{ __('Business data') }}</h3>
        <label class="flex flex-col gap-1 text-xs text-ink-gray-6">
          {{ __('Customer') }}
          <select v-model="selectedCustomer" class="rounded border border-outline-gray-2 px-2 py-1.5 text-sm text-ink-gray-9" @change="loadQuotations">
            <option value="">{{ __('Select a customer') }}</option>
            <option v-for="customer in customers" :key="customer.name" :value="customer.name">
              {{ customer.customer_name || customer.name }}
            </option>
          </select>
        </label>
        <label class="flex flex-col gap-1 text-xs text-ink-gray-6">
          {{ __('Quotation') }}
          <select v-model="selectedQuotation" class="rounded border border-outline-gray-2 px-2 py-1.5 text-sm text-ink-gray-9">
            <option value="">{{ __('Select a quotation') }}</option>
            <option v-for="quotation in quotations" :key="quotation.name" :value="quotation.name">
              {{ quotation.name }} · {{ quotation.transaction_date || '' }}
            </option>
          </select>
        </label>
        <Button variant="outline" :label="__('Fill from quotation')" :loading="sourceBusy" :disabled="!selectedQuotation" @click="fillFromQuotation" />
        <label class="flex flex-col gap-1 text-xs text-ink-gray-6">
          {{ __('Template') }}
          <select v-model="selectedTemplate" class="rounded border border-outline-gray-2 px-2 py-1.5 text-sm text-ink-gray-9">
            <option value="">{{ __('Select a template') }}</option>
            <option v-for="template in templates" :key="template.name" :value="template.name">
              {{ template.title }}
            </option>
          </select>
        </label>
        <Button variant="solid" :label="__('Generate Writer draft in Drive')" :loading="writerBusy" :disabled="!selectedQuotation || !selectedTemplate" @click="createWriterDraft()" />
        <Button variant="solid" :label="__('Generate plain-text Univer draft')" :loading="writerBusy" :disabled="!selectedQuotation || !selectedTemplate" @click="createWriterDraft(true)" />
        <p class="text-xs text-ink-gray-6">{{ __('ERPNext source records stay unchanged. Workbook totals are draft subtotals and exclude ERPNext taxes or discounts.') }}</p>
        <h3 class="text-sm font-semibold text-ink-gray-9">{{ __('AI Assistant') }}</h3>
        <label class="flex flex-col gap-1 text-xs text-ink-gray-6">
          {{ __('Target cell') }}
          <input v-model="aiCell" class="rounded border border-outline-gray-2 px-2 py-1.5 text-sm text-ink-gray-9" placeholder="A1" />
        </label>
        <textarea
          v-model="aiIntent"
          class="min-h-24 resize-y rounded border border-outline-gray-2 px-2 py-2 text-sm text-ink-gray-9"
          :placeholder="__('Describe a change to this worksheet…')"
        />
        <Button variant="solid" :label="__('Propose change')" :loading="aiBusy" @click="proposeAI" />
        <div v-if="aiResult" class="flex flex-col gap-2 rounded border border-outline-gray-2 p-3 text-sm">
          <p class="font-medium text-ink-gray-9">{{ aiResult.status }}</p>
          <p v-if="aiResult.reason" class="text-ink-gray-6">{{ aiResult.reason }}</p>
          <template v-for="(proposal, index) in aiResult.proposals || []" :key="index">
            <p class="text-ink-gray-9">{{ proposal.description }}</p>
            <pre class="overflow-auto rounded bg-surface-gray-1 p-2 text-xs">{{ proposal.cell }}: {{ proposal.before || '∅' }} → {{ proposal.after }}</pre>
          </template>
          <Button
            v-if="aiResult.status === 'ok' && aiResult.digest && aiResult.proposals?.length"
            variant="outline"
            :label="__('Confirm and apply')"
            :loading="aiBusy"
            @click="confirmAI"
          />
          <p v-if="aiResult.applied" class="text-ink-green-6">{{ __('Applied to the saved workbook.') }}</p>
        </div>
        <p class="text-xs text-ink-gray-6">{{ __('AI edits are proposals. Nothing changes until you confirm.') }}</p>
      </aside>
    </div>
  </div>
</template>
