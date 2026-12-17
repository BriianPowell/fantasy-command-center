# Games calibration

Module: `experiments/games_calibration_experiment.py`. Follow-up to [games](games.md)
after wiring the model into the board sent several QBs who played 7-9 games in 2025
(Burrow, Daniels, Purdy) from the top 60 to rank 400+.

Data: nflverse 2006-2025, 19 transitions, qualified players (6+ games) who appear the
next season. Short season = availability at or below 0.65 (about 11 of 17 games).

## Is the line biased at the low end?

No. Actual minus predicted next-season games, by availability band, for the shipped line:

| Band       | QB    | RB    | WR    | TE    |
| ---------- | ----- | ----- | ----- | ----- |
| below 0.5  | +0.88 | +0.08 | +0.05 | +0.20 |
| 0.5 - 0.65 | -0.85 | +0.14 | +0.34 | -0.08 |
| 0.65 - 0.8 | +0.89 | -0.01 | -0.45 | -0.35 |
| 0.8 - 0.9  | -0.92 | -0.58 | -0.26 | +0.15 |
| 0.9 and up | +0.12 | +0.23 | +0.13 | +0.03 |

Residuals stay within about a game and alternate in sign. QBs who played about half
a season really did play about 7.9 games the next year (n=122). The pre-registered
"within half a game, change nothing" check does not clear at QB (noise of about
0.9), so the challengers were run.

## Challengers vs the shipped line (short-season rows)

| Challenger    | QB gain (wins/19) | RB   | WR   | TE   | Passes |
| ------------- | ----------------- | ---- | ---- | ---- | ------ |
| hinge         | -0.6%             | -0.2 | -0.3 | -0.2 | no     |
| buckets       | -1.4%             | -0.3 | -1.0 | -0.3 | no     |
| history       | +5.3% (14/19)     | +1.1 | +0.1 | +1.1 | no     |
| history+hinge | +4.8% (13/19)     | +0.9 | -0.3 | +0.9 | no     |

Bending the low end (hinge, buckets) does not help, so the straight line is not
miscalibrated there. Three-season history helps QB (5.3%, interval excludes zero)
but wins 14 of 19 folds against the required 15, so it fails the rule by one fold.
RB and TE gain about 1% with a lower bound near zero.

## Conclusion

Nothing ships. The games model is right on average: a QB who played half a season is
expected to play about 8 games, and the numbers say so. The big rank drops come from how
the board uses it. VOR compares a player's expected season total with replacement level,
but a manager covers missed games with a replacement player, not zero. Shipped fix: value over
replacement is now the per-game edge times expected games, so missed games are covered at
replacement level (`promote.value_over_replacement`, `replacementLevel.ts`).

Open: QB history (5%, one fold short) is the only signal worth revisiting, and it would
need FantasyPros history, which drops seasons under 6 games.
