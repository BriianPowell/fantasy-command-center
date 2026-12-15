import type { Position } from './types'

/** One player's recent usage trend, from `fcc waiver-signals` (nflverse). */
export interface WaiverSignal {
  name: string
  opportunityDelta?: number
  opportunityRank: number
  playerId: string
  pointsOverExpected?: number
  position: Position
  recentExpectedPprPerGame?: number
  recentGames: number
  recentOpportunityPerGame: number
  recentPprPerGame: number
  recentSnapShare?: number
  sleeperId: string
  snapShareDelta?: number
  team: string
}

export interface WaiverSignals {
  generatedAt: string
  records: WaiverSignal[]
  season: string
  source: string
  throughWeek: number
  windowWeeks: number
}

export interface WaiverTarget {
  signal: WaiverSignal
  /** Headline number shown on the tile. */
  trailingLabel: string
  /** Short context lines under the player name. */
  meta: string[]
}

export interface WaiverTargetLists {
  /** Usage climbing: more touches or snaps than earlier in the season. */
  rising: WaiverTarget[]
  /** Scoring below what their usage predicts, so likely to bounce back. */
  usageAheadOfScoring: WaiverTarget[]
}

const POSITIONS: ReadonlySet<string> = new Set(['QB', 'RB', 'WR', 'TE'])
const MIN_OPPORTUNITY_RISE = 2
const MIN_SNAP_SHARE_RISE = 0.1
const MIN_POINTS_UNDER_EXPECTED = -2
const LIST_SIZE = 5

/**
 * Parse the published JSON defensively. Returns undefined for anything that is not
 * the expected shape, so a bad or missing file never breaks the dashboard.
 */
export function parseWaiverSignals(raw: unknown): WaiverSignals | undefined {
  if (!isRecord(raw) || !Array.isArray(raw.records)) {
    return undefined
  }

  const records = raw.records.filter(isWaiverSignal)

  if (
    typeof raw.generatedAt !== 'string' ||
    typeof raw.throughWeek !== 'number' ||
    typeof raw.season !== 'string'
  ) {
    return undefined
  }

  return {
    generatedAt: raw.generatedAt,
    records,
    season: raw.season,
    source: typeof raw.source === 'string' ? raw.source : 'nflverse',
    throughWeek: raw.throughWeek,
    windowWeeks: typeof raw.windowWeeks === 'number' ? raw.windowWeeks : 3,
  }
}

/**
 * Free-agent waiver targets for one league. `rosteredPlayerIds` holds Sleeper player
 * ids already on a roster in that league; `isPositionEligible` drops positions the
 * league has no slot for (for example QBs in a one-QB league without a superflex).
 */
export function buildWaiverTargets(
  signals: WaiverSignals,
  rosteredPlayerIds: ReadonlySet<string>,
  isPositionEligible: (position: Position) => boolean = () => true
): WaiverTargetLists {
  const available = signals.records.filter(
    (signal) =>
      !rosteredPlayerIds.has(signal.sleeperId) &&
      isPositionEligible(signal.position)
  )

  const rising = available
    .filter(
      (signal) =>
        (signal.opportunityDelta ?? 0) >= MIN_OPPORTUNITY_RISE ||
        (signal.snapShareDelta ?? 0) >= MIN_SNAP_SHARE_RISE
    )
    .sort(
      (a, b) =>
        risingScore(b) - risingScore(a) ||
        a.opportunityRank - b.opportunityRank ||
        a.sleeperId.localeCompare(b.sleeperId)
    )
    .slice(0, LIST_SIZE)
    .map(toRisingTarget)

  const usageAheadOfScoring = available
    .filter(
      (signal) => (signal.pointsOverExpected ?? 0) <= MIN_POINTS_UNDER_EXPECTED
    )
    .sort(
      (a, b) =>
        (a.pointsOverExpected ?? 0) - (b.pointsOverExpected ?? 0) ||
        a.sleeperId.localeCompare(b.sleeperId)
    )
    .slice(0, LIST_SIZE)
    .map(toUsageAheadTarget)

  return { rising, usageAheadOfScoring }
}

/** Touches gained per game, with each 10 points of snap share worth 1 touch. */
function risingScore(signal: WaiverSignal): number {
  return (signal.opportunityDelta ?? 0) + (signal.snapShareDelta ?? 0) * 10
}

function toRisingTarget(signal: WaiverSignal): WaiverTarget {
  const meta = [
    `${signal.team} ${signal.position}`,
    `${formatNumber(signal.recentOpportunityPerGame)} touches/g`,
  ]

  if (signal.recentSnapShare !== undefined) {
    meta.push(`${Math.round(signal.recentSnapShare * 100)}% snaps`)
  }

  return {
    meta,
    signal,
    trailingLabel:
      signal.opportunityDelta !== undefined
        ? `${formatSigned(signal.opportunityDelta)} touches/g`
        : `${formatSigned((signal.snapShareDelta ?? 0) * 100)}% snaps`,
  }
}

function toUsageAheadTarget(signal: WaiverSignal): WaiverTarget {
  return {
    meta: [
      `${signal.team} ${signal.position}`,
      `${formatNumber(signal.recentPprPerGame)} PPR/g`,
      `${formatNumber(signal.recentExpectedPprPerGame ?? 0)} expected`,
    ],
    signal,
    trailingLabel: `${formatSigned(signal.pointsOverExpected ?? 0)} vs expected`,
  }
}

function formatNumber(value: number): string {
  return value.toFixed(1)
}

function formatSigned(value: number): string {
  return `${value >= 0 ? '+' : ''}${value.toFixed(1)}`
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isWaiverSignal(value: unknown): value is WaiverSignal {
  return (
    isRecord(value) &&
    typeof value.sleeperId === 'string' &&
    typeof value.playerId === 'string' &&
    typeof value.name === 'string' &&
    typeof value.team === 'string' &&
    typeof value.position === 'string' &&
    POSITIONS.has(value.position) &&
    typeof value.opportunityRank === 'number' &&
    typeof value.recentOpportunityPerGame === 'number' &&
    typeof value.recentPprPerGame === 'number' &&
    typeof value.recentGames === 'number'
  )
}
