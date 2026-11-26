<template>
  <MobileNav>
    <MobileNavItem
      v-for="tab in sidebarItems"
      :key="tab.label"
      :label="tab.label"
      :icon="tab.icon"
      :route="tab.route"
      :active="tab.highlight()"
    />
  </MobileNav>
</template>
<script>
import { translate as __ } from '@/boot/translation'
import { MobileNav, MobileNavItem } from 'frappe-ui'
import LucideClock from '~icons/lucide/clock'
import LucideHome from '~icons/lucide/home'
import LucideStar from '~icons/lucide/star'
import LucideBuilding2 from '~icons/lucide/building-2'
import LucideSparkles from '~icons/lucide/sparkles'
import { getRootSection } from '@/apps/drive/data/breadcrumbs'
import { rootInfo } from '@/apps/drive/resources/files'
import { studioEntryFromDrive } from '@/utils/appNavigation'

export default {
  name: 'BottomBar',
  components: { MobileNav, MobileNavItem },
  computed: {
    studioRoute() {
      return studioEntryFromDrive(this.$route.fullPath)
    },
    sidebarItems() {
      const first = getRootSection()
      return [
        {
          label: __('Home'),
          route: { name: 'drive-Home' },
          icon: LucideHome,
          highlight: () => first.name === 'drive-Home',
        },
        {
          label: __('Recents'),
          route: { name: 'drive-Recents' },
          icon: LucideClock,
          highlight: () => first.name === 'drive-Recents',
        },
        {
          label: __('Everyone'),
          route: rootInfo.data
            ? { name: 'drive-Folder', params: { entityName: rootInfo.data.root } }
            : { name: 'drive-Home' },
          icon: LucideBuilding2,
          highlight: () => first.name === rootInfo.data?.root,
        },
        {
          label: __('Favourites'),
          route: { name: 'drive-Favourites' },
          icon: LucideStar,
          highlight: () => first.name === 'drive-Favourites',
        },
        {
          // Same Drive → Studio trip as the desktop sidebar, with the current
          // Drive location kept as return context.
          label: __('Studio'),
          route: this.studioRoute,
          icon: LucideSparkles,
          highlight: () => false,
        },
      ]
    },
  },
}
</script>
