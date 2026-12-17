import {
  canFillFlexPosition,
  canFillSuperFlexPosition,
  getPrimaryPosition,
} from './positionUtils'
import type { LeagueSettings, Player, Position, Projection } from './types'

const FULL_SEASON_GAMES = 17

/** Points over a healthy season. Without a games estimate the total is used. */
export function fullSeasonPoints(projection: Projection): number {
  return projection.games && projection.games > 0
    ? (projection.projectedPoints / projection.games) * FULL_SEASON_GAMES
    : projection.projectedPoints
}

/**
 * Season points above a replacement player. Missed games are covered by
 * replacement, so this is the per-game edge times games expected to be played
 * (`rate x games + replacement rate x missed - replacement total`).
 * `replacementPoints` is a full-season level from `computeReplacementPoints`.
 */
export function valueOverReplacement(
  projection: Projection,
  replacementPoints: number
): number {
  const games = Math.min(
    projection.games ?? FULL_SEASON_GAMES,
    FULL_SEASON_GAMES
  )

  return (
    ((fullSeasonPoints(projection) - replacementPoints) * games) /
    FULL_SEASON_GAMES
  )
}

/**
 * Replacement level per position: the projected points of the best player a
 * team would NOT start in this league (value-over-replacement baseline).
 *
 * Starters are `teams x slots` per position. FLEX, then SUPER_FLEX, slots are
 * filled greedily with the best remaining eligible players, so a deep position
 * absorbs more flex spots. Positions without projections get no entry.
 */
export function computeReplacementPoints(
  players: Player[],
  projections: Projection[],
  leagueSettings: LeagueSettings
): Map<Position, number> {
  const pointsByPlayerId = new Map(
    projections.map((projection) => [
      projection.playerId,
      fullSeasonPoints(projection),
    ])
  )
  const pointsByPosition = new Map<Position, number[]>()

  for (const player of players) {
    const points = pointsByPlayerId.get(player.id)
    const position = getPrimaryPosition(player.positions)

    if (points === undefined || !position) {
      continue
    }

    pointsByPosition.set(position, [
      ...(pointsByPosition.get(position) ?? []),
      points,
    ])
  }

  for (const points of pointsByPosition.values()) {
    points.sort((a, b) => b - a)
  }

  const started = new Map<Position, number>()

  for (const position of pointsByPosition.keys()) {
    started.set(
      position,
      leagueSettings.teams * (leagueSettings.rosterSlots[position] ?? 0)
    )
  }

  allocateFlexSlots(
    pointsByPosition,
    started,
    leagueSettings.teams * (leagueSettings.rosterSlots.FLEX ?? 0),
    canFillFlexPosition
  )
  allocateFlexSlots(
    pointsByPosition,
    started,
    leagueSettings.teams * (leagueSettings.rosterSlots.SUPER_FLEX ?? 0),
    canFillSuperFlexPosition
  )

  const replacement = new Map<Position, number>()

  for (const [position, points] of pointsByPosition) {
    const level = points[started.get(position) ?? 0] ?? points.at(-1)

    if (level !== undefined) {
      replacement.set(position, level)
    }
  }

  return replacement
}

function allocateFlexSlots(
  pointsByPosition: Map<Position, number[]>,
  started: Map<Position, number>,
  slots: number,
  isEligible: (position: Position) => boolean
): void {
  if (slots <= 0) {
    return
  }

  const leftovers: { points: number; position: Position }[] = []

  for (const [position, points] of pointsByPosition) {
    if (!isEligible(position)) {
      continue
    }

    for (const value of points.slice(started.get(position) ?? 0)) {
      leftovers.push({ points: value, position })
    }
  }

  leftovers.sort(
    (a, b) => b.points - a.points || a.position.localeCompare(b.position)
  )

  for (const { position } of leftovers.slice(0, slots)) {
    started.set(position, (started.get(position) ?? 0) + 1)
  }
}
