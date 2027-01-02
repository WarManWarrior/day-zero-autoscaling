# What does our own part add? Plan for two more tests

**Written on 2 January 2027, before any of these runs.** Nothing runs on the laptop until the owner gives a start time.

The [judged runs on the shop](../pilot/results/judged-shop/README.md) passed, but Kubernetes with the same borrowed CPU top-up did as well as our method. On that shop one pod of each service was enough to launch with, so our preparation before launch had nothing to do. These tests ask:

1. **Where a launch needs more than one pod, does our method beat Kubernetes that has the same top-up?** (test A)
2. **Does the whole method also work on an application we didn't build?** (test B, Train Ticket)

## Why Train Ticket can't answer the first question on this laptop
We had suggested Train Ticket for both. Working it out from its [measured costs](SECOND_APP.md) changed that. Our method launches with about a fifth of the pods it expects at the busiest moment: 80% of the expected users, times the 25% it keeps free for a 27 s start. So a service needs more than about five pods at its busiest before it launches with two.

- With 600 users and the mix with more searches, no service of Train Ticket gets there. All of them launch with one pod, as on the shop.
- When ticket sales open and many people log in and book, the log-in service does, with 600 users or with half-size pods. The simulation then needs 18 extra pods in a typical run and up to 28. Each takes about 240 MB, and the laptop had [1.0 to 1.5 GB left](../pilot/results/train-ticket-check/README.md).

A machine with 32 GB could do it. Until there is one, test A uses the shop.

## What the simulation expects
`python3 simulation/own_part.py`, on 18 traffic shapes used before, with the applications' measured costs ([full output](../simulation/own-part.txt)). **Simulation, not evidence.** "Late" adds up the seconds in which a service's work waits too long. Kubernetes' setting is the one whose CPU is nearest to ours.

