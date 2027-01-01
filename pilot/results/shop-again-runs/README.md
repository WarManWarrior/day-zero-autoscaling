# Shop: practice runs after the change of 1 January 2027

**Application:** the 12-service e-commerce shop (`shop/`), first launch, up to 600 users, Azure traffic patterns 16 and 17. **Practice runs, not results.** The [plan and pass mark](../../../docs/PRACTICE_AGAIN.md) were written before anything ran. They test the method as [changed that day](../../../docs/STRESS_AND_CLUMPS.md).

**Outcome: the pass mark is met.**

![Poor service and CPU in every practice run](practice.png)

| Autoscaler | Poor service, pattern 16 (s) | Pattern 17 (s) | Mean (s) | Mean CPU (core-seconds) |
| --- | --- | --- | --- | --- |
| Ours, seeded forecast | 10, 10 | 0, 0 | 5 | 3,335 |
| Prophet at 50% | 55, 70 | 75, 60 | 65 | 3,716 |
| Kubernetes by request rate at 85% | 50, 85 | 50, 60 | 61 | 3,192 |

| Pass mark: at least 30% and 10 s less poor service, at most 10% more CPU | Poor service | CPU | |
| --- | --- | --- | --- |
| Against Prophet | 60 s less (92%) | -10.2% | met |
| Against Kubernetes by request rate | 56 s less (92%) | +4.5% | met |

**Slow sign-ins,** which the change was for, in seconds of poor service for each run:

| | Pattern 16 | Pattern 17 |
| --- | --- | --- |
| Ours | 5, 0 | 0, 0 |
| Prophet | 35, 25 | 50, 30 |
| Kubernetes by request rate | 40, 50 | 25, 30 |

## What happened
![Pods and poor service over time](over-time.png)

- **Ours had extra pods sooner.** In the big rush its first was ready at second 354 on pattern 16 and 251 or 252 on pattern 17. Kubernetes had its first at 368 and 273, Prophet at 374 to 379 and 267 to 274. By then most of the others' poor service had begun.
- **The borrowed CPU top-up covered the time until then.** In the big rush the running sign-in, photos and reports pods went up to twice their usual CPU.
- **Few requests were slow.** Ours had 8 and 6 on pattern 16 and none on pattern 17. The others had between 1,427 and 2,511 in every run. Ours failed 3 requests in all four runs together, the others 55 to 216 in each run.
- **What was left:** four stretches of 5 s, all on pattern 16. Three were photos or reports and one was sign-ins. These are heavy, rare requests, so two slow ones are enough to make a stretch count as poor.
- **CPU was the open risk, and stayed inside the limit.** Against Kubernetes by request rate ours used 6.5% more on pattern 16 and 2.3% more on pattern 17. The simulation had given 14%.

## What it doesn't show
- **How much is ours and how much is borrowed.** Kubernetes with the CPU top-up wasn't run, and neither was ours without it. Every service launched with one pod, as with plain Kubernetes, so launch pods played no part. The judged runs include both versions.
- **That the change caused the good score.** The old method wasn't run on these patterns.
- **That it always does this well.** Two patterns, two runs each, one laptop. On patterns 6 and 7 the earlier method had 15 to 35 s.
- **What happens when the estimate is wrong.** Our method was told to expect 600 users, and 600 came. The other two get no such number.
- **Entirely unseen traffic.** Both shapes were among the 70 in the simulated test of 1 January. No setting was chosen on them.

## Checks
- All 12 runs were valid the first time. None of the 973 changes of CPU failed, and no planned request was dropped.
- Poor service was recalculated from the load generator's raw counts with separate code, and all 12 agree. CPU recalculated the same way differs by less than 0.2%.
- The new record of Kubernetes' autoscalers showed all 12 working throughout its four runs. It starts with the load, so it doesn't cover the idle minute before. From now on, a Kubernetes run in which they don't all work for over a minute is invalid.
- Other programs on the laptop went above 4% of the CPU only in single 10-second samples (up to 4.8%), in 8 of the 12 runs.

Raw data: `shop/study/trials/again-1` and `again-2`, all at commit `c0cf1b4`. Graphs: `beside()` in `shop/study/tune_plot.py`.
