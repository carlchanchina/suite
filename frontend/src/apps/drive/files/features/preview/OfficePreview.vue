<script setup lang="ts">
import { Spinner } from 'frappe-ui'
import { computed, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'

import { translate as __ } from '@/platform/translation'

import { getOnlyOfficeConfig } from '../integrations/api'
import type { DocsEditor } from './office'
import PreviewFallback from './PreviewFallback.vue'

const props = defineProps<{ node: string; title: string; download: string }>()

const editorId = `onlyoffice-${useId()}`
const loading = ref(true)
const failed = ref(false)
let editor: DocsEditor | undefined
let timer: ReturnType<typeof setTimeout> | undefined
let generation = 0
let disposed = false

const failureMessage = computed(() =>
  __(
    'The Office editor could not be opened. Check the ONLYOFFICE settings, or download the file to open it locally.',
  ),
)

function disposeEditor() {
  clearTimeout(timer)
  const previous = editor
  editor = undefined
  previous?.destroyEditor()
}

function fail(attempt: number) {
  if (disposed || attempt !== generation) return
  disposeEditor()
  loading.value = false
  failed.value = true
}

function loadScript(src: string, signal: AbortSignal): Promise<void> {
  if (signal.aborted) return Promise.reject(new Error('Office editor cancelled'))
  if (window.DocsAPI) return Promise.resolve()
  return new Promise((resolve, reject) => {
    const script = document.createElement('script')
    const finish = (error?: Error) => {
      clearTimeout(timeout)
      signal.removeEventListener('abort', abort)
      script.onload = script.onerror = null
      if (error) {
        script.remove()
        reject(error)
      } else resolve()
    }
    const abort = () => finish(new Error('Office editor cancelled'))
    const timeout = setTimeout(() => finish(new Error('ONLYOFFICE script timed out')), 15_000)
    script.src = src
    script.onload = () => finish()
    script.onerror = () => finish(new Error('ONLYOFFICE script could not load'))
    signal.addEventListener('abort', abort, { once: true })
    document.head.appendChild(script)
  })
}

async function openEditor() {
  const attempt = ++generation
  const controller = new AbortController()
  disposeEditor()
  loading.value = true
  failed.value = false
  timer = setTimeout(() => {
    fail(attempt)
    controller.abort()
  }, 45_000)
  try {
    const editorType = window.innerWidth < 640 ? 'mobile' : 'desktop'
    const answer = await getOnlyOfficeConfig(props.node, editorType)
    await loadScript(`${answer.serverUrl}/web-apps/apps/api/documents/api.js`, controller.signal)
    if (disposed || attempt !== generation) return
    const api = window.DocsAPI
    if (!api) throw new Error('ONLYOFFICE API is unavailable')
    editor = new api.DocEditor(editorId, {
      ...answer.config,
      events: {
        onDocumentReady: () => {
          if (attempt === generation) {
            clearTimeout(timer)
            loading.value = false
          }
        },
        onError: () => fail(attempt),
      },
    })
  } catch {
    fail(attempt)
  }
}

watch(
  () => props.node,
  () => void openEditor(),
)
onMounted(() => void openEditor())
onBeforeUnmount(() => {
  disposed = true
  generation += 1
  disposeEditor()
})
</script>

<template>
  <div v-if="!failed" class="relative min-h-0 flex-1" :aria-busy="loading">
    <div :id="editorId" class="size-full" />
    <div
      v-if="loading"
      role="status"
      class="pointer-events-none absolute inset-0 flex items-center justify-center"
    >
      <Spinner size="lg" theme="gray" />
    </div>
  </div>
  <PreviewFallback
    v-else
    :title="__('Could not open this Office file')"
    :message="failureMessage"
    :download="download"
  />
</template>
