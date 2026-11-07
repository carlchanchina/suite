<template>
  <div v-if="inIframe && file.doc"
    class="p-1.5 border-b text-base text-ink-gray-7 flex justify-between items-center relative">
    <div class="font-semibold">
      {{ file.doc.file_name }}
    </div>
    <div class="flex gap-3 items-center text-ink-gray-5 text-xs">
      Edited {{ file.doc.relativeModified }}
    </div>
  </div>
  <Navbar v-if="!inIframe && !showVersions && file.doc" v-model:showVersions="showVersions"
    v-model:showTemplates="showTemplates" :file :document
    :breadcrumbs="file.doc.breadcrumbs?.map((k) => ({ ...k, label: k.file_name }))">
    <template #content v-if="document.doc?.settings && file.doc.write">
      <UsersBar v-if="collaborators.length" :users="collaborators" />

      <Button v-if="document.doc?.settings?.lock" :icon="LucideLock" variant="outline" @click="
        () => {
          document.doc.settings.lock = null
          editor.commands.focus()
          toast(__('Unlocked document temporarily.'))
        }
      " />
      <Button v-if="document.doc?.settings?.lock === null" :icon="LucideLockOpen" variant="outline" @click="
        () => {
          document.doc.settings.lock = true
          editor.commands.blur()
          toast(__('Locked document.'))
        }
      " />
    </template>
  </Navbar>
  <VersionsSidebar v-if="showVersions" v-model="versionPreview" v-model:show-versions="showVersions" :settings :document
    :editor />
  <div v-if="document.doc?.collab === 0"
    class="bg-surface-gray-2 text-ink-gray-8 p-3 text-base flex justify-between items-center select-none">
    <div class="flex flex-col gap-1">
      <div class="text-sm text-ink-gray-6">
        This is an old schema document - you cannot do collaborative editing.
      </div>
    </div>
  </div>
  <ErrorPage v-if="file.error" :error="file.error" />
  <div v-else-if="!document?.doc" class="flex-1 overflow-y-auto flex justify-center">
    <div class="w-full md:min-w-[48rem] md:max-w-[48rem] px-5 pt-10 space-y-3">
      <Skeleton class="h-7 w-2/5 rounded-4" />
      <div class="h-3" />
      <Skeleton v-for="(w, i) in ['92%', '78%', '85%', '65%', '88%', '40%', '80%', '70%', '60%', '84%']" :key="i"
        class="h-3.5 rounded-4" :style="{ width: w }" />
      <div class="h-4" />
      <Skeleton v-for="(w, i) in ['88%', '72%', '90%', '55%', '76%']" :key="'p' + i" class="h-3.5 rounded-4"
        :style="{ width: w }" />
    </div>
  </div>
  <div v-else-if="document?.doc" class="flex w-full h-full overflow-hidden" v-show="!showVersions">
    <NonCollabEditor v-if="!document.doc?.collab" ref="editorEl" v-model:dirty="hasUnsavedChanges" v-model:versionPreview="versionPreview"
      v-model:showSettings="showSettings" :file="file.doc" :document :settings :editable />
    <MarkdownEditor v-else-if="file.doc?.mime_type == 'text/markdown'" v-model:dirty="hasUnsavedChanges"
      :document :settings />
    <TextEditor v-else-if="document.doc?.settings" ref="editorEl" v-model:dirty="hasUnsavedChanges" v-model:show-versions="showVersions"
      v-model:versionPreview="versionPreview" v-model:showSettings="showSettings" :file :document :editable :settings />

    <WriterSettings v-if="showSettings" v-model="showSettings" :doc-settings="document"
      :global-settings="globalSettings" :editable />
    <TemplateDialog v-if="showTemplates" v-model="showTemplates" :editor />
  </div>
</template>

<script setup>
import { translate as __ } from '@/boot/translation'
import Navbar from '@/apps/writer/components/Navbar.vue'
import ErrorPage from '@/apps/writer/components/ErrorPage.vue'
import {
  ref,
  inject,
  defineAsyncComponent,
  provide,
  watch,
  computed,
  useTemplateRef,
  onScopeDispose,
} from 'vue'
import { useSessionStore } from '@/boot/session'
import { useRootStore } from '@/stores/root'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { confirmLeave } from '@/utils/confirmLeave'
const currentUserId = computed(() => useSessionStore().user)
const isLoggedIn = computed(() => useSessionStore().isLoggedIn)
import { Button, Skeleton, useDoc, usePageMeta } from 'frappe-ui'
import { appPageMeta } from '@/utils/documentTitle'

import VersionsSidebar from '@/apps/writer/components/VersionsSidebar.vue'
import WriterSettings from '@/apps/writer/components/WriterSettings.vue'
import TemplateDialog from '@/apps/writer/components/TemplateDialog.vue'
import UsersBar from '@/apps/writer/components/UsersBar.vue'

