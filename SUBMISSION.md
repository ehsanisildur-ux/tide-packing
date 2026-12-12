# TidePacking

**Category** · Intelligent Contracts

TidePacking turns a verified NOAA station day into a reusable frontier for retrospective sampling audits. For every possible count of equal-length windows with a fixed recovery gap, the frontier gives the smallest measured water-level ceiling that permits that count. Callers can read the earliest and latest schedules at the optimum and inspect how many windows fit just below it.

The leader and validators independently fetch the complete six-minute series and check the station, UTC timestamps, quality flags and integer millimetre values. The leader computes the frontier with min-max dynamic programming. Validators independently check each ceiling with greedy interval scheduling, requiring enough capacity at the claimed level and insufficient capacity one millimetre lower. The check covers every reading and every frontier entry.

The finalized Boston audit contains 24 frontier entries. Six windows fit at 537 mm MLLW, while 536 mm allows only five. Both the earliest and latest six-window schedules were checked against the live contract.

[Source and method](README.md) · [StudioNet contract](https://explorer-studio.genlayer.com/address/0x413a16Cc7D01Fff94ff27cf3dE1EeE8cC03a6Ad4) · [Finalized publication](https://explorer-studio.genlayer.com/tx/0xcc4439b7462199c4d25d047cdab11a9cab7d197ba00a70b697f85c6a974dd6e4) · [Proof journal](proofs/studionet.json)
