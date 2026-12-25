import { Children } from 'react'
import './filmRoom.css'
import { dashboardModuleLabels } from '../../components/dashboard/dashboardTypes'
import { ModuleTrimToggle } from '../../components/dashboard/ModuleTrimToggle'
import { getSleeperPlayerImageUrl } from '../../components/player/playerAssets'
import { PlayerReferenceTile } from '../../components/player/PlayerReferenceTile'
import { SlotBadge } from '../../components/player/SlotBadge'
import {
  buildStartSitSignals,
  getPlayerOutlook,
  type PlayerOutlook,
  type StartSitSignal,
} from '../../domain/filmRoomInsights'
import { formatDraftValueScore } from '../../domain/playerValueUtils'
import {
  getPositionClass,
  getPrimaryPosition,
  isPositionConfiguredForLeague,
} from '../../domain/positionUtils'
import { computeReplacementPoints } from '../../domain/replacementLevel'
import type {
  LeagueSettings,
  NormalizedLeagueData,
  Player,
  Projection,
  TrendingPlayer,
} from '../../domain/types'
import {
  buildWaiverTargets,
  type WaiverTarget,
  type WaiverTargetLists,
} from '../../domain/waiverSignals'

const START_SIT_LIMIT = 6

interface FilmRoomModuleProps {
  data: NormalizedLeagueData
  isMinimized: boolean
  onToggleMinimized: () => void
  /** Model projections used to value starters and free agents. */
  projections?: Projection[]
  selectedTeamId: string
}

interface FreeAgentTarget {
  player: Player
  trend: TrendingPlayer
}

export function FilmRoomModule({
  data,
  isMinimized,
  onToggleMinimized,
  projections = [],
  selectedTeamId,
}: FilmRoomModuleProps) {
  const weekly = data.weekly
  const playersById = new Map(data.players.map((player) => [player.id, player]))
  const rosteredPlayerIds = new Set(
    data.rosters.flatMap((roster) => roster.playerIds)
  )
  const selectedMatchup = weekly?.matchups.find(
    (matchup) => matchup.teamId === selectedTeamId
  )
  const opponentMatchup =
    selectedMatchup?.matchupId === undefined
      ? undefined
      : weekly?.matchups.find(
          (matchup) =>
            matchup.matchupId === selectedMatchup.matchupId &&
            matchup.teamId !== selectedTeamId
        )
  const opponentTeam = data.teams.find(
    (team) => team.id === opponentMatchup?.teamId
  )
  const projectionByPlayerId = new Map(
    projections.map((projection) => [projection.playerId, projection])
  )
  const replacementPoints = computeReplacementPoints(
    data.players,
    projections,
    data.league.settings
  )
  const startSitSignals = buildStartSitSignals({
    matchup: selectedMatchup,
    playersById,
    projectionByPlayerId,
    replacementPoints,
  }).slice(0, START_SIT_LIMIT)
  const waiverTargets = weekly?.waiverSignals
    ? buildWaiverTargets(weekly.waiverSignals, rosteredPlayerIds, (position) =>
        isPositionConfiguredForLeague(position, data.league.settings)
      )
    : undefined
  const freeAgentTargets = buildFreeAgentTargets({
    leagueSettings: data.league.settings,
    playersById,
    rosteredPlayerIds,
    trends: weekly?.trendingAdds ?? [],
  })

  return (
    <section
      className={
        isMinimized
          ? 'panel film-room-panel module-is-minimized'
          : 'panel film-room-panel'
      }
    >
      <ModuleTrimToggle
        isMinimized={isMinimized}
        moduleName={dashboardModuleLabels.filmRoom}
        onToggle={onToggleMinimized}
      />
      <header className="film-room-header">
        <div>
          <p className="eyebrow">Weekly Insights</p>
          <h2>{dashboardModuleLabels.filmRoom}</h2>
        </div>
        <span className="film-room-week">
          {weekly?.week ? `Week ${weekly.week}` : 'Week TBD'}
        </span>
      </header>

      {!isMinimized ? (
        <div className="film-room-grid">
          <FilmRoomSection
            emptyText="Matchup data has not loaded yet."
            title="Matchup Snapshot"
          >
            {selectedMatchup ? (
              <div className="film-room-matchup-card">
                <span>
                  Your points{' '}
                  <strong>{selectedMatchup.points.toFixed(1)}</strong>
                </span>
                <span>
                  Opponent{' '}
                  <strong>{opponentTeam?.name ?? 'Matchup pending'}</strong>
                </span>
                {opponentMatchup ? (
                  <span>
                    Opponent points{' '}
                    <strong>{opponentMatchup.points.toFixed(1)}</strong>
                  </span>
                ) : null}
              </div>
            ) : null}
          </FilmRoomSection>

          <FilmRoomSection
            emptyText="Start/sit signals will appear once weekly matchup starters are available."
            title="Start/Sit Signals"
          >
            {startSitSignals.map((signal) => (
              <FilmRoomPlayerTile
                key={signal.player.id}
                meta={startSitMeta(signal)}
                outlook={signal.outlook}
                player={signal.player}
                trailingLabel={startSitLabel(signal)}
              />
            ))}
            {startSitSignals.length ? (
              <p className="film-room-waiver-note">
                Season-long per-game projections, not this week&apos;s matchup.
              </p>
            ) : null}
          </FilmRoomSection>

          <FilmRoomSection
            emptyText="Trending free-agent targets will appear once weekly data loads."
            title="Free-Agent Targets"
          >
            {freeAgentTargets.map(({ player, trend }) => (
              <FilmRoomPlayerTile
                key={player.id}
                outlook={getPlayerOutlook(
                  player,
                  projectionByPlayerId,
                  replacementPoints
                )}
                player={player}
                trailingLabel={`${trend.count.toLocaleString()} adds`}
              />
            ))}
          </FilmRoomSection>
        </div>
      ) : null}

      {!isMinimized && weekly?.waiverSignals && waiverTargets ? (
        <WaiverTargets
          lists={waiverTargets}
          source={weekly.waiverSignals.source}
          throughWeek={weekly.waiverSignals.throughWeek}
          windowWeeks={weekly.waiverSignals.windowWeeks}
        />
      ) : null}
    </section>
  )
}

