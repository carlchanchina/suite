<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Badge, Button, FormControl, createResource, usePageMeta } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { appDocumentTitle } from '@/utils/documentTitle'

/**
 * AI 试验大纲 — 基于模板、Mapping 与一条授权业务记录生成大纲步骤建议，
 * 经人工审核后才写入 Drive。所有写入都通过 whitelisted 的
 * `suite.document_studio.api.outline_*` 方法完成。
 */
interface TemplateRow {
  name: string
  title: string
  category?: string | null
  modified?: string | null
}
interface MappingRow {
  name: string
  title: string
  template: string
  data_source: string
}
interface SourceRecord {
  name: string
  party_name?: string | null
  title?: string | null
  customer?: string | null
  transaction_date?: string | null
  grand_total?: string | number | null
  modified: string
}
interface OutlineStep {
  title: string
  description: string
  evidence?: string | string[] | null
}
interface Proposal {
  status?: string
  reason?: string
  digest?: string
  payload?: unknown
  steps?: OutlineStep[]
  warnings?: unknown
  template_version?: string | number | null
  source_modified?: string | null
  allowed_fields?: string[] | string | null
}
interface Confirmation {
  generation?: string
  drive_file?: string
  drive_route?: string
  state?: string
  provenance?: Record<string, unknown> | null
}

/** 兼容后端直接返回数组，或包在 `{ data: [...] }` 里的两种形式。 */
function rowsOf<T>(response: unknown): T[] {
  if (Array.isArray(response)) return response as T[]
  const obj = response as Record<string, unknown> | null | undefined
  if (!obj) return []
  if (Array.isArray(obj.data)) return obj.data as T[]
  if (Array.isArray(obj.message)) return obj.message as T[]
  const message = obj.message as Record<string, unknown> | undefined
  if (message && Array.isArray(message.data)) return message.data as T[]
  return []
}

/** 兼容 createResource 可能返回 `{ message: ... }` 的情况。 */
function payloadOf<T>(response: unknown): T | null {
  if (!response || typeof response !== 'object') return null
  const obj = response as Record<string, unknown>
  if ('message' in obj && !('status' in obj) && !('digest' in obj)) {
    return (obj.message ?? null) as T | null
  }
  return response as T
}

const route = useRoute()
const eligibleTypes = ['Test Request', 'Quotation']
const sourceDoctypesResource = createResource({ url: 'suite.document_studio.api.list_source_doctypes' })
const templatesResource = createResource({ url: 'suite.document_studio.api.list_templates' })
const mappingsResource = createResource({ url: 'suite.document_studio.api.list_mappings' })
const sourceRecordsResource = createResource({ url: 'suite.document_studio.api.list_source_records' })
const proposeResource = createResource({ url: 'suite.document_studio.api.outline_propose' })
const confirmResource = createResource({ url: 'suite.document_studio.api.outline_confirm' })

const templates = ref<TemplateRow[]>([])
const mappings = ref<MappingRow[]>([])
const sourceRecords = ref<SourceRecord[]>([])
const sourceDoctypes = ref<string[]>([])
const loadingRecords = ref(false)
const previewing = ref(false)
const previewUrl = ref('')
let recordVersion = 0
let previewVersion = 0
const loadingLists = ref(false)

const form = reactive({
  template: '',
  mapping: '',
  sourceDoctype: route.query.doctype === 'Test Request' ? 'Test Request' : 'Quotation',
  sourceName: '',
  intent: __('根据授权字段生成高低温试验大纲草稿'),
})

const error = ref('')
const proposing = ref(false)
const confirming = ref(false)
const proposal = ref<Proposal | null>(null)
const steps = ref<OutlineStep[]>([])
const confirmation = ref<Confirmation | null>(null)
const reviewConfirmed = ref(false)

