import type { RouteRecordRaw } from 'vue-router'

/**
 * Studio route module — mounted by the suite router under the '/studio' prefix.
 * Paths are RELATIVE to '/studio' (no leading slash; the empty-path child '' is
 * the app index). Route names are namespaced `studio-*` to avoid collisions in
 * the single suite router.
 *
 * All routes nest under StudioLayout, which provides the left app nav and
 * wraps views in FrappeUIProvider.
 */
export const routes: RouteRecordRaw[] = [
  {
    path: '',
    component: () => import('@/apps/studio/pages/StudioLayout.vue'),
    children: [
      {
        path: '',
        name: 'studio-templates',
        component: () => import('@/apps/studio/pages/Templates.vue'),
      },
      {
        path: 'mappings',
        name: 'studio-mappings',
        component: () => import('@/apps/studio/pages/Mappings.vue'),
      },
    ],
  },
]
