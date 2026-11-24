import { createResource } from 'frappe-ui'

/**
 * Studio app lifecycle.
 *
 * The suite's `__()` translation plugin is deliberately endpoint-agnostic: it
 * only reads `window.translatedMessages`. Each app runtime fills that map once
 * on first navigation. Studio was the only app without a runtime, so its
 * `__()` calls never got a dictionary and the whole UI stayed in English —
 * even when the site language is `zh`.
 *
 * `setupTheme()` is already called by StudioLayout, so this only loads the
 * dictionary. Returning the fetch promise lets the router's `beforeEach`
 * await it, so the first render already has translations.
 */
export function bootstrap() {
  if (!window.translatedMessages) {
    return createResource({
      url: 'suite.document_studio.api.get_translations',
      cache: 'translations',
      transform: (data: Record<string, string>) => (window.translatedMessages = data),
    }).fetch()
  }
}
