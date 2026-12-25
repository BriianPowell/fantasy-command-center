import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { FilmRoomModule } from './FilmRoomModule'
import type { NormalizedLeagueData } from '../../domain/types'

const baseLeagueData: NormalizedLeagueData = {
  league: {
    id: 'league-1',
    name: 'League One',
    provider: 'sleeper',
    season: '2026',
    settings: {
      rosterSlots: {
        QB: 1,
        RB: 1,
        WR: 1,
        TE: 1,
        K: 0,
        DEF: 0,
        DB: 0,
        DL: 0,
        LB: 0,
        IDP: 0,
        FLEX: 1,
        SUPER_FLEX: 0,
        BN: 4,
      },
      scoringType: 'ppr',
      teams: 2,
    },
  },
  players: [
    {
      fullName: 'Starting Quarterback',
      id: 'starter-qb',
      positions: ['QB'],
      providerPlayerId: 'starter-qb',
      searchRank: 10,
      team: 'BUF',
    },
    {
      fullName: 'Trending Receiver',
      id: 'trending-wr',
      positions: ['WR'],
      providerPlayerId: 'trending-wr',
      searchRank: 40,
      team: 'KC',
    },
  ],
  rosters: [
    {
      playerIds: ['starter-qb'],
      starters: ['starter-qb'],
      teamId: 'team-1',
    },
  ],
  teams: [
    {
      id: 'team-1',
      name: 'Team One',
      ownerName: 'Owner One',
    },
    {
      id: 'team-2',
      name: 'Team Two',
      ownerName: 'Owner Two',
    },
  ],
}

