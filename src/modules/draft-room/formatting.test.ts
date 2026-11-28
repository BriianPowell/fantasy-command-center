import { describe, expect, it } from 'vitest'
import { formatModelVersion } from './formatting'
import { defaultModelManifest } from '../../data/defaultInputs'

describe('formatModelVersion', () => {
  it('shows the target season and the UTC generation date', () => {
    expect(
      formatModelVersion({
        targetSeason: '2025',
        generatedAt: '2026-11-28T21:00:15.688028Z',
      })
    ).toBe('2025 \u00b7 2026-11-28')
  })

  it('formats the shipped export manifest', () => {
    expect(defaultModelManifest.exportSchemaVersion).toBe(1)
    expect(formatModelVersion(defaultModelManifest)).toMatch(
      /^\d{4} \u00b7 \d{4}-\d{2}-\d{2}$/
    )
  })
})