| Application | Launch pods | Ours, late (s) | Kubernetes with the top-up | The same, with our launch pods |
| --- | --- | --- | --- | --- |
| Shop as judged | 1 everywhere | 8 | 8 | 8 |
| **Shop with small pods for three light services**, starting as fast as now | storefront 2 | 27 | 44 | 31 |
| **The same, starting 1.5 times as slowly (the likely case)** | storefront 2 | 31 | 60 | 41 |
| The same, 3 times as slowly (a stress case) | storefront 3, recommendations 2 | 28 | 102 | 37 |
| Train Ticket, ticket sales open, 300 users | 1 everywhere | 12 | 16 | 16 |
| Train Ticket, the same with half-size pods that start twice as slowly (doesn't fit) | log-in 2 | 48 | 93 | 65 |

The first row agrees with the judged runs: level. In the likely case ours is late 48% less than Kubernetes with the top-up at the same CPU, and Kubernetes itself gains 32% from our launch pods. Our method on top of those pods comes out 23% better, less than the 30% we ask for. (A pod of this shop pauses 12 s on purpose when it starts, and only the rest takes longer on a small pod. Hence 1.5 times and not 5.)

**Two warnings from the same simulation.** Ours was less late than Kubernetes with the top-up on 16 of the 18 shapes, and level on one. The rule wants every one of five, so even a real advantage has perhaps a one in three chance of failing it. And the whole difference in launch pods is one extra storefront pod.

**This choice must be said with the result.** We chose the pod size after simulating the shop as it is, with all pods at 0.4 and 0.2 times their size, and with only the light ones at 0.2. We took the last because preparation matters there and heavy requests still fit in their pods. So the result will hold for this shop with small pods. The judged runs show the case in which one pod is enough.

## Test A: the shop with small pods
**Application:** the 12-service shop, unchanged, except that storefront, catalog and recommendations get 0.1 processor a pod instead of 0.5, and every service may have 20 pods instead of 8. A request there takes a few milliseconds of CPU, so a small pod can still answer within a second. Sign-ins, photos and reports keep their size, because one such request would take too long on a small pod.

| Autoscaler | Setting |
| --- | --- |
| Ours, `seeded` | 2.5, as judged. Not tuned again, which is to Kubernetes' advantage |
| **T:** Kubernetes by request rate with the top-up, starting with one pod | tuned below |
| **T + launch pods:** the same, never below the pods our method launches with | T's setting, whatever it is |
| Ours, starting with one pod until the first user comes | 2.5. Shows what the launch pods do inside our own method |

Kubernetes' top-up is sized from our measured request costs, as before. That favours Kubernetes, because those costs are measured before launch too. Only ours knows the number of expected users; "T + launch pods" gets what follows from it.

**How long spare pods are kept** differed in the judged runs: 20 s for ours, 60 s for the others. Here it is tuned for Kubernetes as well, so that it can't explain the outcome.

**Before the judged runs,** in one laptop session of about 4 hours:
1. Measure how long a small pod takes to start (median of five) and the three services' request costs on full pods, with the same programs as for the shop as it is. Every autoscaler gets these numbers.
2. **Go or no-go.** Test A goes on only if all three hold:
   - with the measured numbers, our method launches the storefront with at least two pods;
   - one run on pattern 16 with a fixed number of pods, twice what the busiest moment needs at the measured costs, has at most 15 s of poor service. Otherwise small pods make the shop slow by themselves;
   - with 20 pods each of storefront, catalog and recommendations, all become ready, none is killed, and Windows keeps at least 0.5 GB free.

   Only an invalid run is repeated. After a no-go, test A is over: no other pod size, service or threshold is tried without a new plan that says so. The margin is thin: storefront costs measured a third lower would already give one launch pod.
3. Tune T at 65%, 75% and 85%, each keeping spare pods for 20 s and for 60 s, on patterns 16 and 17: 12 runs. The [trials' rule](TRIALS.md) chooses, without its extra run beyond the ends of the range.

**Judged:** four autoscalers, five new patterns, three times each, in a shuffled order: **60 runs, about 12.5 hours.** Repeats, invalid runs, scoring and "no scores before the end" are as in [JUDGED_SHOP.md](JUDGED_SHOP.md).

**The rule,** the one the owner confirmed, for all three questions: the first named must have at least 30% and 10 s less poor service than the second, at most 10% more CPU than the second, and less poor service on every pattern (one on which neither is ever poor counts for nobody; at least 3 must be won).

| Question | Who against whom | Expected |
| --- | --- | --- |
| **A1, the verdict:** does our whole method do better than Kubernetes with the same top-up? | ours against T | more likely yes than no |
| **A2:** are our launch pods worth having, even for Kubernetes? | T + launch pods against T | close to the limit |
| **A3:** does our method add something beyond its launch pods? | ours against T + launch pods | not shown |

**What may be said afterwards, fixed now:**
- A1 passes: "where a launch needs several pods, our method does better than Kubernetes with the same top-up, on this shop". It doesn't say which part does it, because ours differs from T in its launch pods, forecast, learned costs and alarm for full pods.
- A2 passes too: the launch pods, worked out before launch and kept as the minimum, are worth having by themselves, and Kubernetes can use them.
- A3 passes too: our live part adds something as well.
- A1 passes and neither A2 nor A3 does: only the combination is shown.
- A1 fails: the claim stays as it is now. The whole method beats today's tools, and our part beyond the top-up isn't shown.

All three are reported, whatever they say, with every pattern and the spread between repeats.

## Test B: Train Ticket
**Application:** Train Ticket, which others built, without its food, parcel and notification services (not needed to log in, search, book). **300 users at the busiest moment**, with a mix for the opening of ticket sales: search 40%, log in 13%, orders 12%, book 10%, the rest light. The mix is our own guess; no real one is public.

**Question:** does the whole method meet the rule against the best of today's autoscalers (Kubernetes by request rate, Kubernetes by CPU, Prophet)? Kubernetes with the top-up runs too and is reported, but every service launches with one pod here, so we expect it to be close to ours again.

**First, in a laptop session of its own:**
1. Check that log-in, search and booking work without those services, and that 12 extra pods fit with 0.5 GB to spare. If not, test B needs a bigger machine, and we stop.
2. Measure the costs again with full pods: today's come from a cloud machine and pods that weren't full.
3. Tune the three competitors on patterns 16 and 17 with the trials' rule.

**Judged:** five autoscalers, five new patterns, three times each: 75 runs. The time per run is measured first, since every run needs a fresh database. This part of the plan is completed with those numbers before its first judged run. The rule above doesn't change.

## Traffic
Ten patterns nothing has used. The [2019 trace's rule](JUDGED_SHOP.md#traffic) put 340 new apps in order of their calls. Places 1 to 5 were judged and 6 to 75 were used in simulation. Places 76 to 80 become patterns 18 to 22 for test A, and 81 to 85 become patterns 23 to 27 for test B, whatever they look like. They are made after this plan is committed. Nobody runs or simulates anything on them before the judged runs. They come from quieter apps, so their shapes are coarser.

## Order
1. Test A's code, in the cloud: pod sizes as a setting, Kubernetes with the top-up but without launch pods, ours starting with one pod, the time Kubernetes keeps spare pods as a setting, and tests for each.
2. Laptop session 1, about 4 hours. Then the judged runs of test A, about 12.5 hours. Both wait for the owner.
3. Test B in the same two steps.

The [second round](SECOND_ROUND.md) (a costlier update) comes after these.

## Limits, known now
One laptop. The number of expected users is right in every run. The small pod size is our choice, made after simulating. An in-place CPU boost while a pod starts would shorten the start for everyone; it isn't used.
