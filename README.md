# TidePacking

**Find the minimum water-level ceiling for a set of separated observation windows.**

[![GenVM checks](https://github.com/ehsanisildur-ux/tide-packing/actions/workflows/checks.yml/badge.svg)](https://github.com/ehsanisildur-ux/tide-packing/actions/workflows/checks.yml)

[Contract](contracts/tide_packing.py) · [Tests](tests/direct) · [Submission](SUBMISSION.md)

[StudioNet contract](https://explorer-studio.genlayer.com/address/0x413a16Cc7D01Fff94ff27cf3dE1EeE8cC03a6Ad4) · [Finalized proof](proofs/studionet.json) · [Hosted deployment](https://github.com/ehsanisildur-ux/tide-packing/actions/runs/49019584813)

TidePacking publishes a capacity frontier for a historical NOAA station day. For each possible number of equal-length windows with a specified recovery gap, the frontier gives the lowest ceiling that fits that many windows. A research team can audit a sampling protocol against the whole day and reuse the same frontier when its target count changes.

```mermaid
flowchart LR
    S[NOAA verified six-minute water levels] --> L[Leader normalizes observations]
    S --> V[Validators independently normalize observations]
    L --> D[Min-max dynamic programming]
    D --> M{Same evidence and every ceiling proven minimal}
    V --> G[Check capacity at each claimed level and one millimetre below]
    G --> M
    M --> R[Publish the frontier and serve schedule witnesses]
```

## Evidence and equivalence

Each node fetches the same station and UTC day from the fixed NOAA CO-OPS endpoint. The contract requires all 240 ordered six-minute readings with verified quality and zeros in all four flags. It normalizes the values to signed integer millimetres above Mean Lower Low Water (MLLW). Any missing or flagged reading prevents publication. All normalized measurements are retained and compared. [NOAA Data API](https://api.tidesandcurrents.noaa.gov/api/prod/) · [NOAA response and quality flags](https://api.tidesandcurrents.noaa.gov/api/dev/responseHelp.html)

The leader computes the minimum possible peak for each count with a suffix dynamic program. At each sample index it can skip that start or choose it and continue after the occupied window and recovery gap. The recurrence minimizes the maximum of the chosen window’s peak and the optimum for the remaining windows.

Validators check the normalized evidence and use a different algorithm. For a proposed ceiling, greedily taking the earliest available window maximizes capacity. Its equal length and fixed gap mean it releases the next start no later than any other first choice. For entry `k`, a validator must fit `k` windows at the proposed ceiling and find capacity below `k` one millimetre lower. This proves feasibility and minimality across integer ceilings. The validator also checks that the frontier includes every possible count. [GenLayer equivalence](https://docs.genlayer.com/developers/intelligent-contracts/equivalence-principle)

| Method | Result |
| --- | --- |
| `publish(station, day, span, gap)` | Publish or return the immutable audit for `station:day:span:gap`. Span is 2–40 six-minute ticks and gap is 0–40 ticks. |
| `get_audit(id)` | Read all normalized measurements and the frontier. Element `k-1` is the minimum ceiling for `k` windows. |
| `schedule(id, count)` | Read lexicographically earliest and latest start lists at the optimum, plus maximum capacity one millimetre lower. Returns `null` outside the frontier. |

A start at index `i` uses samples `i` through `i + span - 1`. The next start is at least `i + span + gap`. Index zero is midnight UTC. These are retrospective bounds on archived measurements at sample times. Levels between samples and operational decisions are outside the model.

## StudioNet demonstration

The demo uses Boston station `8443970` on March 1, 2024, with six samples per window and four unused sample ticks between windows. The independent verifier uses prefix scheduling to rebuild the frontier from NOAA, then checks the receipts and live queries.

| Required windows | Minimum ceiling (mm MLLW) | Capacity one mm lower |
| ---: | ---: | ---: |
| 1 | 149 | 0 |
| 6 | 537 | 5 |
| 12 | 1,373 | 11 |
| 24 | 2,625 | 23 |

| Finalized StudioNet transaction | Agree votes |
| --- | ---: |
| [Deploy](https://explorer-studio.genlayer.com/tx/0x9d938536d0b064b8c86efa6af3cfd259a3bf47850a1d8fc3ac7f9b948c7bb1f2) | 3/5 |
| [Publish Boston audit](https://explorer-studio.genlayer.com/tx/0xcc4439b7462199c4d25d047cdab11a9cab7d197ba00a70b697f85c6a974dd6e4) | 3/5 |

## Reproduce

```sh
python -m pip install -r requirements-dev.txt
genvm-lint download --version v0.2.16
genvm-lint check contracts/tide_packing.py
python -m pytest tests/direct -q
npm ci
npm run preflight
npm run verify
```

`npm run verify` performs read-only checks of the exact deployed source, finality, votes, all measurements and frontier values, and four schedule queries. [GenVM lint and eight tests](https://github.com/ehsanisildur-ux/tide-packing/actions/runs/49019351748)
