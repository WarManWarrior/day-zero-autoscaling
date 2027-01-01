# Shop: practice runs beside Prophet, 31 December 2026

**Application:** the 12-service e-commerce shop (`shop/`), first launch, up to 600 users, Azure traffic patterns 8 and 9. **Practice runs, not results.** The [plan and pass mark](../../../docs/PRACTICE_PROPHET.md) were written before anything ran.

**Outcome: the pass mark is met.** Our method had no poor service in any of its four runs.

![Poor service and CPU in every practice run](practice.png)

| Autoscaler | Poor service, pattern 8 (s) | Pattern 9 (s) | Mean (s) | Mean CPU (core-seconds) |
| --- | --- | --- | --- | --- |
| Ours, seeded forecast | 0, 0 | 0, 0 | 0 | 3,211 |
| Prophet at 50% | 30, 45 | 40, 50 | 41 | 3,415 |
| Kubernetes by request rate at 85% | 30, 35 | 45, 35 | 36 | 3,016 |

| Pass mark: at least 30% and 10 s less poor service, at most 10% more CPU | Poor service | CPU | |
| --- | --- | --- | --- |
| Against Prophet | 41 s less | -6% | met |
| Against Kubernetes by request rate | 36 s less | +6% | met |

## What happened
![Pods and poor service over time](over-time.png)

- **Ours reacted sooner.** In the large rush on pattern 9 (second 405 to 435) its first extra pod was ready at second 429 in both runs. Kubernetes had its first at 439 and 444, and Prophet at 450 both times, when much of the damage was done.
- **The CPU top-up helped to cover the gap.** At second 425, before the extra pods were ready, the running storefront pod had about 1.6 times its usual CPU and the running photos pod about 1.8 times.
- **CPU depends on the pattern.** On pattern 8 ours used 16% less than Prophet and 3% more than Kubernetes. On pattern 9 it used 7% and 10% more, right at the limit. The mark is about the average, so it is met, but a judged run with many bursts could miss the limit.
- **Zero poor service isn't zero slow requests.** A stretch of 5 s counts as poor when more than 5% and at least two requests of one kind fail or are slow. Two of our runs, both on pattern 8, had 57 and 2 slow requests of about 31,000, and none failed. The slowest request of our four runs took 4.2 s.

## What it doesn't show
- **How much is ours and how much is borrowed.** Kubernetes with the CPU top-up wasn't run, and neither was ours without it. Our launch pods played no part: they are one for every service here, as with plain Kubernetes. On patterns 6 and 7 it was [about level with our method](../shop-practice-runs/README.md), and here the top-up was at work in every rush. The judged runs include both.
- **That the method always does this well.** On patterns 6 and 7 it had 15 to 35 s of poor service. These are two patterns, two runs each, on one laptop.
- **What happens when the estimate is wrong.** Our method was told to expect 600 users, and 600 came. The other two get no such number.
- **Entirely unseen traffic.** Both shapes had been used in the simulation of 30 December, as the plan says.

## Checks
- All 12 runs were valid the first time. None of the 713 changes of CPU failed, and no planned request was dropped.
- The scores were recalculated from the load generator's raw counts with separate code, and all 12 agree.
- Other programs on the laptop never used more than 4% of the CPU.
- The cost learning still raised catalog and currency by up to 62% and 44%, on top of the corrected slowdown figures. Why isn't known. Neither service got a second pod in any run.

Raw data: `shop/study/trials/prophet-1` and `prophet-2`, all at commit `6414e22`. Graphs: `beside()` in `shop/study/tune_plot.py`.
