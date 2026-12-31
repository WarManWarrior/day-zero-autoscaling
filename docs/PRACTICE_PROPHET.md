# Practice beside Prophet: plan and pass mark

**Done, mark met:** [outcome](../pilot/results/shop-prophet-runs/README.md). The text below is the plan as it stood before the runs.

Application: the 12-service shop (`shop/`), first launch, up to 600 users. **Written on 31 December 2026 before any of these runs.** Practice, never results. The owner chose this step after the [last practice runs](../pilot/results/shop-practice-runs/README.md) missed their mark against Prophet, for which there were only two runs from another night.

`python3 tune.py run --beside-prophet`, from `shop/study`: 12 runs, about 2 hours 45 minutes. Three autoscalers on two traffic patterns, each twice, in a shuffled order fixed in the code.

| Autoscaler | Setting |
| --- | --- |
| Ours, `seeded` | unchanged: spare room of 2 times the average miss, plans for 80% of 600 users |
| Prophet | 50%, its best setting in the [tuning trials](TRIALS.md) |
| Kubernetes by request rate, `hpa_rate` | 85%, its best setting there |

**One input differs from the last session.** The slowdown figures were measured on the wrong basis for catalog, currency and cart and have been [corrected](../pilot/results/shop-practice-runs/README.md). Our method now gets the corrected ones. The method and its settings are the same.

**Traffic.** Patterns 8 and 9: the eighth and ninth new apps in the Azure trace by calls in their first ten minutes, following the same rule that gave patterns 1 to 7. Nothing was picked by its shape. Pattern 8 is one large rush in the first three minutes and then quiet. Pattern 9 is a series of sudden bursts with silence between them, and hard for everyone.
The simulation of 30 December used these two shapes among others, so they are new to the cluster but not unseen. The judged runs still need patterns that nothing has used. They must come from the apps ranked after these or from other times in the trace.

**Pass mark.** Averaged over its four runs, our method has at least 30% and 10 s less poor service than Prophet **and** than Kubernetes by request rate, with at most 10% more CPU than either.

**What follows, fixed now**
- **Met:** the method goes to the judged runs as it is.
- **Missed:** it doesn't. Slow sign-ins and whatever else these runs show are worked on first, followed by new practice runs.
- **Can't be told:** if the better competitor has under 15 s of poor service on average, a lead of 10 s is hardly possible. Then the mark still counts as missed, and the report says the patterns were too easy to separate the methods.

Each run and each pattern is reported, not only the average. A run is invalid by the [study's own checks](REAL_TRAFFIC.md), or if more than one in ten changes of CPU fails.
Four runs each can show a large difference and can't show a small one. Nothing is tuned on patterns 8 and 9 afterwards and then judged on them.
