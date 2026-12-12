# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from datetime import date
import json
import re

from genlayer import *


READINGS = 240
LIMIT_MM = 100_000
HEIGHT = re.compile(r"(-?)([0-9]{1,3})(?:\.([0-9]{1,3}))?")
BASE = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"


def _source(station: str, day: str) -> str:
    stamp = day.replace("-", "")
    return (f"{BASE}?begin_date={stamp}&end_date={stamp}&station={station}"
            "&product=water_level&datum=MLLW&time_zone=gmt&units=metric&format=json&application=TidePacking")


def _timestamp(day: str, index: int) -> str:
    return f"{day} {index // 10:02d}:{index % 10 * 6:02d}"


def _millimetres(value: str) -> int:
    match = HEIGHT.fullmatch(value)
    if not match:
        raise ValueError("Non-millimetre reading")
    magnitude = int(match[2]) * 1000 + int((match[3] or "").ljust(3, "0"))
    if magnitude > LIMIT_MM:
        raise ValueError("Out-of-range reading")
    return -magnitude if match[1] else magnitude


def _evidence(station: str, day: str, span: int, gap: int) -> dict:
    url = _source(station, day)
    response = gl.nondet.web.get(url)
    if response.status != 200:
        raise gl.vm.UserError("NOAA source unavailable")
    try:
        if len(response.body) > 100_000:
            raise ValueError("Oversize response")
        data = json.loads(response.body.decode("utf-8"))
        rows = data["data"]
        if data["metadata"]["id"] != station or not isinstance(rows, list) or len(rows) != READINGS:
            raise ValueError("Wrong station or day length")
        samples = []
        for index, row in enumerate(rows):
            if row["t"] != _timestamp(day, index) or row["q"] != "v" or row["f"] != "0,0,0,0":
                raise ValueError("Unverified, flagged or misplaced reading")
            samples.append(_millimetres(row["v"]))
    except (KeyError, IndexError, TypeError, ValueError):
        raise gl.vm.UserError("Expected a complete, unflagged verified NOAA day")
    return {"id": f"{station}:{day}:{span}:{gap}", "station": station, "day": day,
            "span": span, "gap": gap, "source": url, "datum": "MLLW", "samples_mm": samples}


def _peaks(samples: list[int], span: int) -> list[int]:
    return [max(samples[start:start + span]) for start in range(len(samples) - span + 1)]


def _minimum_levels(peaks: list[int], stride: int) -> list[int]:
    total = len(peaks)
    maximum = 1 + (total - 1) // stride
    empty = -LIMIT_MM - 1
    impossible = LIMIT_MM + 1
    # Row i represents schedules whose first start is i or later.
    rows = [[empty] + [impossible] * maximum for _ in range(total + 1)]
    for start in range(total - 1, -1, -1):
        after = rows[min(start + stride, total)]
        skipped = rows[start + 1]
        rows[start] = [empty] + [min(skipped[k], max(peaks[start], after[k - 1]))
                                for k in range(1, maximum + 1)]
    return rows[0][1:]


def _starts(peaks: list[int], stride: int, level: int) -> list[int]:
    starts = []
    next_start = 0
    for index, peak in enumerate(peaks):
        if index >= next_start and peak <= level:
            starts.append(index)
            next_start = index + stride
    return starts


def _verify_levels(levels, peaks: list[int], stride: int) -> bool:
    maximum = 1 + (len(peaks) - 1) // stride
    if not isinstance(levels, list) or len(levels) != maximum:
        return False
    capacities = {}
    for count, level in enumerate(levels, 1):
        if type(level) is not int or not -LIMIT_MM <= level <= LIMIT_MM:
            return False
        for bound in (level - 1, level):
            if bound not in capacities:
                capacities[bound] = len(_starts(peaks, stride, bound))
        if not capacities[level - 1] < count <= capacities[level]:
            return False
    return True


class TidePacking(gl.Contract):
    audits: TreeMap[str, str]

    def __init__(self):
        pass

    @gl.public.write
    def publish(self, station: str, day: str, span: u16, gap: u16) -> dict:
        if not re.fullmatch(r"[0-9]{7}", station) or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", day):
            raise gl.vm.UserError("Expected a NOAA station ID and UTC date from 2000 to 2099")
        try:
            date.fromisoformat(day)
        except ValueError:
            raise gl.vm.UserError("Invalid Gregorian date")
        width, idle = int(span), int(gap)
        if not 2 <= width <= 40 or not 0 <= idle <= 40:
            raise gl.vm.UserError("Expected span 2 to 40 and gap 0 to 40 ticks")
        key = f"{station}:{day}:{width}:{idle}"
        if key in self.audits:
            return json.loads(self.audits[key])

        def leader():
            result = _evidence(station, day, width, idle)
            result["levels_mm"] = _minimum_levels(_peaks(result["samples_mm"], width), width + idle)
            return json.dumps(result)

        def validator(outcome):
            if not isinstance(outcome, gl.vm.Return) or not isinstance(outcome.calldata, str):
                return False
            try:
                observed = _evidence(station, day, width, idle)
                claimed = json.loads(outcome.calldata)
            except (ValueError, gl.vm.UserError):
                return False
            if not isinstance(claimed, dict):
                return False
            levels = claimed.pop("levels_mm", None)
            if json.dumps(observed, sort_keys=True) != json.dumps(claimed, sort_keys=True):
                return False
            return _verify_levels(levels, _peaks(observed["samples_mm"], width), width + idle)

        result = gl.vm.run_nondet_unsafe(leader, validator)
        self.audits[key] = result
        return json.loads(result)

    @gl.public.view
    def get_audit(self, key: str) -> dict | None:
        return json.loads(self.audits[key]) if key in self.audits else None

    @gl.public.view
    def schedule(self, key: str, count: u16) -> dict | None:
        audit = self.get_audit(key)
        wanted = int(count)
        if audit is None or not 1 <= wanted <= len(audit["levels_mm"]):
            return None
        value = audit["levels_mm"][wanted - 1]
        peaks = _peaks(audit["samples_mm"], audit["span"])
        stride = audit["span"] + audit["gap"]
        earliest = _starts(peaks, stride, value)[:wanted]
        latest = [len(peaks) - 1 - start for start in _starts(peaks[::-1], stride, value)[:wanted]]
        return {"ceiling_mm": value, "capacity_below": len(_starts(peaks, stride, value - 1)),
                "earliest": earliest, "latest": latest[::-1]}