describe('FilmRoomModule', () => {
  it('renders useful empty states when weekly data is unavailable', () => {
    render(
      <FilmRoomModule
        data={baseLeagueData}
        isMinimized={false}
        onToggleMinimized={vi.fn()}
        selectedTeamId="team-1"
      />
    )

    expect(
      screen.getByRole('heading', { name: 'Film Room' })
    ).toBeInTheDocument()
    expect(screen.getByText('Week TBD')).toBeInTheDocument()
    expect(
      screen.getByText('Matchup data has not loaded yet.')
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'Start/sit signals will appear once weekly matchup starters are available.'
      )
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'Trending free-agent targets will appear once weekly data loads.'
      )
    ).toBeInTheDocument()
  })

  it('renders matchup, starter, and free-agent target content', () => {
    render(
      <FilmRoomModule
        data={{
          ...baseLeagueData,
          weekly: {
            matchups: [
              {
                matchupId: 1,
                playerIds: ['starter-qb'],
                playerPoints: { 'starter-qb': 12 },
                points: 88.4,
                starterPoints: [12],
                starters: ['starter-qb'],
                teamId: 'team-1',
              },
              {
                matchupId: 1,
                playerIds: [],
                playerPoints: {},
                points: 77.2,
                starterPoints: [],
                starters: [],
                teamId: 'team-2',
              },
            ],
            transactions: [],
            trendingAdds: [
              { count: 345, playerId: 'trending-wr', type: 'add' },
            ],
            week: 1,
          },
        }}
        isMinimized={false}
        onToggleMinimized={vi.fn()}
        selectedTeamId="team-1"
      />
    )

    expect(screen.getByText('Week 1')).toBeInTheDocument()
    expect(screen.getByText('Team Two')).toBeInTheDocument()
    expect(screen.getByText('Starting Quarterback')).toBeInTheDocument()
    expect(screen.getByText('Trending Receiver')).toBeInTheDocument()
    expect(screen.getByText('345 adds')).toBeInTheDocument()
  })

  it('shows waiver targets only for free agents in this league', () => {
    const signal = {
      name: 'Waiver Back',
      opportunityDelta: 5,
      opportunityRank: 1,
      playerId: '00-1',
      position: 'RB' as const,
      recentGames: 3,
      recentOpportunityPerGame: 14,
      recentPprPerGame: 11,
      sleeperId: 'free-rb',
      team: 'DEN',
    }

    render(
      <FilmRoomModule
        data={{
          ...baseLeagueData,
          weekly: {
            matchups: [],
            transactions: [],
            trendingAdds: [],
            waiverSignals: {
              generatedAt: '2026-12-02T00:00:00Z',
              records: [
                signal,
                { ...signal, name: 'Rostered Back', sleeperId: 'starter-qb' },
              ],
              season: '2026',
              source: 'nflverse (nflreadpy), CC-BY 4.0',
              throughWeek: 12,
              windowWeeks: 3,
            },
            week: 12,
          },
        }}
        isMinimized={false}
        onToggleMinimized={vi.fn()}
        selectedTeamId="team-1"
      />
    )

    expect(screen.getByText('Waiver Back')).toBeInTheDocument()
    expect(screen.getByText('+5.0 touches/g')).toBeInTheDocument()
    expect(screen.queryByText('Rostered Back')).not.toBeInTheDocument()
    expect(screen.getByText(/CC-BY 4.0/)).toBeInTheDocument()
  })

  it('hides the waiver section when no signals were published', () => {
    render(
      <FilmRoomModule
        data={baseLeagueData}
        isMinimized={false}
        onToggleMinimized={vi.fn()}
        selectedTeamId="team-1"
      />
    )

    expect(screen.queryByText('Waiver: Rising Usage')).not.toBeInTheDocument()
  })

  it('hides trending players at positions the league cannot start', () => {
    const withKicker = (kickerSlots: number): NormalizedLeagueData => ({
      ...baseLeagueData,
      league: {
        ...baseLeagueData.league,
        settings: {
          ...baseLeagueData.league.settings,
          rosterSlots: {
            ...baseLeagueData.league.settings.rosterSlots,
            K: kickerSlots,
          },
        },
      },
      players: [
        ...baseLeagueData.players,
        {
          fullName: 'Trending Kicker',
          id: 'trending-k',
          positions: ['K'],
          providerPlayerId: 'trending-k',
          searchRank: 300,
          team: 'LAR',
        },
      ],
      weekly: {
        matchups: [],
        transactions: [],
        trendingAdds: [
          { count: 900, playerId: 'trending-k', type: 'add' },
          { count: 345, playerId: 'trending-wr', type: 'add' },
        ],
        week: 1,
      },
    })

    const { unmount } = render(
      <FilmRoomModule
        data={withKicker(0)}
        isMinimized={false}
        onToggleMinimized={vi.fn()}
        selectedTeamId="team-1"
      />
    )

    expect(screen.queryByText('Trending Kicker')).not.toBeInTheDocument()
    expect(screen.getByText('Trending Receiver')).toBeInTheDocument()
    unmount()

    render(
      <FilmRoomModule
        data={withKicker(1)}
        isMinimized={false}
        onToggleMinimized={vi.fn()}
        selectedTeamId="team-1"
      />
    )

    expect(screen.getByText('Trending Kicker')).toBeInTheDocument()
  })

  it('flags a bench player the model clearly prefers and shows projections', () => {
    render(
      <FilmRoomModule
        data={{
          ...baseLeagueData,
          players: [
            ...baseLeagueData.players,
            {
              fullName: 'Bench Quarterback',
              id: 'bench-qb',
              positions: ['QB'],
              providerPlayerId: 'bench-qb',
              team: 'DAL',
            },
          ],
          weekly: {
            matchups: [
              {
                matchupId: 1,
                playerIds: ['starter-qb', 'bench-qb'],
                playerPoints: {},
                points: 0,
                starterPoints: [],
                starters: ['starter-qb'],
                teamId: 'team-1',
              },
            ],
            transactions: [],
            trendingAdds: [
              { count: 345, playerId: 'trending-wr', type: 'add' },
            ],
            week: 5,
          },
        }}
        isMinimized={false}
        onToggleMinimized={vi.fn()}
        projections={[
          { playerId: 'starter-qb', projectedPoints: 170, source: 'test' },
          { playerId: 'bench-qb', projectedPoints: 255, source: 'test' },
          { playerId: 'trending-wr', projectedPoints: 204, source: 'test' },
        ]}
        selectedTeamId="team-1"
      />
    )

    expect(screen.getByText('Consider swap')).toBeInTheDocument()
    expect(screen.getByText('Bench Quarterback +5.0/g')).toBeInTheDocument()
    expect(screen.getByText('10.0 proj/g')).toBeInTheDocument()
    expect(screen.getByText('12.0 proj/g')).toBeInTheDocument()
  })

  it('still shows waiver signals and trends when matchups are missing', () => {
    render(
      <FilmRoomModule
        data={{
          ...baseLeagueData,
          weekly: {
            matchups: [],
            transactions: [],
            trendingAdds: [
              { count: 345, playerId: 'trending-wr', type: 'add' },
            ],
          },
        }}
        isMinimized={false}
        onToggleMinimized={vi.fn()}
        selectedTeamId="team-1"
      />
    )

    expect(screen.getByText('Week TBD')).toBeInTheDocument()
    expect(screen.getByText('345 adds')).toBeInTheDocument()
    expect(screen.getByText('Sleeper rank 40')).toBeInTheDocument()
  })
})
