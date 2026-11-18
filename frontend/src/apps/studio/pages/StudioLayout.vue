<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { FrappeUIProvider } from 'frappe-ui'
import { translate as __ } from '@/boot/translation'
import { setupTheme } from '@/utils/setupTheme'

/**
 * Studio route-group layout.
 *
 * The suite shell already provides the top-level chrome, so this layout only:
 *   - renders the studio-local left nav (the two Document Studio pages),
 *   - wraps children in FrappeUIProvider and renders the nested <router-view>.
 */
setupTheme()

const route = useRoute()

const navItems = computed(() => [
  { name: 'studio-templates', label: __('Templates') },
  { name: 'studio-mappings', label: __('Mappings') },
  { name: 'studio-sheets', label: __('Spreadsheets') },
])
</script>

<template>
  <FrappeUIProvider>
    <div class="flex h-screen overflow-hidden bg-surface-base">
      <aside
        class="flex w-56 shrink-0 flex-col border-r border-outline-gray-2 bg-surface-gray-1"
      >
        <div class="px-4 pb-3 pt-5 text-lg font-semibold text-ink-gray-9">
          {{ __('Document Studio') }}
        </div>
        <nav class="flex flex-col gap-1 px-2">
          <RouterLink
            v-for="item in navItems"
            :key="item.name"
            :to="{ name: item.name }"
            class="rounded px-3 py-2 text-sm text-ink-gray-7 transition hover:bg-surface-gray-2"
            :class="{ 'bg-surface-gray-3 font-medium text-ink-gray-9': route.name === item.name }"
          >
            {{ item.label }}
          </RouterLink>
        </nav>
      </aside>
      <main class="flex-1 overflow-y-auto">
        <router-view />
      </main>
    </div>
  </FrappeUIProvider>
</template>
