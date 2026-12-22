# Safety score (version 2)

FR-TRP-2, FR-TRP-4, FR-TRP-5, FR-ALT-6. Code: `src/trips/score.ts`, recorded by `src/services/trips.ts`.

## The formula

A drive starts at **100**. Every alert your unit raises takes points:

| Alarm | Points |
|---|---|
| Short beep | 3 |
| Repeated | 6 |
| Continuous | 8 |
| Loudest | 12 |

The score never goes below 0. When an alarm gets stronger, the stronger alarm is its own line.
The number of points does not depend on how long the drive was.

Each line keeps its reason (heavy eyes, looked away, phone in use, or "alert"), the time, the
points, and what was measured where there is something to measure: how long the behaviour lasted,
and for heavy eyes how long they stayed closed. Nothing is filled in when nothing was measured.

## What never takes points

Anything the phone notices (crash, SOS) and hard braking. Emergencies are listed apart.

## When there is no score

- The unit watched for less than 5 minutes, or for less than half of the drive. "Watched" means
  your face was seen and the unit was reporting alerts.
- Stretches of 10 seconds or more that were not watched are shown as gaps. They add no points and
  take none.

## Your changes

- **This was wrong**: that line's points come back. It can be undone.
- **I was a passenger**: the trip stays in your history and is left out of your averages. It can
  be undone.

Both stay on the phone.

## Averages

- The score over the last 14 days is the plain average of scored drives you drove. It needs 3.
- The weekly trend averages each week. "Your usual" is the lowest to highest of the earlier weeks.

## Older trips

Trips scored before version 2 keep their old score (per hour of driving, `100 · e^(−points/h ÷ 40)`)
and have no list of deductions. Marking one of their alerts as wrong is saved but does not change it.
