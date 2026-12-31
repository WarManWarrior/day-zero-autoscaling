// Train Ticket's passengers, for k6. Each waits for a reply, then 1-5 s, as in shop/load.js.
//   k6 run -e USERS=100 -e RAMP=1m -e HOLD=3m load.js
//   k6 run -e PATTERN=pattern.json -e USERS=600 load.js     their number follows a real app's traffic (pilot/traces.py)
// SEED repeats the same choices. URL is the front door. Booking needs a log-in, so setup() logs in once for everybody.
import http from 'k6/http';
import exec from 'k6/execution';
import { check, sleep } from 'k6';
import { Counter } from 'k6/metrics';

const url = (__ENV.URL || 'http://localhost:30080') + '/api/v1', seed = Number(__ENV.SEED || 1), users = Number(__ENV.USERS || 100);
const shape = __ENV.PATTERN ? JSON.parse(open(__ENV.PATTERN)).knots : null, top = shape && Math.max(...shape.map((k) => k[1]));

// How often each action is chosen. Our own choice, not measured from a real booking site. Not yet fixed for any judged run.
// MIX=searches asks for more of the costly searches, so that more services have to scale.
const MIX = Object.entries({
  draft: { stations: 25, search: 14, search_other: 6, contacts: 15, insurance: 10, food: 5, orders: 20, login: 3, book: 2 },
  searches: { stations: 13, search: 32, search_other: 14, contacts: 10, insurance: 6, food: 5, orders: 15, login: 3, book: 2 },
}[__ENV.MIX || 'draft']);
const total = MIX.reduce((sum, [, share]) => sum + share, 0);

const SLOW = { book: 5000 }, BIN = 5, KIND = { login: 'login', book: 'heavy' }, KINDS = ['light', 'login', 'heavy']; // as in the shop: late after 1 s
const bins = shape ? Array.from({ length: shape[shape.length - 1][0] / BIN }, (_, i) => i) : [];
const sent = new Counter('sent'), poor = new Counter('poor');

export const options = {
  scenarios: { passengers: { executor: 'ramping-vus', startVUs: 0, gracefulRampDown: '25s', gracefulStop: '25s', stages: shape
    ? shape.slice(1).map((k) => ({ duration: '5s', target: Math.round((users * k[1]) / top) }))
    : [{ duration: __ENV.RAMP || '1m', target: users }, { duration: __ENV.HOLD || '3m', target: users }] } },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
  thresholds: Object.fromEntries([
    ...bins.flatMap((b) => KINDS.flatMap((k) => ['sent', 'poor'].map((n) => [`${n}{bin:${b},kind:${k}}`, ['count>=0']]))),
    ...MIX.flatMap(([name]) => [[`http_req_duration{action:${name}}`, ['max>=0']], [`http_req_failed{action:${name}}`, ['rate>=0']]])]),
};

function rand(a) { // mulberry32: the same seed and place give the same number
  a = (a + 0x6d2b79f5) | 0;
  let t = Math.imul(a ^ (a >>> 15), 1 | a);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

const json = { 'Content-Type': 'application/json' }, LOGIN = JSON.stringify({ username: 'fdse_microservice', password: '111111' }); // the demo's public default

export function setup() {
  const me = http.post(`${url}/users/login`, LOGIN, { headers: json }).json('data');
  const headers = { ...json, Authorization: `Bearer ${me.token}` };
  const contact = http.get(`${url}/contactservice/contacts/account/${me.userId}`, { headers }).json('data')[0].id;
  console.log(`START ${Date.now() / 1000}`);
  return { headers, id: me.userId, contact };
}

export default function (me) {
  const pick = (n) => rand(seed * 15485863 + (exec.vu.idInTest * 100003 + exec.vu.iterationInScenario) * 7 + n);
  let left = pick(0) * total, i = 0;
  while (i < MIX.length - 1 && left >= MIX[i][1]) { left -= MIX[i][1]; i += 1; }
  const action = MIX[i][0], ask = { headers: me.headers, tags: { action, name: action }, timeout: '20s' };
  const day = new Date(Date.now() + 864e5 * (2 + Math.floor(pick(3) * 20))).toISOString().slice(0, 10);
  const get = (path) => http.get(`${url}/${path}`, ask), post = (path, body) => http.post(`${url}/${path}`, JSON.stringify(body), ask);
  const search = (service, startPlace, endPlace) => post(`${service}/trips/left`, { startPlace, endPlace, departureTime: `${day} 00:00:00` });
  const DO = {
    stations: () => get('stationservice/stations'), contacts: () => get(`contactservice/contacts/account/${me.id}`),
    insurance: () => get('assuranceservice/assurances/types'), food: () => get(`foodservice/foods/${day}/shanghai/suzhou/D1345`),
    search: () => search('travelservice', 'shanghai', 'suzhou'), search_other: () => search('travel2service', 'nanjing', 'shanghai'),
    login: () => http.post(`${url}/users/login`, LOGIN, ask),
    // Each passenger lists the orders of an account of their own, so that the list doesn't grow with everybody's bookings.
    orders: () => post('orderservice/order/refresh', { loginId: `00000000-0000-4000-8000-${String(exec.vu.idInTest).padStart(12, '0')}`,
      enableStateQuery: false, enableTravelDateQuery: false, enableBoughtDateQuery: false }),
    book: () => post('preserveservice/preserve', { accountId: me.id, contactsId: me.contact, tripId: 'D1345', seatType: '2', date: day,
      from: 'shanghai', to: 'suzhou', assurance: '0', foodType: 0 }),
  };
  const bin = String(Math.floor((Date.now() - exec.scenario.startTime) / 1000 / BIN)), reply = DO[action]();
  const answered = check(reply, { answered: (r) => r.status === 200 && String(r.body).includes('"status":1') });
  if (shape) {
    const tags = { bin, kind: KIND[action] || 'light' };
    sent.add(1, tags);
    if (!answered || reply.timings.duration > (SLOW[action] || 1000)) poor.add(1, tags);
  }
  sleep(1 + 4 * pick(4));
}

export function handleSummary(data) {
  const show = (m, k) => (m && m.values[k] !== undefined ? m.values[k] : 0);
  let text = 'action        p50 ms   p95 ms   failed\n';
  for (const [name] of MIX) {
    const time = data.metrics[`http_req_duration{action:${name}}`], bad = data.metrics[`http_req_failed{action:${name}}`];
    text += `${name.padEnd(12)} ${show(time, 'med').toFixed(0).padStart(7)} ${show(time, 'p(95)').toFixed(0).padStart(8)} ${(100 * show(bad, 'rate')).toFixed(1).padStart(7)}%\n`;
  }
  text += `requests ${show(data.metrics.http_reqs, 'count')}, ${show(data.metrics.http_reqs, 'rate').toFixed(1)}/s; properly answered ${(100 * show(data.metrics.checks, 'rate')).toFixed(1)}%\n`;
  return { stdout: text, [`${__ENV.OUT || '.'}/k6-summary.json`]: JSON.stringify({ ...data, setup_data: undefined }) }; // without the log-in token
}
