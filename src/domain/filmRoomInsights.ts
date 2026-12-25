import { getPrimaryPosition } from './positionUtils'
import { valueOverReplacement } from './replacementLevel'
import type { LeagueMatchup, Player, Position, Projection } from './types'

const FULL_SEASON_GAMES = 17
/** Points per game a bench player must beat a starter by to suggest a swap. */
export const SWAP_MARGIN = 1.5
const UNAVAILABLE_STATUSES: ReadonlySet<string> = new Set([
  'Out',
  'IR',
  'PUP',
  'Sus',
  'NA',
])

export interface PlayerOutlook {
  pointsPerGame: number
  /** Points above a replacement player over the season, when a baseline exists. */
  valueOverReplacement?: number
}

export interface StartSitSignal {
  /** Bench player the model prefers, when the gap clears `SWAP_MARGIN`. */
  swapFor?: Player
  gap?: number
  outlook?: PlayerOutlook
  player: Player
}

/** Per-game rate behind a projection (its total is rate x expected games). */
export function pointsPerGame(projection: Projection): number {
  const games =
    projection.games && projection.games > 0
      ? projection.games
      : FULL_SEASON_GAMES

  return projection.projectedPoints / games
}

export function getPlayerOutlook(
  player: Player,
  projectionByPlayerId: ReadonlyMap<string, Projection>,
  replacementPoints: ReadonlyMap<Position, number>
): PlayerOutlook | undefined {
  const projection = projectionByPlayerId.get(player.id)

  if (!projection) {
    return undefined
  }

  const position = getPrimaryPosition(player.positions)
  const replacement = position ? replacementPoints.get(position) : undefined

  return {
    pointsPerGame: pointsPerGame(projection),
    valueOverReplacement:
      replacement === undefined
        ? undefined
        : valueOverReplacement(projection, replacement),
  }
}

/**
 * Compares each starter with the best healthy bench player at the same position,
 * using the model's per-game projection. This is a season-long rate, not a
 * matchup-specific forecast: it flags clear lineup mistakes, not close calls.
 */
export function buildStartSitSignals({
  matchup,
  playersById,
  projectionByPlayerId,
  replacementPoints,
}: {
  matchup: LeagueMatchup | undefined
  playersById: ReadonlyMap<string, Player>
  projectionByPlayerId: ReadonlyMap<string, Projection>
  replacementPoints: ReadonlyMap<Position, number>
}): StartSitSignal[] {
  if (!matchup) {
    return []
  }

  const starterIds = new Set(matchup.starters)
  const bench = matchup.playerIds
    .filter((id) => !starterIds.has(id))
    .flatMap((id) => {
      const player = playersById.get(id)
      const projection = projectionByPlayerId.get(id)

      if (
        !player ||
        !projection ||
        UNAVAILABLE_STATUSES.has(player.injuryStatus ?? '')
      ) {
        return []
      }

      return [{ player, rate: pointsPerGame(projection) }]
    })

  return matchup.starters
    .flatMap((id) => {
      const player = playersById.get(id)

      if (!player) {
        return []
      }

      const outlook = getPlayerOutlook(
        player,
        projectionByPlayerId,
        replacementPoints
      )
      const position = getPrimaryPosition(player.positions)
      const best = outlook
        ? bench
            .filter(
              (candidate) =>
                getPrimaryPosition(candidate.player.positions) === position
            )
            .sort((a, b) => b.rate - a.rate)[0]
        : undefined
      const gap = best && outlook ? best.rate - outlook.pointsPerGame : 0

      return [
        {
          gap: gap >= SWAP_MARGIN ? gap : undefined,
          outlook,
          player,
          swapFor: gap >= SWAP_MARGIN ? best?.player : undefined,
        },
      ]
    })
    .sort(
      (a, b) =>
        (b.gap ?? 0) - (a.gap ?? 0) ||
        (b.outlook?.pointsPerGame ?? -1) - (a.outlook?.pointsPerGame ?? -1)
    )
}
