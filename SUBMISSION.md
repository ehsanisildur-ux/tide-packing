# TidePacking

**Category** · Intelligent Contracts

TidePacking turns a verified NOAA station day into a reusable frontier for retrospective sampling audits. For every possible count of equal-length windows with a fixed recovery gap, the frontier gives the smallest measured water-level ceiling that permits that count. Callers can read the earliest and latest schedules at the optimum and inspect how many windows fit just below it.

The leader and validators independently fetch the complete six-minute series and check the station, UTC timestamps, quality flags and integer millimetre values. The leader computes the frontier with min-max dynamic programming. Validators independently check each ceiling with greedy interval scheduling, requiring enough capacity at the claimed level and insufficient capacity one millimetre lower. The check covers every reading and every frontier entry.

[Source, method and Boston demonstration](README.md)
