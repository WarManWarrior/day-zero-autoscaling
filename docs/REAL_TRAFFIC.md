# First launch with real traffic patterns: design (28 December 2026)
**Status: finished on 29 December. Our method failed the rule, on CPU: see the [results](../pilot/results/real-traffic-shop/README.md).** The rest of this page is the design as it stood before the runs. The test ran on the 12-service
[shop](../shop/README.md). The pilot's small app is the backup if the shop doesn't work on the study's machine.

## Question
The pilot's method won at first launch, on one small service and with traffic we generated. Does it still win on an online shop of 12
services, with 600 users who come and go the way they did in real apps?

This is a separate test of the first launch only. It doesn't change the [pilot's verdict](RESULTS.md) or the [second round](SECOND_ROUND.md),
whichever way it goes.

**These are early results.** No autoscaler's settings have been tuned for the shop. All of them come from the pilot. Our method got two additions,
listed below.

## The traffic
**Source:** Microsoft's [Azure Functions Invocation Trace 2021](https://github.com/Azure/AzurePublicDataset/blob/master/AzureFunctionsInvocationTrace2021.md)
(CC-BY; cite Zhang et al., SOSP 2021): 1,980,951 calls to 119 apps over two weeks. Alibaba's trace gives scaled call rates in about
2 TB of files, so it wasn't used.

**Rule for choosing** (`pilot/traces.py`):
1. A new app is one first seen at least a day into the trace. There are 77.
2. Take the five with the most calls in their first 10 minutes.
3. Average the calls over 30 s, and scale the busiest 30 s to the test's peak: 600 users on the shop.

| Pattern | Calls in its first 10 minutes | Scaled (small app) | Shape |
| --- | --- | --- | --- |
| 1 | 12,672 | 24 times | Climbs for 4 to 5 minutes, then stops after about 6.5 |
| 2 | 6,695 | 59 times | Jumps up and down several times |
| 3 | 4,848 | 107 times | Busy from the start, uneven |
| 4 | 3,951 | 125 times | Busy from the start, stops after about 7.5 minutes |
| 5 | 1,809 | 256 times | Climbs slowly for 8 minutes |

The shapes were seen while the rule was being written. No autoscaler had been run or simulated on them.

## The shop test
`shop/study/shop_study.py` does everything below.

**Users:** 600 at the busiest moment, as in the base paper. Each waits for the reply and then 1 to 5 s before the next request. The number of
users follows the Azure pattern. What they do is `shop/load.js`'s mix of 11 actions, which is our own choice.

**Autoscalers:** the pilot's five, one independent copy for each of the 12 services, each service between 1 and 8 pods.

| Autoscaler | Settings, all from the pilot | What it sees |
| --- | --- | --- |
| Ours | Fills pods to 75%, with the forecast, plus the check described below | How often each action is asked for at the front door, and what each action costs in this service |
| Ours without the forecast (reported, not counted) | Fills pods to 65% | The same |
| HPA on CPU | 80% of a pod's limit | This service's CPU |
| HPA on request rate (KEDA) | 75% of what a pod carries, 15 s average | Requests reaching this service |
| Prophet | 70% of a pod's limit, 15 s ahead | This service's CPU |

- **What is new in ours:** (1) demand is counted at the front door; (2) a rise in demand counts as growth only if it is also more than twice what
  chance would explain. A service that gets three sales reports in one 5 s reading and one in the next isn't growing. Without this check our method took such jumps for a
  trend and asked for the most report pods it could. The shop's README had listed both changes as needed before any judged run. Replayed on the
  pilot's logs, the check changes none of our 1,635 decisions there, because the pilot's app gets hundreds of requests a second.
- The check was added after minute-long cloud trials and before any run with 600 users. The competitors got no change, as their trials showed nothing broken.
- In the pilot, load tests gave what a pod carries. Here it is worked out from the measured costs: a pod's CPU limit divided by the average CPU per request.
- `shop/measure.py` measures the costs on the study's machine, one request at a time, before the runs. Start-up times come from restarting one service at a time.
- **Costs are then corrected for load**, because a request costs more in a full pod than alone. For the four services that need the most scaling (storefront,
  photos, reports, recommendations), one pod is loaded with more and more steady users while the others have plenty of pods. What a pod carries is the
  highest rate of requests it answered in any step. Its costs are multiplied so that this rate uses exactly the pod's CPU. The other
  eight never fill a pod and get their correction from one steady run. Ours, ours without the forecast and HPA on request rate all use the
  same corrected costs, so all three aim for a share of what a pod really carries, as in the pilot. The sweep is in `shop/study/trials/costs/`.
- **Why this was added:** in its first trial, HPA on request rate was given 109 requests/s as the storefront's target, from costs measured alone. That is about all
  that a full storefront pod carried, so it could never add a second one, and service was poor for 435 of 600 s. That was a fault in our set-up, not a result.
- **How the correction was settled:** three earlier versions were dropped. One overloaded the pod, one left it too idle, and one took the CPU per request of a pod that had
  already slowed down and gave no answer for reports. The last version was fixed after the sweep, after the trials of fixed pods, HPA on CPU and Prophet, and before any autoscaler
  ran on corrected costs. Ours had not run with 600 users at all. The arms whose costs changed get a new trial, and nothing changes after it.
