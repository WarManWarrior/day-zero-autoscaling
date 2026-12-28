// k6 run --no-usage-report -e SITUATION=launch|release|history -e SEED=1 -e PEAK=<req/s> -e URL=http://... load.js
// Capacity tests: -e SITUATION=flat -e PEAK=<req/s>
// Real traffic: -e SITUATION=trace, with the shape in OUT/trace.json (from traces.py) and PEAK ignored
import http from 'k6/http';
import exec from 'k6/execution';

const seed = Number(__ENV.SEED || 1), peak = Number(__ENV.PEAK), sit = __ENV.SITUATION || 'launch';
const MIX = [['/health', 0.10], ['/pbkdf2', 0.25], ['/matrix', 0.35], ['/buffer', 0.30]];

function rand(a) { // mulberry32: same seed and index give the same number on every run
  a = (a + 0x6d2b79f5) | 0;
  let t = Math.imul(a ^ (a >>> 15), 1 | a);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}
const history = sit === 'release' ? 300 : 0;
const total = { flat: 120, history: 3600 }[sit] || history + 600; // "history" is an hour of v1 to train Prophet on
const ramp = 45 + 30 * rand(seed * 7919);
const knots = sit === 'trace' ? JSON.parse(open(`${__ENV.OUT || '.'}/trace.json`)).knots : []; // [second relative to t=0, requests/s]; the rate is linear between knots
for (let s = 0; sit !== 'trace' && s <= total; s += 5) {
  const wobble = sit === 'flat' ? 1 : 0.95 + 0.1 * rand(seed * 104729 + Math.floor(s / 10));
  const up = sit === 'launch' ? Math.min(1, s / ramp) : 1;
  knots.push([s - history, Math.round(peak * up * wobble)]);
}
export const options = {
  discardResponseBodies: true,
  scenarios: { open: {
    executor: 'ramping-arrival-rate', startRate: knots[0][1], timeUnit: '1s',
    preAllocatedVUs: 2000, maxVUs: 4000, // enough for every request to wait out HAProxy's 1 s queue limit
    stages: knots.slice(1).map((k) => ({ duration: '5s', target: k[1] })),
  } },
  thresholds: {
    dropped_iterations: ['count==0'], // any drop makes the run invalid
    // Always true: they make k6 report the measured minutes apart from the v1 minutes before a release.
    'http_req_duration{phase:measured}': ['max>=0'],
    'http_req_failed{phase:measured}': ['rate>=0'],
  },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
};
export function setup() { console.log(`START ${Date.now() / 1000 + history}`); } // when t=0 will fall
export default function () {
  let u = rand(seed * 15485863 + exec.scenario.iterationInTest), i = 0;
  while (i < 3 && u >= MIX[i][1]) { u -= MIX[i][1]; i += 1; }
  const phase = Date.now() - exec.scenario.startTime < history * 1000 ? 'before' : 'measured';
  http.get(__ENV.URL + MIX[i][0], { timeout: '5s', tags: { route: MIX[i][0], phase } });
}
export function handleSummary(data) {
  const dir = __ENV.OUT || '.';
  return { [`${dir}/knots.json`]: JSON.stringify(knots), [`${dir}/k6-summary.json`]: JSON.stringify(data) };
}
