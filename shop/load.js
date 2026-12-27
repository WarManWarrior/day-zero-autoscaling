// Shoppers. Two ways to send the same actions:
//   k6 run -e USERS=600 -e RAMP=5m -e HOLD=10m load.js   users who wait for each reply, then 1-5 s, as in the base paper
//   k6 run -e RATE=200  -e RAMP=5m -e HOLD=10m load.js   a fixed arrival rate, which doesn't slow down when the shop does
// MIX=mixed (default), cheap or heavy. SEED repeats the same choices. URL is the shop's address.
import http from 'k6/http';
import exec from 'k6/execution';
import { check, sleep } from 'k6';

const url = __ENV.URL || 'http://localhost:30080', seed = Number(__ENV.SEED || 1);
const users = Number(__ENV.USERS || 600), rate = Number(__ENV.RATE || 0);
const ramp = __ENV.RAMP || '5m', hold = __ENV.HOLD || '10m';

// How often each action is chosen. Shares are our own choice, not measured from a real shop.
// One simulated user stands for a stream of visitors: 300 requests in 15 minutes is more than one person makes.
const MIXES = {
  mixed: { home: 6, shelf: 10, currency: 2, product: 40, search: 14, add: 9, cart: 10, checkout: 4, login: 2, photo: 1, report: 0.3 },
  cheap: { home: 20, shelf: 30, currency: 5, add: 20, cart: 25 },
  heavy: { product: 40, search: 25, checkout: 15, login: 10, photo: 7, report: 3 },
};
const mix = Object.entries(MIXES[__ENV.MIX || 'mixed']);
const totalShare = mix.reduce((sum, [, share]) => sum + share, 0);
const QUERIES = ['copper kettle', 'oak desk lamp', 'tent for travel', 'navy rucksack', 'garden lantern', 'steel flask gifts'];
const SHELVES = ['Kitchen', 'Garden', 'Desk', 'Outdoors'];

export const options = {
  discardResponseBodies: true,
  scenarios: { shoppers: rate
    ? { executor: 'ramping-arrival-rate', startRate: 0, timeUnit: '1s', preAllocatedVUs: Math.max(100, rate * 5), maxVUs: Math.max(200, rate * 20),
        stages: [{ duration: ramp, target: rate }, { duration: hold, target: rate }] }
    : { executor: 'ramping-vus', startVUs: 0, stages: [{ duration: ramp, target: users }, { duration: hold, target: users }] } },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
  thresholds: Object.fromEntries([['dropped_iterations', ['count==0']],
    // Always true: they make k6 report each action on its own.
    ...mix.flatMap(([name]) => [[`http_req_duration{action:${name}}`, ['max>=0']], [`http_req_failed{action:${name}}`, ['rate>=0']]])]),
};

function rand(a) { // mulberry32, as in the pilot: the same seed and place in the run give the same number
  a = (a + 0x6d2b79f5) | 0;
  let t = Math.imul(a ^ (a >>> 15), 1 | a);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

export default function () {
  // Users repeat by user and turn; a fixed rate repeats by position in the whole run.
  const place = rate ? exec.scenario.iterationInTest : exec.vu.idInTest * 100003 + exec.vu.iterationInScenario;
  const pick = (n) => rand(seed * 15485863 + place * 7 + n);
  let left = pick(0) * totalShare, i = 0;
  while (i < mix.length - 1 && left >= mix[i][1]) { left -= mix[i][1]; i += 1; }
  const action = mix[i][0];
  const shopper = `s${rate ? Math.floor(pick(1) * users) : exec.vu.idInTest}`;
  const product = `P${String(Math.floor(pick(2) * 2000)).padStart(4, '0')}`;
  const ask = { cookies: { shopper, currency: 'EUR' }, tags: { action, name: action }, timeout: '20s', redirects: 0 };
  const get = (path) => http.get(url + path, ask);
  const post = (path, form) => http.post(url + path, form, ask);
  const DO = {
    home: () => get('/'),
    shelf: () => get(`/?shelf=${SHELVES[Math.floor(pick(3) * 4)]}`),
    currency: () => post('/currency', { to: 'EUR' }),
    product: () => get(`/product?id=${product}`),
    search: () => get(`/search?q=${encodeURIComponent(QUERIES[Math.floor(pick(3) * QUERIES.length)])}`),
    add: () => post('/cart/add', { product, quantity: '1' }),
    cart: () => get('/cart'),
    checkout: () => { post('/cart/add', { product, quantity: '1' }); return post('/checkout', {}); }, // never an empty cart
    login: () => post('/login', { password: 'demo-password' }),
    photo: () => post('/photo', { photo: String(Math.floor(pick(3) * 4)) }),
    report: () => get(`/report?quarter=${1 + Math.floor(pick(3) * 4)}`),
  };
  check(DO[action](), { answered: (r) => r.status === 200 || r.status === 303 });
  if (!rate) sleep(1 + 4 * pick(4));
}

export function handleSummary(data) {
  const show = (m, k) => (m && m.values[k] !== undefined ? m.values[k] : 0);
  let text = 'action     p50 ms   p95 ms   failed\n';
  for (const [name] of mix) {
    const time = data.metrics[`http_req_duration{action:${name}}`], bad = data.metrics[`http_req_failed{action:${name}}`];
    text += `${name.padEnd(9)} ${show(time, 'med').toFixed(0).padStart(7)} ${show(time, 'p(95)').toFixed(0).padStart(8)} ${(100 * show(bad, 'rate')).toFixed(1).padStart(7)}%\n`;
  }
  text += `requests ${show(data.metrics.http_reqs, 'count')}, ${show(data.metrics.http_reqs, 'rate').toFixed(1)}/s; dropped ${show(data.metrics.dropped_iterations, 'count')}\n`;
  return { stdout: text, [`${__ENV.OUT || '.'}/k6-summary.json`]: JSON.stringify(data) };
}
