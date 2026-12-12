import assert from "node:assert/strict";
import { createHash } from "node:crypto";

const day = "2024-03-01";
const station = "8443970";
const span = 6;
const gap = 4;
const stride = span + gap;
const stamp = day.replaceAll("-", "");
const source = `https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?begin_date=${stamp}&end_date=${stamp}&station=${station}`
  + "&product=water_level&datum=MLLW&time_zone=gmt&units=metric&format=json&application=TidePacking";

export const sha = input => createHash("sha256").update(input).digest("hex");

export function canonical(value) {
  if (typeof value === "bigint") {
    assert(Number.isSafeInteger(Number(value)));
    return Number(value);
  }
  if (Array.isArray(value)) return value.map(canonical);
  if (value instanceof Map) return canonical(Object.fromEntries(value));
  if (value !== null && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort().map(key => [key, canonical(value[key])]));
  }
  return value;
}

async function getSamples() {
  const response = await fetch(source, { signal: AbortSignal.timeout(20000) });
  assert(response.ok, `NOAA HTTP ${response.status}`);
  const dataset = await response.json();
  assert.equal(dataset.metadata.id, station);
  assert.equal(dataset.data.length, 240);
  return dataset.data.map((row, i) => {
    const timestamp = new Date(Date.parse(`${day}T00:00:00Z`) + i * 360000).toISOString();
    assert.equal(row.t, timestamp.slice(0, 16).replace("T", " "));
    assert.equal(row.q, "v");
    assert.equal(row.f, "0,0,0,0");
    assert.match(row.v, /^-?\d{1,3}(?:\.\d{1,3})?$/);
    const mm = Math.round(Number(row.v) * 1000);
    assert(Math.abs(mm) <= 100000);
    return mm === 0 ? 0 : mm;
  });
}

function capacities(peaks, ceiling) {
  const capacity = Array(peaks.length + 1).fill(0);
  // In each prefix, either skip its final start or add it after a compatible prefix.
  for (let i = 1; i <= peaks.length; i++) {
    const take = peaks[i - 1] <= ceiling ? 1 + capacity[Math.max(0, i - stride)] : 0;
    capacity[i] = Math.max(capacity[i - 1], take);
  }
  return capacity;
}

function earliest(peaks, count, ceiling) {
  const result = [];
  for (let i = 0; i < peaks.length && result.length < count; i++) {
    if (peaks[i] <= ceiling && (result.length === 0 || i - result.at(-1) >= stride)) result.push(i);
  }
  assert.equal(result.length, count);
  return result;
}

export async function independentlyEvaluate() {
  const samples_mm = await getSamples();
  const peaks = Array.from({ length: samples_mm.length - span + 1 }, (_, i) => Math.max(...samples_mm.slice(i, i + span)));
  const levels_mm = [];
  for (const ceiling of [...new Set(peaks)].sort((a, b) => a - b)) {
    const capacity = capacities(peaks, ceiling).at(-1);
    while (levels_mm.length < capacity) levels_mm.push(ceiling);
  }
  const id = `${station}:${day}:${span}:${gap}`;
  const audit = canonical({ id, station, day, span, gap, source, datum: "MLLW", samples_mm, levels_mm });
  const schedules = [1, 6, 12, levels_mm.length].map(count => {
    const ceiling_mm = levels_mm[count - 1];
    const capacity_below = capacities(peaks, ceiling_mm - 1).at(-1);
    const latest = earliest([...peaks].reverse(), count, ceiling_mm).map(i => peaks.length - 1 - i).reverse();
    const schedule = canonical({ ceiling_mm, capacity_below, earliest: earliest(peaks, count, ceiling_mm), latest });
    return { count, schedule };
  });
  return { audit, schedules, steps: [{ label: "deploy" }, { label: "publish", method: "publish", args: [station, day, BigInt(span), BigInt(gap)], record: audit }] };
}
