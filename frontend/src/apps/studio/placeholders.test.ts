import { describe, expect, it } from 'vitest'

import { extractPlaceholderNames } from './placeholders'

describe('extractPlaceholderNames', () => {
  it('finds single tokens', () => {
    expect(extractPlaceholderNames('Hello {{ customer_name }}!')).toEqual(['customer_name'])
  })

  it('sorts and de-duplicates', () => {
    expect(
      extractPlaceholderNames('{{ date }} and {{ amount }} and {{ date }}'),
    ).toEqual(['amount', 'date'])
  })

  it('keeps nested braces out of a token', () => {
    expect(extractPlaceholderNames('{{ a {{b}} c }}')).toEqual(['b'])
  })

  it('is tolerant of missing whitespace and empty content', () => {
    expect(extractPlaceholderNames('{{x}}')).toEqual(['x'])
    expect(extractPlaceholderNames('')).toEqual([])
    expect(extractPlaceholderNames(null)).toEqual([])
    expect(extractPlaceholderNames('no tokens here')).toEqual([])
  })
})
