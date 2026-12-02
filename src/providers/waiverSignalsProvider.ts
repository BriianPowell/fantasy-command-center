import { parseWaiverSignals, type WaiverSignals } from '../domain/waiverSignals'

/** Published by the weekly build (`fcc waiver-signals`); not in git. */
export function waiverSignalsUrl(baseUrl: string = import.meta.env.BASE_URL) {
  return `${baseUrl}data/waiver_signals.json`
}

/**
 * Load the weekly waiver signals. A missing file (404), a network failure, or a file
 * in the wrong shape all resolve to undefined: the Film Room just hides the section.
 */
export async function loadWaiverSignals(
  fetchImpl: typeof fetch = fetch
): Promise<WaiverSignals | undefined> {
  try {
    const response = await fetchImpl(waiverSignalsUrl())

    if (!response.ok) {
      return undefined
    }

    return parseWaiverSignals(await response.json())
  } catch {
    return undefined
  }
}
