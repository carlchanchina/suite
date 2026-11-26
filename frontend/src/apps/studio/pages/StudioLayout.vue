<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { Dropdown, Icon as FeatherIcon, FrappeUIProvider } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { setupTheme } from '@/utils/setupTheme'
import { useCurrentUser } from '@/boot/session'
import { useAppSwitcher } from '@/composables/useAppSwitcher'
import { safeStudioPath } from '@/utils/appNavigation'

/**
 * Studio route-group layout.
 *
 * The suite shell already provides the top-level chrome, so this layout only:
 *   - renders the studio-local left nav, grouped by work area,
 *   - hides the management group from non-admin users,
 *   - wraps children in FrappeUIProvider and renders the nested <router-view>.
 *
 * "All Files" links into Drive directly — Studio does not build a second file
 * list. Drive owns files, sharing and enterprise permissions.
 *
 * The brand block doubles as the suite Apps menu. Every other app in the suite
 * offers this (Drive, Writer, Sheets, Slides, Mail, Meet, Calendar); Studio was
 * the only one without it, so leaving Studio meant editing the URL or going
 * through /suite. Same composable, same menu — one exit that matches the rest.
 */
setupTheme()

const route = useRoute()
const { isSystemManager } = useCurrentUser()

const appsMenuOption = useAppSwitcher('studio')
const brandMenuOptions = computed(() => [{ group: '', options: [appsMenuOption.value] }])

const workItems = computed(() => [
  { name: 'studio-home', label: __('Workbench') },
  { name: 'drive-Home', label: __('All Files') },
  { name: 'drive-Recents', label: __('Recent Files') },
])

const documentItems = computed(() => [
  { name: 'studio-templates', label: __('Templates') },
  { name: 'studio-generate', label: __('Generate') },
  { name: 'studio-ai', label: __('AI Documents') },
  { name: 'studio-trial-outline', label: __('AI 试验大纲') },
  { name: 'studio-sheets', label: __('Workbooks') },
])

const adminItems = computed(() => [
  { name: 'studio-mappings', label: __('Data Mappings') },
])

function isActive(name: string) {
  // Sheet editor routes count as the Workbooks section being active.
  if (name === 'studio-sheets') {
    return ['studio-sheets', 'studio-sheet-new', 'studio-sheet-editor'].includes(String(route.name))
  }
  return route.name === name
}
</script>

<template>
  <FrappeUIProvider>
    <div class="flex h-screen overflow-hidden bg-surface-base">
      <aside
        class="flex w-56 shrink-0 flex-col border-r border-outline-gray-2 bg-surface-gray-1"
      >
        <Dropdown :options="brandMenuOptions" :offset="8">
          <template #default="{ open }">
            <div
              class="flex cursor-pointer items-start justify-between gap-2 px-4 pb-4 pt-5 transition hover:bg-surface-gray-2"
            >
              <div class="min-w-0">
                <div class="truncate text-lg font-semibold text-ink-gray-9">
                  {{ __('Document Studio') }}
                </div>
                <div class="mt-0.5 truncate text-xs text-ink-gray-5">
                  {{ __('Workbench · Templates · AI') }}
                </div>
              </div>
              <FeatherIcon
                :name="open ? 'chevron-up' : 'chevron-down'"
                class="mt-1.5 size-4 shrink-0 text-ink-gray-5"
              />
            </div>
          </template>
        </Dropdown>

        <nav class="flex-1 overflow-y-auto px-2">
          <div class="mb-4">
            <div class="px-3 pb-1.5 text-xs font-medium uppercase tracking-wide text-ink-gray-5">
              {{ __('Workspace') }}
            </div>
            <RouterLink
              v-for="item in workItems"
              :key="item.name"
              :to="{ name: item.name, query: item.name.startsWith('drive-') ? { return_to: safeStudioPath(route.fullPath) } : {} }"
              class="block rounded px-3 py-2 text-sm text-ink-gray-7 transition hover:bg-surface-gray-2"
              :class="{ 'bg-surface-gray-3 font-medium text-ink-gray-9': isActive(item.name) }"
            >
              {{ item.label }}
            </RouterLink>
            <a
              href="/desk/wekona-documents/document-workbench"
              class="block rounded px-3 py-2 text-sm text-ink-gray-7 transition hover:bg-surface-gray-2"
            >
              {{ __('文档处理中心') }}
            </a>
          </div>

          <div class="mb-4">
            <div class="px-3 pb-1.5 text-xs font-medium uppercase tracking-wide text-ink-gray-5">
              {{ __('Documents') }}
            </div>
            <RouterLink
              v-for="item in documentItems"
              :key="item.name"
              :to="{ name: item.name }"
              class="block rounded px-3 py-2 text-sm text-ink-gray-7 transition hover:bg-surface-gray-2"
              :class="{ 'bg-surface-gray-3 font-medium text-ink-gray-9': isActive(item.name) }"
            >
              {{ item.label }}
            </RouterLink>
          </div>

          <div v-if="isSystemManager" class="mb-4">
            <div class="px-3 pb-1.5 text-xs font-medium uppercase tracking-wide text-ink-gray-5">
              {{ __('Management') }}
            </div>
            <RouterLink
              v-for="item in adminItems"
              :key="item.name"
              :to="{ name: item.name }"
              class="block rounded px-3 py-2 text-sm text-ink-gray-7 transition hover:bg-surface-gray-2"
              :class="{ 'bg-surface-gray-3 font-medium text-ink-gray-9': isActive(item.name) }"
            >
              {{ item.label }}
            </RouterLink>
          </div>
        </nav>
      </aside>
      <main class="flex-1 overflow-y-auto">
        <router-view />
      </main>
    </div>
  </FrappeUIProvider>
</template>