import { toast } from '@/apps/writer/utils/'
import useDocument from '@/apps/writer/composables/useDocument'
import LucideLock from '~icons/lucide/lock'
import LucideLockOpen from '~icons/lucide/lock-open'
import TextEditor from '@/apps/writer/components/TextEditor.vue'
import NonCollabEditor from '@/apps/writer/components/NonCollabEditor.vue'
const MarkdownEditor = defineAsyncComponent(
  () => import('@/apps/writer/components/MarkdownEditor.vue'),
)

const props = defineProps({
  id: String,
  slug: String,
})

const editorEl = useTemplateRef('editorEl')
const editor = computed(() => editorEl.value?.editor)
const collaborators = computed(() =>
  (editorEl.value?.users || []).filter(
    (user) => user.id !== currentUserId.value,
  ),
)
provide('editor', editor)

const versionPreview = ref(null)
const showSettings = ref(false)
const showTemplates = ref(false)
const showVersions = ref(false)
const hasUnsavedChanges = ref(false)
const isOffline = ref(false)
provide('isOffline', isOffline)

const isOldSchema = computed(() => {
  if (!document.value?.doc) return false
  return (
    !document.value?.doc.collab &&
    currentUserId.value !== document.value?.doc.owner
  )
})

const inIframe = inject('inIframe')
const { file, document } = useDocument(() => props.id)
provide('file', file)

const editable = computed(() => {
  return !inIframe.value &&
    !!file.doc?.write &&
    !document.value?.doc?.settings?.lock &&
    editor.value &&
    !isOldSchema.value
    ? true
    : false
})
const unregisterPaletteGroups = useRootStore().registerPaletteGroups(
  'writer-document-settings',
  () => {
    if (!file.doc || !document.value?.doc || !editable.value) return []

    return [
      {
        commands: [
          {
            id: 'writer-settings',
            label: __('Document settings'),
            icon: 'lucide-settings',
            keywords: ['document', 'preferences'],
            run: () => (showSettings.value = true),
          },
        ],
      },
    ]
  },
)
onScopeDispose(unregisterPaletteGroups)
const confirmUnsavedNavigation = () => {
  if (!hasUnsavedChanges.value) return true
  return confirmLeave()
}
onBeforeRouteLeave(confirmUnsavedNavigation)
onBeforeRouteUpdate((to, from) => {
  if (to.params.id === from.params.id) return true
  return confirmUnsavedNavigation()
})

watch(showVersions, (v) => {
  if (!v) versionPreview.value = null
})
usePageMeta(() => appPageMeta(file.doc ? file.doc.file_name : 'Loading...', 'Writer'))

// fix: bad pattern
const globalSettings = !isLoggedIn.value
  ? { doc: {} }
  : useDoc({
    doctype: 'Drive Settings',
    name: currentUserId.value,
    immediate: true,
    transform: (doc) => {
      if (typeof doc.writer_settings === 'string') {
        doc.writer_settings = JSON.parse(doc.writer_settings) || {}
      } else if (!doc.writer_settings) {
        doc.writer_settings = {}
      }
      return doc
    },
  })

const settings = computed(() => {
  for (const [k, v] of Object.entries(document.value?.doc?.settings || {})) {
    if (v === 'global') delete document.value?.doc?.settings[k]
  }
  return {
    ...(globalSettings.doc?.writer_settings || {}),
    ...(document.value?.doc?.settings || {}),
  }
})


// Events
window.addEventListener('offline', () => (isOffline.value = true))
window.addEventListener('online', () => (isOffline.value = false))

let toasted
watch(isOldSchema, (v) => {
  if (document.value?.doc?.settings && file.doc.write && v && !toasted) {
    toast({
      title: __('This document uses an old schema. Collaborative editing is disabled.'),
      type: 'warning',
      duration: 8000,
    })
    toasted = true
  }
})

// Drive -> native conversion: a freshly created (empty) Writer document is
// opened with ?import_from=<source File.name>. Once the editor instance is
// ready, import the source DOCX into it. `editor` is a computed ref and
// importDocx unwraps it, so pass the ref itself (same as Navbar.onImportDocx);
// currentFileId is the NEW document's File.name, used as the parent for any
// embedded images — not the source DOCX's id.
const route = useRoute()
const router = useRouter()
const stopImportWatch = watch(editor, async (ed) => {
  if (!ed) return
  stopImportWatch()
  const entityName = route.query.import_from
  if (!entityName) return
  try {
    const res = await fetch(
      '/api/method/suite.drive.api.files.get_file_content?entity_name=' + encodeURIComponent(entityName),
      { credentials: 'same-origin' },
    )
    if (!res.ok) throw new Error('get_file_content returned ' + res.status)
    const blob = await res.blob()
    const docxFile = new File([blob], 'import.docx', {
      type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    })
    const { importDocx } = await import('../utils/docximporter')
    await importDocx(docxFile, { editor, currentFileId: file.doc.name })
    const q = { ...route.query }
    delete q.import_from
    router.replace({ query: q })
  } catch (e) {
    console.error(e)
    toast({ title: __('Failed to import the source document.'), type: 'error' })
  }
})
</script>
