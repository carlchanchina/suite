import type { RouteRecordRaw } from 'vue-router'

/**
 * Studio route module — mounted by the suite router under the '/studio' prefix.
 * Paths are RELATIVE to '/studio' (no leading slash; the empty-path child '' is
 * the app index). Route names are namespaced `studio-*` to avoid collisions in
 * the single suite router.
 *
 * All routes nest under StudioLayout, which provides the left app nav and
 * wraps views in FrappeUIProvider.
 *
 * `/studio` is the workbench home. The old template list moved from '' to
 * `templates`; the home is now the app index.
 */
export const routes: RouteRecordRaw[] = [
  {
    path: '',
    component: () => import('@/apps/studio/pages/StudioLayout.vue'),
    children: [
      {
        path: '',
        name: 'studio-home',
        component: () => import('@/apps/studio/pages/Home.vue'),
      },
      {
        path: 'templates',
        name: 'studio-templates',
        component: () => import('@/apps/studio/pages/Templates.vue'),
      },
      {
        // Query params `doctype` and `name` preselect the source record, which
        // is how the Quotation / Test Request forms link into this page.
        path: 'generate',
        name: 'studio-generate',
        component: () => import('@/apps/studio/pages/Generate.vue'),
      },
      {
        path: 'mappings',
        name: 'studio-mappings',
        component: () => import('@/apps/studio/pages/Mappings.vue'),
      },
      {
        path: 'ai',
        name: 'studio-ai',
        component: () => import('@/apps/studio/pages/AI.vue'),
      },
      {
        path: 'docs/:generation',
        name: 'studio-docs-editor',
        component: () => import('@/apps/studio/pages/DocsEditor.vue'),
        props: true,
      },
      {
        path: 'trial-outline',
        name: 'studio-trial-outline',
        component: () => import('@/apps/studio/pages/TrialOutline.vue'),
      },
      {
        path: 'sheets',
        name: 'studio-sheets',
        component: () => import('@/apps/studio/pages/Sheets.vue'),
      },
      {
        // Static 'new' beats the :name route; absence of a name means create-new.
        path: 'sheets/new',
        name: 'studio-sheet-new',
        component: () => import('@/apps/studio/pages/SheetsEditor.vue'),
      },
      {
        path: 'sheets/:name',
        name: 'studio-sheet-editor',
        component: () => import('@/apps/studio/pages/SheetsEditor.vue'),
        props: true,
      },
    ],
  },
]
