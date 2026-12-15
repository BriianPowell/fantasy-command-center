import { describe, expect, it } from 'vitest'
import {
  buildWaiverTargets,
  parseWaiverSignals,
  type WaiverSignal,
} from './waiverSignals'

function signal(overrides: Partial<WaiverSignal>): WaiverSignal {
  return {
    name: 'Player',
    opportunityRank: 10,
    playerId: '00-0',
    position: 'RB',
    recentGames: 3,
    recentOpportunityPerGame: 10,
    recentPprPerGame: 10,
    sleeperId: '1',
    team: 'AAA',
    ...overrides,
  }
}

function artifact(records: unknown[]) {
  return {
    generatedAt: '2026-12-02T00:00:00Z',
    records,
    season: '2026',
    source: 'nflverse',
    throughWeek: 12,
    windowWeeks: 3,
  }
}

describe('parseWaiverSignals', () => {
  it('keeps well-formed records and drops malformed ones', () => {
    const parsed = parseWaiverSignals(
      artifact([signal({ sleeperId: '5' }), { sleeperId: 7 }, null])
    )

    expect(parsed?.records.map((record) => record.sleeperId)).toEqual(['5'])
    expect(parsed?.throughWeek).toBe(12)
  })

  it('rejects anything that is not the expected artifact', () => {
    expect(parseWaiverSignals(null)).toBeUndefined()
    expect(parseWaiverSignals({ records: [] })).toBeUndefined()
    expect(parseWaiverSignals('nope')).toBeUndefined()
  })

  it('drops positions the Film Room does not cover', () => {
    const parsed = parseWaiverSignals(
      artifact([signal({ sleeperId: '9', position: 'K' as never })])
    )

    expect(parsed?.records).toEqual([])
  })
})

describe('buildWaiverTargets', () => {
  const records = [
    signal({ name: 'Rostered Riser', opportunityDelta: 9, sleeperId: '1' }),
    signal({ name: 'Big Riser', opportunityDelta: 6, sleeperId: '2' }),
    signal({ name: 'Small Riser', opportunityDelta: 2.5, sleeperId: '3' }),
    signal({ name: 'Flat', opportunityDelta: 0.5, sleeperId: '4' }),
    signal({
      name: 'Snap Riser',
      opportunityDelta: 0,
      recentSnapShare: 0.7,
      sleeperId: '5',
      snapShareDelta: 0.3,
    }),
    signal({
      name: 'Unlucky',
      pointsOverExpected: -5,
      recentExpectedPprPerGame: 14,
      recentPprPerGame: 9,
      sleeperId: '6',
    }),
    signal({ name: 'Lucky', pointsOverExpected: 6, sleeperId: '7' }),
    signal({
      name: 'Slightly Unlucky',
      pointsOverExpected: -2.5,
      sleeperId: '8',
    }),
  ]
  const signals = parseWaiverSignals(artifact(records))!

  it('leaves out rostered players and orders risers by gain', () => {
    const { rising } = buildWaiverTargets(signals, new Set(['1']))

    expect(rising.map((target) => target.signal.name)).toEqual([
      'Big Riser',
      'Snap Riser',
      'Small Riser',
    ])
    expect(rising[0]?.trailingLabel).toBe('+6.0 touches/g')
  })

  it('lists the most unlucky free agents first and skips lucky ones', () => {
    const { usageAheadOfScoring } = buildWaiverTargets(signals, new Set())

    expect(usageAheadOfScoring.map((target) => target.signal.name)).toEqual([
      'Unlucky',
      'Slightly Unlucky',
    ])
    expect(usageAheadOfScoring[0]?.trailingLabel).toBe('-5.0 vs expected')
  })

  it('drops positions the league cannot start', () => {
    const mixed = parseWaiverSignals(
      artifact([
        signal({ opportunityDelta: 9, position: 'QB', sleeperId: 'q' }),
        signal({ opportunityDelta: 3, position: 'RB', sleeperId: 'r' }),
      ])
    )!

    const { rising } = buildWaiverTargets(
      mixed,
      new Set(),
      (position) => position !== 'QB'
    )

    expect(rising.map((target) => target.signal.sleeperId)).toEqual(['r'])
  })

  it('caps each list at five players', () => {
    const many = parseWaiverSignals(
      artifact(
        Array.from({ length: 9 }, (_, index) =>
          signal({ opportunityDelta: 3 + index, sleeperId: `r${index}` })
        )
      )
    )!

    expect(buildWaiverTargets(many, new Set()).rising).toHaveLength(5)
  })
})