const templateOptions = computed(() =>
  templates.value.map((t) => ({ label: t.title || t.name, value: t.name })),
)
const filteredMappings = computed(() =>
  mappings.value.filter((m) => m.template === form.template && m.data_source === form.sourceDoctype),
)
const mappingOptions = computed(() =>
  filteredMappings.value.map((m) => ({ label: m.title || m.name, value: m.name })),
)
const sourceOptions = computed(() =>
  sourceRecords.value.map((r) => ({
    label: [
      r.name,
      r.title || r.party_name || r.customer || undefined,
      r.modified || undefined,
    ]
      .filter(Boolean)
      .join(' · '),
    value: r.name,
  })),
)
const selectedRecord = computed(
  () => sourceRecords.value.find((r) => r.name === form.sourceName) ?? null,
)
const canPropose = computed(
  () =>
    Boolean(form.template && form.mapping && form.sourceName && form.intent.trim()) &&
    !proposing.value && !loadingRecords.value,
)
const canConfirm = computed(
  () =>
    Boolean(proposal.value?.digest && previewUrl.value && reviewConfirmed.value) &&
    !confirming.value && !previewing.value,
)

const warnings = computed<string[]>(() => {
  const raw = proposal.value?.warnings
  if (!raw) return []
  const list = Array.isArray(raw) ? raw : [raw]
  return list.map((item: unknown) => {
    if (typeof item === 'string') return item
    const obj = item as Record<string, unknown> | null
    return String(obj?.message ?? obj?.reason ?? obj?.description ?? JSON.stringify(item))
  })
})
const allowedFields = computed<string[]>(() => {
  const raw = proposal.value?.allowed_fields
  if (!raw) return []
  return (Array.isArray(raw) ? raw : [raw]).map(String)
})

function evidenceText(evidence: OutlineStep['evidence']): string {
  if (evidence == null) return ''
  if (Array.isArray(evidence)) return evidence.map(String).join('、')
  return String(evidence)
}

function clearProposal() {
  proposal.value = null
  steps.value = []
  reviewConfirmed.value = false
}

/** 开始新一轮提案时清空草稿与上次保存结果。 */
function resetDraft() {
  clearProposal()
  confirmation.value = null
}

async function loadSourceRecords() {
  const version = ++recordVersion
  const doctype = form.sourceDoctype
  const preselected = route.query.doctype === doctype && typeof route.query.name === 'string'
    ? route.query.name : ''
  sourceRecords.value = []
  form.sourceName = ''
  if (!doctype) return
  loadingRecords.value = true
  try {
    const response = await sourceRecordsResource.submit({ doctype, search: preselected || undefined })
    if (version !== recordVersion) return
    sourceRecords.value = rowsOf<SourceRecord>(response)
    if (preselected && sourceRecords.value.some(row => row.name === preselected)) form.sourceName = preselected
  } catch (e: unknown) {
    if (version === recordVersion) error.value = (e as Error).message
  } finally {
    if (version === recordVersion) loadingRecords.value = false
  }
}

async function loadLists() {
  loadingLists.value = true
  error.value = ''
  try {
    await Promise.all([templatesResource.fetch(), mappingsResource.fetch(), sourceDoctypesResource.fetch()])
    templates.value = rowsOf<TemplateRow>(templatesResource.data)
    mappings.value = rowsOf<MappingRow>(mappingsResource.data)
    sourceDoctypes.value = rowsOf<{ doctype: string; available: boolean }>(sourceDoctypesResource.data)
      .filter(row => row.available && eligibleTypes.includes(row.doctype)).map(row => row.doctype)
    if (!sourceDoctypes.value.includes(form.sourceDoctype)) {
      form.sourceDoctype = sourceDoctypes.value[0] || ''
    }
    await loadSourceRecords()
  } catch (e: unknown) {
    error.value = (e as { message?: string })?.message || String(e)
  } finally {
    loadingLists.value = false
  }
}

function reviewParameters() {
  return {
    digest: proposal.value?.digest,
    payload: proposal.value?.payload,
    steps: JSON.stringify(steps.value.map(({ title, description, evidence }) => ({
      title, description, evidence,
    }))),
  }
}

function clearPreview() {
  previewVersion++
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  previewUrl.value = ''
  reviewConfirmed.value = false
}

