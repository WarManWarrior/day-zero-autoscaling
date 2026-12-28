# First launch with real traffic patterns: design (28 December 2026)
**Status: asked for by the owner. Nothing has been run.** The owner still has to agree to the rule below and give a start time.

## Question
The pilot's method won at first launch with traffic we generated. Does it still win when the traffic follows real apps?

This is a separate test. It doesn't change the [pilot's verdict](RESULTS.md) or the [second round](SECOND_ROUND.md), whichever way it goes.

## What stays the same as the pilot
The small app, the five autoscalers, their tuned settings, the measured costs, the limits and the judge. `pilot/real_launch.py` stops if a
setting is no longer the pilot's. The autoscaler image has to be rebuilt because the code gained options for the second round. They are
off here, and a replay of the pilot's logs gives the same decisions.

## The traffic
**Source:** Microsoft's [Azure Functions Invocation Trace 2021](https://github.com/Azure/AzurePublicDataset/blob/master/AzureFunctionsInvocationTrace2021.md)
(CC-BY; cite Zhang et al., SOSP 2021): 1,980,951 calls to 119 apps over two weeks. Alibaba's trace gives scaled call rates in about
2 TB of files, so it wasn't used.

**Rule for choosing** (`pilot/traces.py`):
1. A new app is one first seen at least a day into the trace. There are 77.
2. Take the five with the most calls in their first 10 minutes.
3. Average the calls over 30 s, and scale the busiest 30 s to the pilot's peak of 1,339 requests/s.

| Pattern | Calls in its first 10 minutes | Scaled | Shape |
| --- | --- | --- | --- |
| 1 | 12,672 | 24 times | Climbs for 4 to 5 minutes, then stops after about 6.5 |
| 2 | 6,695 | 59 times | Jumps up and down several times |
| 3 | 4,848 | 107 times | Busy from the start, uneven |
| 4 | 3,951 | 125 times | Busy from the start, stops after about 7.5 minutes |
| 5 | 1,809 | 256 times | Climbs slowly for 8 minutes |

The shapes were seen while the rule was being written. No autoscaler had been run or simulated on them.

**600 users:** the base paper's users wait 1 to 5 s between requests, so 600 of them send about 200 requests/s. One pod of this app carries
388, so nothing would need to scale. Here the peak stands for 600 users sending about 2.2 requests/s each. The user count matches the
paper and the pace doesn't. Requests arrive at a fixed rate and don't wait for replies, because waiting users slow down when the app is full
and hide the shortage.

## Runs
Five autoscalers x five patterns = 25 runs, in an order drawn and committed before the first. About 14 minutes each, so with a noise check
before and after, about 6.5 hours. The noise runs must agree within 10% with the pilot's six, since the pilot's load tests are used
again to judge.

## Success rule (proposed)
The pilot's limits. Against whichever of HPA on CPU, HPA on request rate and Prophet has the lowest average time short:
1. at least 30% and at least 10 s less time short;
2. at most 10% more CPU;
3. less time short on every pattern, except that a pattern on which neither is ever short counts for nobody. Ours must win at least 3.

The exception is new. Patterns 1 and 5 climb slowly enough that a competitor may never be short, and nobody can beat zero.

Anything else is a fail. There are no extra runs for a near miss. The verdict is also given with capacities 5% lower and higher.

**What we expect:** a harder test than the pilot. Patterns 3 and 4 start busy, so every method begins short and the start-up time of a pod
sets the floor. Pattern 2's jumps may make our forecast ask for too many pods.

## What it can and can't show
- Real: the cluster, the requests, and the shape of the traffic over time.
- Ours: the app, the mix of requests, and the scale. Pattern 5 is scaled 256 times, so chance ups and downs in it are magnified too.
- Microsoft changed the timestamps and doesn't say by how much. An app first seen in the trace may have existed before it.
- It's one simple app. The 12-service shop comes after this, once the method can handle several services.

## The shop
The owner wants this test on the [shop](../shop/README.md) as well, where 600 users at the paper's own pace do need scaling. Before any judged
run there it needs: one autoscaler per service, steadier counting of rare heavy requests, demand worked out from the front door, the same
three competitors set up and tuned for every service, a way to judge 12 services, and costs and capacities measured on the
study's machine. The order of work is in [PLAN.md](PLAN.md).
