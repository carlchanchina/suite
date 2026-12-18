import { realpathSync } from "node:fs"
import path from "node:path"

import vue from "@vitejs/plugin-vue"
import { defineConfig } from "vitest/config"

import { i18nPatchesPlugin } from "./scripts/i18n-patches-plugin"

/**
 * node_modules is allowed through its REAL path, not `${__dirname}/node_modules`.
 *
 * Vite's dev server only serves files inside `server.fs.allow`, and Vitest loads
 * setup files through that server. When node_modules is a symlink pointing
 * outside the project (a shared dependency tree across worktrees), the requested
 * `/@fs/<real path>` falls outside the allow list and every suite dies at setup
 * with "Cannot find module … /@fs/…/node_modules/fake-indexeddb/auto/index.mjs".
 * In a normal in-project install the realpath is the same directory, so this is
 * a no-op there.
 */
const nodeModulesDir = (() => {
	const own = path.resolve(__dirname, "node_modules")
	try {
		return realpathSync(own)
	} catch {
		return own
	}
})()

export default defineConfig({
	plugins: [i18nPatchesPlugin(path.resolve(__dirname, "..")), vue()],
	resolve: {
		alias: {
			"@": path.resolve(__dirname, "src"),
			// More specific first: a bare "frappe-ui" alias also matches "frappe-ui/…" imports.
			"frappe-ui/experimental": path.resolve(__dirname, "src/test/frappe-ui-experimental-stub.ts"),
			"frappe-ui/editor": path.resolve(__dirname, "src/test/frappe-ui-editor-stub.ts"),
			"frappe-ui": path.resolve(__dirname, "recorder/frappeUi.ts"),
			"~icons/lucide/scan": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/alert-circle": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/chevron-down": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/clock": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/download": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/external-link": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/square-arrow-out-up-right": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/eye": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/info": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/link-2": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/arrow-left-right": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/rotate-ccw": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/share-2": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/square-pen": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/corner-left-up": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/monitor-cog": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/star": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/trash": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/file-cog": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/file-text": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/file-spreadsheet": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/building-2": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/lock": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/globe-2": path.resolve(__dirname, "src/test/icon-stub.ts"),
			"~icons/lucide/message-square-quote": path.resolve(__dirname, "src/test/icon-stub.ts"),
		},
	},
	server: {
		fs: { allow: [__dirname, nodeModulesDir] },
	},
	test: {
		environment: "jsdom",
		include: ["src/**/*.test.{js,ts}", "recorder/**/*.test.{js,ts}"],
		setupFiles: ["fake-indexeddb/auto"],
		retry: process.env.CI ? 2 : 0,
		silent: true,
		coverage: {
			provider: "v8",
			include: ["src/**/*.{js,ts,vue}", "recorder/**/*.{ts,vue}"],
			exclude: [
				"**/*.test.{js,ts}",
				"**/test-utils.{js,ts}",
				"src/apps/sheets/engine/difftest/**",
				"src/test/**",
			],
			reporter: ["text", "json-summary", "lcov", "cobertura"],
			reportsDirectory: "test-results/coverage",
		},
	},
});
