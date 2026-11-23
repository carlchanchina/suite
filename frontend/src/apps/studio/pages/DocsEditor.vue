<script setup lang="ts">
import { ref, watch } from 'vue'
import { Button, createResource } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { LocaleType, mergeLocales, Univer } from '@univerjs/core'
import { FUniver } from '@univerjs/core/facade'
import designEn from '@univerjs/design/locale/en-US'
import { UniverDocsPlugin } from '@univerjs/docs'
import { UniverDocsUIPlugin } from '@univerjs/docs-ui'
import docsEn from '@univerjs/docs-ui/locale/en-US'
import { UniverFormulaEnginePlugin } from '@univerjs/engine-formula'
import { UniverRenderEnginePlugin } from '@univerjs/engine-render'
import { UniverUIPlugin } from '@univerjs/ui'
import uiEn from '@univerjs/ui/locale/en-US'
import '@univerjs/docs/facade'
import '@univerjs/docs-ui/facade'
import '@univerjs/design/lib/index.css'
import '@univerjs/ui/lib/index.css'
import '@univerjs/docs-ui/lib/index.css'

const props = defineProps<{ generation: string }>()
const container = ref<HTMLElement>()
const title = ref('')
const modified = ref('')
const contentHash = ref('')
const canWrite = ref(false)
const canSave = ref(false)
const saveMode = ref<'plain' | 'rich' | 'unmarked'>('unmarked')
const guardReason = ref('')
const editorRoutes = ref<{ writer: string; drive: string }>({ writer: '', drive: '' })
const saving = ref(false)
const error = ref('')
const status = ref('')
let univer: Univer | undefined
let api: FUniver | undefined

const load = createResource({ url: 'suite.document_studio.univer_docs.load_draft', method: 'GET' })
const save = createResource({ url: 'suite.document_studio.univer_docs.save_draft' })

watch([() => props.generation, container], async ([generation, target], _, onCleanup) => {
  if (!target) return
  let cancelled = false
  onCleanup(() => {
    cancelled = true
    univer?.dispose()
    univer = undefined
    api = undefined
  })
  canWrite.value = false
  canSave.value = false
  saveMode.value = 'unmarked'
  guardReason.value = ''
  modified.value = ''
  contentHash.value = ''
  title.value = ''
  error.value = ''
  status.value = ''
  try {
    const draft = await load.submit({ generation })
    if (cancelled) return
    title.value = draft.title
    modified.value = draft.modified
    contentHash.value = draft.content_hash
    saveMode.value = draft.save_mode
    guardReason.value = draft.reason || ''
    editorRoutes.value = draft.editor_routes || { writer: '', drive: '' }
    univer = new Univer({
      locale: LocaleType.EN_US,
      locales: { [LocaleType.EN_US]: mergeLocales(designEn, uiEn, docsEn) },
    })
    univer.registerPlugin(UniverRenderEnginePlugin)
    univer.registerPlugin(UniverFormulaEnginePlugin)
    univer.registerPlugin(UniverUIPlugin, { container: target })
    univer.registerPlugin(UniverDocsPlugin)
    univer.registerPlugin(UniverDocsUIPlugin)
    api = FUniver.newAPI(univer)
    const doc = api.createDocument({})
    if (draft.text && !doc.insertText(0, draft.text.replace(/\n/g, '\r'))) {
      throw new Error(__('Could not load the draft text.'))
    }
    if (!draft.can_write) await doc.getPermission().setReadOnly()
    if (!cancelled) {
      canWrite.value = draft.can_write
      canSave.value = Boolean(draft.can_save)
    }
  } catch (err) {
    if (!cancelled) error.value = err instanceof Error ? err.message : String(err)
  }
}, { flush: 'post' })

async function saveText() {
  const snapshot = api?.getActiveDocument()?.save()
  if (!canSave.value || saving.value || !snapshot?.body) return
  const generation = props.generation
  const text = snapshot.body.dataStream.replace(/\r\n$/, '').replace(/\r/g, '\n')
  saving.value = true
  status.value = ''
  error.value = ''
  try {
    const result = await save.submit({
      generation,
      text,
      expected_modified: modified.value,
      expected_hash: contentHash.value,
    })
    if (generation === props.generation) {
      modified.value = result.modified
      contentHash.value = result.content_hash
      status.value = __('Saved')
    }
  } catch (err) {
    if (generation === props.generation) error.value = err instanceof Error ? err.message : String(err)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="flex h-full flex-col">
    <header class="flex items-center gap-3 border-b border-outline-gray-2 px-5 py-2">
      <RouterLink :to="{ name: 'studio-sheet-new' }">{{ __('Back to quotation drafts') }}</RouterLink>
      <h1 class="min-w-0 flex-1 truncate font-semibold">{{ title }}</h1>
      <a v-if="editorRoutes.writer" :href="editorRoutes.writer" class="text-sm underline">
        {{ __('Open in Writer') }}
      </a>
      <Button
        variant="solid"
        :label="__('Save text')"
        :disabled="!canSave"
        :loading="saving"
        @click="saveText"
      />
    </header>
    <p v-if="saveMode === 'plain'" class="px-5 py-2 text-sm text-ink-gray-6">
      {{ __('Plain-text draft: only text is stored. Use Writer or Euro-Office for tables and formatting.') }}
    </p>
    <div
      v-else
      role="alert"
      class="mx-5 my-2 rounded border border-outline-amber-3 bg-surface-amber-1 px-3 py-2 text-sm text-ink-amber-7"
    >
      <p class="font-medium">{{ __('Read-only in the text editor') }}</p>
      <p>{{ guardReason || __('This draft is not a plain-text draft.') }}</p>
    </div>
    <p v-if="error" role="alert" class="px-5 text-sm text-ink-red-6">{{ error }}</p>
    <p v-if="status" role="status" class="px-5 text-sm">{{ status }}</p>
    <div ref="container" class="min-h-0 flex-1" />
  </div>
</template>
