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
 * Studio route-group layout organized by business & knowledge objects.
 *
 * Unbuilt V2 knowledge sections (Standards Knowledge Center, Case Library) stay
 * hidden until their workflows ship, avoiding empty navigation destinations.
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

const businessItems = computed(() => [
  { href: '/desk/wekona-documents/document-workbench', label: __('文档处理中心') },
  { name: 'studio-trial-outline', label: __('AI 试验大纲') },
])

const templateItems = computed(() => [
  { name: 'studio-templates', label: __('Templates') },
  { name: 'studio-generate', label: __('Generate') },
  { name: 'studio-sheets', label: __('Workbooks') },
  { name: 'studio-ai', label: __('AI Documents') },
])

const adminItems = computed(() => [
  { name: 'studio-mappings', label: __('Data Mappings') },
])

function driveAwareRoute(name: string) {
  const studioReturn = safeStudioPath(route.fullPath)
  return {
    name,
    query: name.startsWith('drive-') && studioReturn ? { return_to: studioReturn } : {},
  }
}

function isActive(name: string) {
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
              :to="driveAwareRoute(item.name)"
              class="block rounded px-3 py-2 text-sm text-ink-gray-7 transition hover:bg-surface-gray-2"
              :class="{ 'bg-surface-gray-3 font-medium text-ink-gray-9': isActive(item.name) }"
            >
              {{ item.label }}
            </RouterLink>
          </div>

          <div class="mb-4">
            <div class="px-3 pb-1.5 text-xs font-medium uppercase tracking-wide text-ink-gray-5">
              {{ __('Business & Knowledge') }}
            </div>
            <template v-for="item in businessItems" :key="item.label">
              <a
                v-if="item.href"
                :href="item.href"
                class="block rounded px-3 py-2 text-sm text-ink-gray-7 transition hover:bg-surface-gray-2"
              >
                {{ item.label }}
              </a>
              <RouterLink
                v-else-if="item.name"
                :to="{ name: item.name }"
                class="block rounded px-3 py-2 text-sm text-ink-gray-7 transition hover:bg-surface-gray-2"
                :class="{ 'bg-surface-gray-3 font-medium text-ink-gray-9': isActive(item.name) }"
              >
                {{ item.label }}
              </RouterLink>
            </template>
          </div>

          <div class="mb-4">
            <div class="px-3 pb-1.5 text-xs font-medium uppercase tracking-wide text-ink-gray-5">
              {{ __('Templates & Workbooks') }}
            </div>
            <RouterLink
              v-for="item in templateItems"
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
