export function formatComponentScore(score: number): string {
  const roundedScore = Math.round(score)

  return roundedScore > 0 ? `+${roundedScore}` : String(roundedScore)
}

export function formatDraftStatus(status: string | undefined): string {
  if (!status) {
    return 'No draft'
  }

  return status
    .split('_')
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

export function formatModelVersion(manifest: {
  targetSeason: string
  generatedAt: string
}): string {
  return `${manifest.targetSeason} \u00b7 ${manifest.generatedAt.slice(0, 10)}`
}
