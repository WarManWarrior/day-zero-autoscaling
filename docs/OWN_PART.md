# Two more tests, without the borrowed CPU boost

**Written on 2 January 2027, before any of these runs, and changed the same day.** The first version put the shop on small pods to see whether our method beats Kubernetes when both get the boost. Then a [method without the boost](NEW_IDEAS.md) passed its simulated test, so the question is now a better one. No run had taken place. The first version is in this file's history (pull request 35). Nothing runs on the laptop until the owner gives a start time.

1. **Is our method better than today's autoscalers without any borrowed boost, also when nobody knows how many users will come?** Test A, on the shop.
2. **Is that so on an application we didn't build, and is the forecast what does it?** Test B, on Train Ticket.

The method is `on_time` in [scaler.py](../shop/study/scaler.py), setting 1.2, as in the simulated test.

## Test A: the shop
**Application:** the 12-service shop exactly as in the [judged runs](JUDGED_SHOP.md): 600 users, half-processor pods, at most 8 per service.

| Autoscaler | Told how many users to expect | Role |
| --- | --- | --- |
| Ours, `on_time` | yes, the right number | judged |
| Ours, `on_time_blind` | no | judged by the same rule, on its own |
| Kubernetes by request rate, Kubernetes by CPU, Prophet | no | competitors |
| Kubernetes by request rate with our CPU boost | no | reported, as always. It had 5 s in the judged runs, so ours will probably not beat it |

**First, a practice session of about 2 hours 45 minutes** on patterns 16 and 17, used before: 12 runs, never results. `python3 tune.py run --on-time` runs them and says whether to go on.
- Ours at 1.0 and 1.2. Kubernetes by request rate at 50% and 65%, by CPU at 40%, Prophet at 40%. Those are emptier pods than in the judged runs, because ours now spends more CPU than it did and the others must be allowed to as well. They are compared with their earlier practice runs on the same patterns.
- Each competitor goes on with the setting that has the least poor service among those with at most our CPU. If all its settings spend more, with its cheapest.
- **We go on only if** ours at one setting has at least 30% and 10 s less poor service than every competitor chosen that way, with at most 10% more CPU than it. If both do, 1.2. Otherwise the method goes back to the drawing board and test A isn't run.

**Judged:** six autoscalers, five new patterns, three times each: **90 runs, about 18.5 hours.** Order, repeats, invalid runs and scoring as in [JUDGED_SHOP.md](JUDGED_SHOP.md).

**The rule,** unchanged: against the best competitor at least 30% and 10 s less poor service, at most 10% more CPU, and less poor service on every pattern (one on which neither is ever poor counts for nobody; at least 3 must be won).

**What may be said afterwards:**
- Ours passes: "on this shop our method does better than today's autoscalers, without more CPU for running pods, when the number of users is known". If the blind one passes too: "and when it isn't".
- Ours fails: the claim stays as it is now, with the boost, and [NEW_IDEAS.md](NEW_IDEAS.md) stays a simulation.
- Nothing about the forecast. On the shop it is worth about 4 s in simulation, and repeats differ by more than that.

Half and twice the number of users are tested in simulation only.

## Test B: Train Ticket
**Application:** Train Ticket, which others built, without its food, parcel and notification services (not needed to log in, search, book). **300 users at the busiest moment**, with a mix for the opening of ticket sales: search 40%, log in 13%, orders 12%, book 10%, the rest light. The mix is our own guess; no real one is public. Its pods take about 27 s to start, twice as long as the shop's.

**What the simulation expects**, on 35 launches used before, with the [measured costs](SECOND_APP.md): ours 16 s of poor service, the better Kubernetes 85 s at the same CPU, ours without its forecast 48 s. Ours needs at most 8 pods more than one of each, Kubernetes by CPU at 50% 13. The queueing formula doesn't help here either: more spare room alone gives 4 to 6 s.

| Autoscaler | Role |
| --- | --- |
| Ours, `on_time` | judged |
| Ours without its forecast, `on_time_now`, setting 1.5, which spends the same CPU in simulation | shows what the forecast is worth |
| Kubernetes by request rate, Kubernetes by CPU, Prophet | competitors |

**First, in a laptop session of its own:**
1. Check that log-in, search and booking work without those three services, and that 13 extra pods fit with 0.5 GB to spare. If not, test B needs a bigger machine, and we stop.
2. Measure the costs again with full pods: today's come from a cloud machine and pods that weren't full.
3. Tune the three competitors on patterns 16 and 17 with the [trials' rule](TRIALS.md).

**Judged:** five autoscalers, five new patterns, three times each: 75 runs. The time per run is measured first, since every run needs a fresh database. This part of the plan is completed with those numbers before its first judged run. Two questions, one rule, the same as in test A:
- **B1, the verdict:** ours against the best competitor.
- **B2, the forecast:** ours against ours without it. Only if this passes may the paper say that the forecast helps on a cluster.

## Traffic
Ten patterns nothing has used. The [2019 trace's rule](JUDGED_SHOP.md#traffic) put 340 new apps in order of their calls. Places 1 to 5 were judged, 6 to 75 and 86 to 155 were used in simulation. Places 76 to 80 become patterns 18 to 22 for test A, and 81 to 85 become patterns 23 to 27 for test B, whatever they look like. They are made after this plan is committed. Nobody runs or simulates anything on them before the judged runs. They come from quieter apps, so their shapes are coarser.

## Order
1. The practice session of test A, about 2 hours 45 minutes, then its judged runs, about 18.5 hours. Both wait for the owner.
2. Test B in the same two steps. Its program for the laptop still has to be written.

The [second round](SECOND_ROUND.md) (a costlier update) comes after these.

## Limits, known now
One laptop. The request mix in test A doesn't change during a launch, which makes the request weights look less useful than they may be. The simulator [flatters our method](NEW_IDEAS.md#why-the-cluster-may-say-something-else), so test A can well fail.