async function renderPreview() {
  if (!proposal.value?.digest || !steps.value.length || previewing.value) return
  clearPreview()
  const version = previewVersion
  previewing.value = true
  error.value = ''
  try {
    const response = await fetch('/api/method/suite.document_studio.api.outline_preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': window.csrf_token },
      body: JSON.stringify(reviewParameters()),
    })
    if (!response.ok || !response.headers.get('content-type')?.startsWith('application/pdf')) {
      throw new Error(__('预览失败，请检查权限或重新生成草稿。'))
    }
    const bytes = await response.blob()
    if (previewVersion === version) previewUrl.value = URL.createObjectURL(bytes)
  } catch (e: unknown) {
    if (previewVersion === version) error.value = (e as Error).message
  } finally {
    previewing.value = false
  }
}

async function generateDraft() {
  const record = selectedRecord.value
  if (!record || !canPropose.value) return
  proposing.value = true
  error.value = ''
  resetDraft()
  try {
    const result = payloadOf<Proposal>(
      await proposeResource.submit({
        template: form.template,
        mapping: form.mapping,
        source_doctype: form.sourceDoctype,
        source_name: record.name,
        expected_modified: record.modified,
        intent: form.intent,
      }),
    )
    proposal.value = result
    steps.value = (result?.steps ?? []).map((step) => ({
      title: step.title ?? '',
      description: step.description ?? '',
      evidence: step.evidence ?? '',
    }))
    if (result?.status && result.status !== 'ok') {
      error.value =
        result.reason ||
        warnings.value.join('；') ||
        __('提案未通过，请检查所选模板、Mapping 或业务记录。')
    }
  } catch (e: unknown) {
    error.value = (e as { message?: string })?.message || String(e)
  } finally {
    proposing.value = false
  }
}

async function confirmDraft() {
  const digest = proposal.value?.digest
  if (!digest || !canConfirm.value) return
  confirming.value = true
  error.value = ''
  try {
    const result = payloadOf<Confirmation>(
      await confirmResource.submit({
        ...reviewParameters(),
        approved: 1,
      }),
    )
    confirmation.value = result
    // 保存成功后清空提案状态，保留结果摘要供用户查看。
    clearProposal()
  } catch (e: unknown) {
    error.value = (e as { message?: string })?.message || String(e)
  } finally {
    confirming.value = false
  }
}

watch(
  () => form.template,
  () => {
    form.mapping = ''
    resetDraft()
  },
)
watch(
  () => [form.mapping, form.sourceName, form.intent],
  () => resetDraft(),
)

watch(() => form.sourceDoctype, () => {
  form.mapping = ''
  resetDraft()
  if (!loadingLists.value) void loadSourceRecords()
})
watch(steps, clearPreview, { deep: true })
onMounted(loadLists)
onBeforeUnmount(clearPreview)

usePageMeta(() => ({ title: appDocumentTitle(__('AI 试验大纲'), 'Document Studio') }))
</script>

