import { describe, expect, it, vi } from 'vitest'
import { loadWaiverSignals, waiverSignalsUrl } from './waiverSignalsProvider'

const validBody = {
  generatedAt: '2026-12-02T00:00:00Z',
  records: [],
  season: '2026',
  source: 'nflverse',
  throughWeek: 12,
  windowWeeks: 3,
}

describe('loadWaiverSignals', () => {
  it('builds the path from the site base URL', () => {
    expect(waiverSignalsUrl('/fantasy-command-center/')).toBe(
      '/fantasy-command-center/data/waiver_signals.json'
    )
  })

  it('returns parsed signals when the file exists', async () => {
    const fetchImpl = vi.fn(async () =>
      Response.json(validBody)
    ) as unknown as typeof fetch

    expect((await loadWaiverSignals(fetchImpl))?.throughWeek).toBe(12)
  })

  it('returns undefined for a missing file, bad body, or network error', async () => {
    const missing = vi.fn(
      async () => new Response('', { status: 404 })
    ) as unknown as typeof fetch
    const garbage = vi.fn(async () =>
      Response.json({ nope: true })
    ) as unknown as typeof fetch
    const offline = vi.fn(async () => {
      throw new Error('offline')
    }) as unknown as typeof fetch

    expect(await loadWaiverSignals(missing)).toBeUndefined()
    expect(await loadWaiverSignals(garbage)).toBeUndefined()
    expect(await loadWaiverSignals(offline)).toBeUndefined()
  })
})
