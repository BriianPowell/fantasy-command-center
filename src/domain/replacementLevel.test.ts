import { describe, expect, it } from 'vitest'
import {
  computeReplacementPoints,
  fullSeasonPoints,
  valueOverReplacement,
} from './replacementLevel'
import type { LeagueSettings, Player, Position, Projection } from './types'

function settings(
  teams: number,
  slots: Partial<LeagueSettings['rosterSlots']>
): LeagueSettings {
  return {
    teams,
    scoringType: 'ppr',
    rosterSlots: {
      QB: 0,
      RB: 0,
      WR: 0,
      TE: 0,
      K: 0,
      DEF: 0,
      DL: 0,
      LB: 0,
      DB: 0,
      IDP: 0,
      FLEX: 0,
      SUPER_FLEX: 0,
      BN: 0,
      ...slots,
    },
  }
}

function pool(position: Position, points: number[]) {
  const players: Player[] = points.map((_, index) => ({
    id: `${position}-${index}`,
    providerPlayerId: `${position}-${index}`,
    fullName: `${position} ${index}`,
    positions: [position],
  }))
  const projections: Projection[] = points.map((projectedPoints, index) => ({
    playerId: `${position}-${index}`,
    projectedPoints,
    source: 'test',
  }))

  return { players, projections }
}

function combine(...pools: ReturnType<typeof pool>[]) {
  return {
    players: pools.flatMap((entry) => entry.players),
    projections: pools.flatMap((entry) => entry.projections),
  }
}

describe('computeReplacementPoints', () => {
  it('uses the first non-starter at each position', () => {
    const { players, projections } = combine(
      pool('QB', [400, 300, 200]),
      pool('RB', [300, 280, 260, 240])
    )
    const levels = computeReplacementPoints(
      players,
      projections,
      settings(1, { QB: 1, RB: 2 })
    )

    expect(levels.get('QB')).toBe(300)
    expect(levels.get('RB')).toBe(260)
  })

  it('gives flex spots to the deepest remaining RB/WR/TE', () => {
    const { players, projections } = combine(
      pool('RB', [300, 280, 260, 240, 220]),
      pool('WR', [290, 270, 250, 230])
    )
    const levels = computeReplacementPoints(
      players,
      projections,
      settings(1, { RB: 2, WR: 2, FLEX: 1 })
    )

    expect(levels.get('RB')).toBe(240)
    expect(levels.get('WR')).toBe(250)
  })

  it('lets super flex absorb quarterbacks', () => {
    const { players, projections } = combine(
      pool('QB', [400, 390, 380]),
      pool('RB', [300, 280, 260])
    )
    const levels = computeReplacementPoints(
      players,
      projections,
      settings(1, { QB: 1, RB: 1, SUPER_FLEX: 1 })
    )

    expect(levels.get('QB')).toBe(380)
    expect(levels.get('RB')).toBe(280)
  })

  it('falls back to the weakest player when the pool is short', () => {
    const { players, projections } = pool('QB', [300, 250])
    const levels = computeReplacementPoints(
      players,
      projections,
      settings(12, { QB: 1 })
    )

    expect(levels.get('QB')).toBe(250)
  })

  it('skips positions without projections', () => {
    const levels = computeReplacementPoints(
      pool('K', [1]).players,
      [],
      settings(12, { K: 1 })
    )

    expect(levels.size).toBe(0)
  })
})

describe('valueOverReplacement', () => {
  const base = { playerId: 'p', source: 'test' }

  it('rescales a games-adjusted total back to a full-season rate', () => {
    expect(
      fullSeasonPoints({ ...base, projectedPoints: 136, games: 8.5 })
    ).toBe(272)
    expect(fullSeasonPoints({ ...base, projectedPoints: 250 })).toBe(250)
  })

  it('credits the per-game edge for the games played, not the season total', () => {
    // 16 ppg over 8.5 games against a 255-point (15 ppg) replacement.
    const projection = { ...base, projectedPoints: 136, games: 8.5 }

    expect(valueOverReplacement(projection, 255)).toBe(8.5)
  })

  it('matches the old points-above-replacement when no games are given', () => {
    expect(valueOverReplacement({ ...base, projectedPoints: 300 }, 240)).toBe(
      60
    )
  })

  it('keeps an injury-prone star above a healthy replacement-level player', () => {
    const star = { ...base, projectedPoints: 160, games: 8 }
    const filler = { ...base, projectedPoints: 210 }

    expect(valueOverReplacement(star, 200)).toBeGreaterThan(
      valueOverReplacement(filler, 200)
    )
  })
})