- The storefront falls off sharply: one pod answered 109 requests/s at 78% busy and only 82 with 30 more users.
- Requested CPU and memory are set low so that all pods fit on one machine. The limits, which hold a pod to its CPU, stay as they are.

**Runs:** five autoscalers x five patterns = 25, each from a fresh copy of the shop, in an order drawn and committed before the first. About 15
minutes each. The trial runs before them are kept and never judged. A run is repeated only if a record is missing or an autoscaler stopped
working, never because of its result.

**Go or no-go, before the judged runs:** the shop with a fixed, generous number of pods must be poor for at most 60 of 600 s, and every autoscaler
must complete a trial. Otherwise the small app is used instead.
The fixed trial on the laptop was poor for 20 s. Its record ended 13 s early, because the load generator stops once a pattern has no users left.
That was fixed before any autoscaler's trial.

### Scoring
The pilot counted seconds with too few pods, from load tests of its one service. Twelve services that share one machine have no such simple
capacity, so this test counts what users feel:

- **Seconds of poor service:** the 10 minutes are cut into 5-second pieces by when requests were sent. Requests are of three
  kinds: light ones, sign-ins, and heavy ones (photos and sales reports). A piece is poor if, in any one kind, more than 5% of the requests and at
  least two of them failed or took over 1 s (over 5 s for the heavy ones, which take 0.8 to 2 s on an idle shop). A piece with no request at all while at least 20 users should be
  there is poor too, because all of them are stuck.
- **CPU set aside:** pods that exist, times their CPU limit, over all 12 services and 10 minutes.

Sign-ins, photos and reports are 3% of the requests and about half of the CPU work. A first version of this score counted all requests together,
so those services could have failed completely without the score noticing. It was changed after minute-long trials in the cloud, before any run
with 600 users.

The 95th-percentile reply time and the failed requests are reported as well.

### Success rule
The pilot's limits. Against whichever of HPA on CPU, HPA on request rate and Prophet has the lowest average of poor seconds:
1. at least 30% and at least 10 s less poor service;
2. at most 10% more CPU;
3. less poor service on every pattern, except that a pattern on which neither is ever poor counts for nobody. Ours must win at least 3.

Anything else is a fail, with no extra runs for a near miss. The rule and the scoring were fixed before any autoscaler ran on the shop at
600 users. Until then the code had only been tried in a small cloud cluster, with up to 250 users for about a minute, to find bugs.

**What we expect:** ours should scale sooner than the others. The risk is CPU: in the small trials it still set aside more than HPA did, mostly
for reports and photos.

### What it can and can't show
- Real: the cluster, the requests, 600 waiting users, and the rise and fall of their number.
- Ours: the shop, the mix of actions, and the scale of each pattern.
- One laptop runs everything. Up to 96 pods share 10 processors, so services can slow each other down in a way separate machines wouldn't.
- Waiting users send fewer requests when the shop is slow, so a bad stretch looks smaller than it would with a fixed arrival rate.
- Five patterns support a decision, not a general claim.
- Microsoft changed the timestamps and doesn't say by how much. An app first seen in the trace may have existed before it.

## Backup: the small app
`pilot/real_launch.py`. It is used only if the shop doesn't work.

**The same as the pilot:** The small app, the five autoscalers, their tuned settings, the measured costs, the limits and the judge. `pilot/real_launch.py` stops if a
setting is no longer the pilot's. The autoscaler image has to be rebuilt because the code gained options for the second round. They are
off here, and a replay of the pilot's logs gives the same decisions.

**The traffic** peaks at the pilot's 1,339 requests/s.
**600 users:** the base paper's users wait 1 to 5 s between requests, so 600 of them send about 200 requests/s. One pod of this app carries
388, so nothing would need to scale. Here the peak stands for 600 users sending about 2.2 requests/s each. The user count matches the
paper and the pace doesn't. Requests arrive at a fixed rate and don't wait for replies, because waiting users slow down when the app is full
and hide the shortage.

**Runs:** Five autoscalers x five patterns = 25 runs, in an order drawn and committed before the first. About 14 minutes each, so with a noise check
before and after, about 6.5 hours. The noise runs must agree within 10% with the pilot's six, since the pilot's load tests are used
again to judge.

### Success rule for the small app
The pilot's limits. Against whichever of HPA on CPU, HPA on request rate and Prophet has the lowest average time short:
1. at least 30% and at least 10 s less time short;
2. at most 10% more CPU;
3. less time short on every pattern, except that a pattern on which neither is ever short counts for nobody. Ours must win at least 3.

The exception is new. Patterns 1 and 5 climb slowly enough that a competitor may never be short, and nobody can beat zero.

Anything else is a fail. There are no extra runs for a near miss. The verdict is also given with capacities 5% lower and higher.

**What we expect:** a harder test than the pilot. Patterns 3 and 4 start busy, so every method begins short and the start-up time of a pod
sets the floor. Pattern 2's jumps may make our forecast ask for too many pods.

**Limits:** pattern 5 is scaled 256 times, so chance ups and downs in it are magnified too. It is one simple app.
