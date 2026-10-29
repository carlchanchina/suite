import { createResource } from 'frappe-ui'

export function bootstrap() {
  if (!window.translatedMessages) {
    return createResource({
      url: 'suite.drive.api.product.get_translations',
      cache: 'translations',
      transform: (data: Record<string, string>) => (window.translatedMessages = data),
    }).fetch()
  }
}
