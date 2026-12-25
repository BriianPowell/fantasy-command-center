import { describe, expect, it } from 'vitest'
import {
  buildStartSitSignals,
  getPlayerOutlook,
  pointsPerGame,
} from './filmRoomInsights'
import type { LeagueMatchup, Player, Position, Projection } from './types'

function player(id: string, position: Position, extra: Partial<Player> = {}) {
  return {
    fullName: id,
    id,
    positions: [position],
    providerPlayerId: id,
    ...extra,
  } satisfies Player
}

function projection(playerId: string, points: number, games?: number) {
  return { games, playerId, projectedPoints: points, source: 'test' }
}

const matchup: LeagueMatchup = {
  playerIds: ['wr-start', 'wr-bench', 'rb-start', 'rb-bench'],
  playerPoints: {},
  points: 0,
  starterPoints: [],
  starters: ['wr-start', 'rb-start'],
  teamId: 't1',
}

function signals(
  players: Player[],
  projections: Projection[],
  replacement = new Map<Position, number>()
) {
  return buildStartSitSignals({
    matchup,
    playersById: new Map(players.map((entry) => [entry.id, entry])),
    projectionByPlayerId: new Map(
      projections.map((entry) => [entry.playerId, entry])
    ),
    replacementPoints: replacement,
  })
}

describe('pointsPerGame', () => {
  it('divides a total by the expected games behind it', () => {
    expect(pointsPerGame(projection('a', 136, 8))).toBe(17)
    expect(pointsPerGame(projection('a', 170))).toBe(10)
  })
})

describe('getPlayerOutlook', () => {
  it('credits the rate edge for the games played', () => {
    const outlook = getPlayerOutlook(
      player('qb', 'QB'),
      new Map([['qb', projection('qb', 136, 8.5)]]),
      new Map<Position, number>([['QB', 255]])
    )

    expect(outlook?.pointsPerGame).toBe(16)
    expect(outlook?.valueOverReplacement).toBe(8.5)
  })

  it('returns nothing for a player the model has not projected', () => {
    expect(
      getPlayerOutlook(player('x', 'WR'), new Map(), new Map())
    ).toBeUndefined()
  })
})

describe('buildStartSitSignals', () => {
  const players = [
    player('wr-start', 'WR'),
    player('wr-bench', 'WR'),
    player('rb-start', 'RB'),
    player('rb-bench', 'RB'),
  ]

  it('suggests a same-position bench player who clearly out-projects a starter', () => {
    const result = signals(players, [
      projection('wr-start', 170),
      projection('wr-bench', 238),
      projection('rb-start', 255),
      projection('rb-bench', 200),
    ])

    expect(result[0]?.player.id).toBe('wr-start')
    expect(result[0]?.swapFor?.id).toBe('wr-bench')
    expect(result[0]?.gap).toBe(4)
    expect(result[1]?.swapFor).toBeUndefined()
  })

  it('ignores a gap under the swap margin and bench players of other positions', () => {
    const result = signals(players, [
      projection('wr-start', 170),
      projection('wr-bench', 187),
      projection('rb-start', 100),
      projection('rb-bench', 90),
    ])

    expect(result.every((entry) => entry.swapFor === undefined)).toBe(true)
  })

  it('never suggests an injured bench player', () => {
    const result = signals(
      [
        player('wr-start', 'WR'),
        player('wr-bench', 'WR', { injuryStatus: 'Out' }),
        player('rb-start', 'RB'),
        player('rb-bench', 'RB'),
      ],
      [projection('wr-start', 100), projection('wr-bench', 300)]
    )

    expect(result.find((e) => e.player.id === 'wr-start')?.swapFor).toBe(
      undefined
    )
  })

  it('keeps starters without a projection, without an outlook', () => {
    const result = signals(players, [projection('rb-start', 255)])

    expect(result.map((entry) => entry.player.id)).toEqual([
      'rb-start',
      'wr-start',
    ])
    expect(result[1]?.outlook).toBeUndefined()
  })

  it('returns nothing without a matchup', () => {
    expect(
      buildStartSitSignals({
        matchup: undefined,
        playersById: new Map(),
        projectionByPlayerId: new Map(),
        replacementPoints: new Map(),
      })
    ).toEqual([])
  })
})