<template>
  <div class="flex h-full flex-col">
    <header class="flex items-center justify-between border-b border-outline-gray-2 px-5 py-2.5">
      <h2 class="text-lg font-semibold text-ink-gray-9">{{ __('AI 试验大纲') }}</h2>
      <Button :label="__('刷新列表')" :loading="loadingLists" @click="loadLists" />
    </header>

    <div class="flex-1 overflow-y-auto p-5">
      <div
        v-if="error"
        role="alert"
        class="mb-4 rounded-lg border border-outline-gray-3 bg-surface-red-1 px-4 py-2.5 text-sm text-ink-red-6"
      >
        {{ error }}
      </div>

      <div class="mx-auto flex max-w-4xl flex-col gap-5">
        <!-- 生成参数 -->
        <section class="rounded-lg border border-outline-gray-2 bg-surface-white p-4">
          <h3 class="mb-4 text-base font-semibold text-ink-gray-9">{{ __('生成参数') }}</h3>
          <div class="grid gap-4 sm:grid-cols-2">
            <FormControl
              v-model="form.template"
              type="select"
              :label="__('模板')"
              :options="templateOptions"
              :disabled="loadingLists"
            />
            <FormControl
              v-model="form.mapping"
              type="select"
              :label="__('Mapping')"
              :options="mappingOptions"
              :disabled="loadingLists || !form.template"
            />
          </div>
          <div class="mt-4 grid gap-4 sm:grid-cols-2">
            <FormControl
              v-model="form.sourceDoctype"
              type="select"
              :label="__('业务单据类型')"
              :options="sourceDoctypes.map(value => ({ label: __(value), value }))"
              :disabled="loadingLists || loadingRecords || proposing || confirming"
            />
            <FormControl
              v-model="form.sourceName"
              type="select"
              :label="__('业务单据')"
              :options="sourceOptions"
              :disabled="loadingLists || loadingRecords || proposing || confirming"
            />
          </div>
          <div
            v-if="selectedRecord"
            class="mt-2 rounded border border-outline-gray-1 bg-surface-gray-1 px-3 py-2 text-xs text-ink-gray-6"
          >
            {{ __('记录') }}：{{ selectedRecord.name }} · {{ __('客户') }}：{{
              selectedRecord.party_name || selectedRecord.customer || '—'
            }}
            · {{ __('修改时间') }}：{{ selectedRecord.modified || '—' }}
          </div>
          <FormControl
            v-model="form.intent"
            type="textarea"
            :rows="3"
            :label="__('生成意图')"
            class="mt-4"
          />
          <div class="mt-4 flex justify-end border-t border-outline-gray-1 pt-4">
            <Button
              variant="solid"
              :label="__('生成草稿')"
              :loading="proposing"
              :disabled="!canPropose"
              @click="generateDraft"
            />
          </div>
          <p v-if="!loadingLists && !templateOptions.length" class="mt-3 text-xs text-ink-gray-5">
            {{ __('暂无可用模板，请先在 Templates 中创建并启用模板。') }}
          </p>
          <p
            v-else-if="form.template && !mappingOptions.length"
            class="mt-3 text-xs text-ink-gray-5"
          >
            {{ __('所选模板没有对应的 Mapping，请先在 Mappings 中创建。') }}
          </p>
        </section>

        <!-- AI 建议草稿 -->
        <section
          v-if="proposal"
          class="rounded-lg border border-outline-gray-2 bg-surface-white p-4"
        >
          <div class="mb-3 flex items-center justify-between">
            <h3 class="text-base font-semibold text-ink-gray-9">{{ __('AI 建议草稿') }}</h3>
            <div class="flex items-center gap-2">
              <Badge
                v-if="proposal.status"
                :label="proposal.status"
                :theme="proposal.status === 'ok' ? 'green' : 'red'"
                variant="subtle"
              />
              <Badge
                v-if="proposal.template_version"
                :label="`${__('模板版本')}: ${proposal.template_version}`"
                theme="blue"
                variant="subtle"
              />
              <Badge
                v-if="proposal.source_modified"
                :label="`${__('源记录修改时间')}: ${proposal.source_modified}`"
                theme="gray"
                variant="subtle"
              />
            </div>
          </div>

          <div
            class="mb-4 rounded-lg border border-outline-gray-2 bg-surface-amber-1 px-3 py-2.5 text-sm text-ink-amber-6"
          >
            {{ __('AI 仅生成步骤/描述建议，不生成检测数据，必须人工审核。') }}
          </div>

          <p v-if="proposal.reason" class="mb-3 text-sm text-ink-gray-7">
            <span class="font-medium">{{ __('原因') }}：</span>{{ proposal.reason }}
          </p>
          <div v-if="warnings.length" class="mb-4 flex flex-col gap-1.5">
            <Badge
              v-for="(warning, index) in warnings"
              :key="index"
              :label="warning"
              theme="amber"
              variant="subtle"
            />
          </div>

          <div v-if="allowedFields.length" class="mb-4 flex flex-wrap items-center gap-1.5">
            <span class="text-xs font-medium text-ink-gray-6">{{ __('授权字段') }}：</span>
            <Badge
              v-for="field in allowedFields"
              :key="field"
              :label="field"
              theme="blue"
              variant="subtle"
            />
          </div>

          <div v-if="steps.length" class="flex flex-col gap-3">
            <div
              v-for="(step, index) in steps"
              :key="index"
              class="rounded-lg border border-outline-gray-2 bg-surface-gray-1 p-3"
            >
              <div class="mb-2 text-xs font-medium text-ink-gray-5">#{{ index + 1 }}</div>
              <FormControl
                v-model="step.title"
                :label="__('步骤标题（可编辑）')"
                :disabled="previewing || confirming"
                class="mb-2"
              />
              <FormControl
                v-model="step.description"
                type="textarea"
                :rows="2"
                :label="__('步骤描述（可编辑）')"
                :disabled="previewing || confirming"
                class="mb-2"
              />
              <div>
                <div class="mb-1 text-xs font-medium text-ink-gray-5">{{ __('依据（只读）') }}</div>
                <div
                  class="min-h-8 whitespace-pre-wrap rounded border border-outline-gray-1 bg-surface-white px-3 py-2 text-sm text-ink-gray-7"
                >
                  {{ evidenceText(step.evidence) || '—' }}
                </div>
              </div>
            </div>
          </div>
          <p v-else class="text-sm text-ink-gray-5">{{ __('本次提案没有返回步骤。') }}</p>

          <div v-if="steps.length" class="mt-4 space-y-3">
            <Button :label="__('预览候选 PDF')" :loading="previewing" :disabled="confirming || previewing" @click="renderPreview" />
            <embed v-if="previewUrl" :src="previewUrl" type="application/pdf"
              class="h-[60vh] w-full rounded border border-outline-gray-2" :aria-label="__('试验大纲候选 PDF')" />
          </div>
          <div class="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-outline-gray-1 pt-4">
            <FormControl
              v-model="reviewConfirmed"
              type="checkbox"
              :label="__('我已人工审核以上步骤与描述，确认保存')"
              :disabled="!previewUrl || previewing || confirming"
            />
            <Button
              variant="solid"
              :label="__('审核通过并保存 Drive')"
              :loading="confirming"
              :disabled="!canConfirm"
              @click="confirmDraft"
            />
          </div>
        </section>

        <!-- 保存结果 -->
        <section
          v-if="confirmation"
          class="rounded-lg border border-outline-gray-2 bg-surface-white p-4"
        >
          <div class="mb-3 flex items-center gap-2">
            <h3 class="text-base font-semibold text-ink-gray-9">{{ __('保存结果') }}</h3>
            <Badge
              v-if="confirmation.state"
              :label="confirmation.state"
              theme="green"
              variant="subtle"
            />
          </div>
          <dl class="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
            <div>
              <dt class="text-xs text-ink-gray-5">{{ __('Generation ID') }}</dt>
              <dd class="font-medium text-ink-gray-9">{{ confirmation.generation || '—' }}</dd>
            </div>
            <div>
              <dt class="text-xs text-ink-gray-5">{{ __('Drive 文件 ID') }}</dt>
              <dd class="font-medium text-ink-gray-9">{{ confirmation.drive_file || '—' }}</dd>
            </div>
            <div class="sm:col-span-2">
              <dt class="text-xs text-ink-gray-5">{{ __('链接') }}</dt>
              <dd>
                <RouterLink
                  v-if="confirmation.drive_file"
                  :to="{ name: 'drive-File', params: { entityName: confirmation.drive_file } }"
                  class="text-xs text-ink-blue-3 hover:underline"
                >
                  {{ confirmation.drive_route || confirmation.drive_file }} →
                </RouterLink>
                <span v-else class="text-ink-gray-5">—</span>
              </dd>
            </div>
          </dl>
          <div
            v-if="confirmation.provenance && Object.keys(confirmation.provenance).length"
            class="mt-4 rounded border border-outline-gray-1 bg-surface-gray-1 p-3"
          >
            <div class="mb-2 text-xs font-medium text-ink-gray-6">{{ __('来源信息') }}</div>
            <div class="flex flex-wrap gap-1.5">
              <Badge
                v-for="(value, key) in confirmation.provenance"
                :key="String(key)"
                :label="`${String(key)}: ${String(value)}`"
                theme="gray"
                variant="subtle"
              />
            </div>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>