function WaiverTargets({
  lists,
  source,
  throughWeek,
  windowWeeks,
}: {
  lists: WaiverTargetLists
  source: string
  throughWeek: number
  windowWeeks: number
}) {
  return (
    <div className="film-room-waiver">
      <div className="film-room-waiver-grid">
        <FilmRoomSection
          emptyText="No free agents are gaining usage right now."
          title="Waiver: Rising Usage"
        >
          {lists.rising.map((target) => (
            <WaiverTargetTile key={target.signal.sleeperId} target={target} />
          ))}
        </FilmRoomSection>
        <FilmRoomSection
          emptyText="No free agents are scoring well below their usage."
          title="Waiver: Due for a Bounce"
        >
          {lists.usageAheadOfScoring.map((target) => (
            <WaiverTargetTile key={target.signal.sleeperId} target={target} />
          ))}
        </FilmRoomSection>
      </div>
      <p className="film-room-waiver-note">
        Weeks {Math.max(1, throughWeek - windowWeeks + 1)}-{throughWeek} versus
        earlier weeks, PPR points. {source}.
      </p>
    </div>
  )
}

function WaiverTargetTile({ target }: { target: WaiverTarget }) {
  const { signal } = target

  return (
    <PlayerReferenceTile
      avatarUrl={getSleeperPlayerImageUrl(signal.sleeperId)}
      className={getPositionClass(signal.position)}
      leadingLabel={<SlotBadge slotLabel={signal.position} />}
      meta={target.meta}
      playerName={signal.name}
      trailingLabel={target.trailingLabel}
    />
  )
}

function FilmRoomSection({
  children,
  emptyText,
  title,
}: {
  children: React.ReactNode
  emptyText: string
  title: string
}) {
  const hasContent = Boolean(children) && childrenHasItems(children)

  return (
    <section className="film-room-section">
      <header>
        <h3>{title}</h3>
      </header>
      <div className="film-room-section-body">
        {hasContent ? children : <p>{emptyText}</p>}
      </div>
    </section>
  )
}

function FilmRoomPlayerTile({
  meta = [],
  outlook,
  player,
  trailingLabel,
}: {
  meta?: string[]
  outlook?: PlayerOutlook
  player: Player
  trailingLabel: string
}) {
  const primaryPosition = getPrimaryPosition(player.positions)

  return (
    <PlayerReferenceTile
      avatarUrl={getSleeperPlayerImageUrl(player.providerPlayerId)}
      className={
        primaryPosition ? getPositionClass(primaryPosition) : undefined
      }
      leadingLabel={
        primaryPosition ? <SlotBadge slotLabel={primaryPosition} /> : null
      }
      meta={[
        player.team ?? 'FA',
        ...(player.byeWeek ? [`Bye ${player.byeWeek}`] : []),
        ...outlookMeta(player, outlook),
        ...meta,
      ]}
      playerName={player.fullName}
      trailingLabel={trailingLabel}
    />
  )
}

/** Projection numbers when the model has them, else the Sleeper search rank. */
function outlookMeta(player: Player, outlook?: PlayerOutlook): string[] {
  if (!outlook) {
    return [
      player.searchRank ? `Sleeper rank ${player.searchRank}` : 'No projection',
    ]
  }

  return [
    `${outlook.pointsPerGame.toFixed(1)} proj/g`,
    ...(outlook.valueOverReplacement === undefined
      ? []
      : [`${formatDraftValueScore(outlook.valueOverReplacement)} vs repl.`]),
  ]
}

function startSitLabel(signal: StartSitSignal): string {
  if (signal.swapFor) {
    return 'Consider swap'
  }

  return signal.outlook ? 'Start' : 'No projection'
}

function startSitMeta(signal: StartSitSignal): string[] {
  return signal.swapFor && signal.gap !== undefined
    ? [`${signal.swapFor.fullName} +${signal.gap.toFixed(1)}/g`]
    : []
}

function buildFreeAgentTargets({
  leagueSettings,
  playersById,
  rosteredPlayerIds,
  trends,
}: {
  leagueSettings: LeagueSettings
  playersById: Map<string, Player>
  rosteredPlayerIds: Set<string>
  trends: TrendingPlayer[]
}): FreeAgentTarget[] {
  return trends
    .flatMap((trend) => {
      const player = playersById.get(trend.playerId)

      const position = player ? getPrimaryPosition(player.positions) : undefined

      // Sleeper's trending list is league-agnostic: skip rostered players and
      // positions this league has no slot for (no kickers in a no-kicker league).
      if (
        !player ||
        !position ||
        rosteredPlayerIds.has(player.id) ||
        !isPositionConfiguredForLeague(position, leagueSettings)
      ) {
        return []
      }

      return [{ player, trend }]
    })
    .sort((a, b) => b.trend.count - a.trend.count)
    .slice(0, 5)
}

function childrenHasItems(children: React.ReactNode): boolean {
  return Children.toArray(children).length > 0
}
