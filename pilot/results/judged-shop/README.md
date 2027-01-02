# Shop: 90 judged runs, 1 and 2 January 2027

**Application:** the 12-service e-commerce shop (`shop/`), first launch, up to 600 users, five Azure traffic patterns that nothing had been run or simulated on. The [design, traffic and success rule](../../../docs/JUDGED_SHOP.md) were fixed beforehand.

**Verdict: PASS.** Our method had 5 s of poor service in ten minutes. Prophet, the best of the three competitors, had 60 s and used more CPU.

**Most of that gain comes with the CPU top-up, a borrowed idea.** Kubernetes by request rate with the same top-up is as good as ours (5.3 s), and ours without it is worse than Prophet. So this test doesn't show that our autoscaler itself is better than Kubernetes with that top-up.

![Poor service and CPU in all 90 runs](summary.png)

| Autoscaler | Poor service, mean (s of 600) | Patterns 11 to 15, means of 3 (s) | CPU set aside (core-s) | p95 reply, mean of runs | Failed requests |
| --- | --- | --- | --- | --- | --- |
| **Ours** | **5.0** | 3, 7, 2, 10, 3 | 3,860 | 95 ms | 11 of 1,020,728 |
| Kubernetes by request rate with the CPU top-up (not a competitor) | 5.3 | 0, 3, 0, 22, 2 | 4,061 | 113 ms | 13 of 1,019,847 |
| Prophet, 50% (best competitor) | 60.3 | 38, 68, 70, 65, 60 | 4,696 | 675 ms | 2,637 of 989,948 |
| Kubernetes by CPU, 50% | 65.7 | 52, 55, 83, 58, 80 | 4,195 | 698 ms | 3,294 of 988,021 |
| Ours without the CPU top-up (not judged) | 80.7 | 100, 92, 42, 132, 38 | 3,543 | 375 ms | 103 of 1,005,510 |
| Kubernetes by request rate, 85% | 106.0 | 165, 90, 50, 165, 60 | 3,698 | 953 ms | 864 of 970,141 |

## The three questions
**1. Is ours clearly better than what people can use today? Yes.**

| The rule, against the best competitor (Prophet) | Needed | Got | |
| --- | --- | --- | --- |
| Less poor service | 30% and 10 s | 92% and 55 s | met |
| Extra CPU | at most 10% | 18% less | met |
| Patterns won | all 5 | 5 | met |

It also meets the rule against the other two: 92% less poor service than Kubernetes by CPU with 8% less CPU, and 95% less than Kubernetes by request rate with 4.4% more CPU.

**2. Does our autoscaler add something beyond the top-up? Not shown,** as expected. Against Kubernetes by request rate with the same top-up, ours had 0.3 s less poor service and 4.9% less CPU. It was ahead on pattern 14 (10 s against 22 s) and behind by 2 to 3 s on the other four. The CPU was lower on all five patterns, but ours also lets go of pods after 20 s and Kubernetes after 60 s, so part of that saving may be the shorter wait.

**3. Does ours meet the rule without the top-up? No,** also as expected. It had 20 s more poor service than Prophet, with 24% less CPU.

![Service against CPU, with and without the top-up](service-and-cpu.png)

## What happened
- **Ours had its first extra pod before the three competitors** on every pattern, in every run: at about second 46 on pattern 14, for example, against 73 for Kubernetes by request rate and 79 to 85 for Prophet. Without the top-up that wasn't enough.
- **Sign-ins were what the top-up rescued.** Without it, ours never added a second sign-in pod in any of its 15 runs, and sign-ins were poor for 53 s a run. With it, 4 s. Kubernetes by request rate shows the same: 69 s without, 3 s with. A sign-in is heavy and rare, so a few at once fill a pod that looks free on average.
- **More pods didn't help the others.** Prophet had up to 24 pods on average at its busiest and ours 18, but Prophet's came later, when requests were already waiting.

![Pods and poor service over time](over-time.png)

## What must be said with this result
- The top-up is a borrowed, published idea (see [NOVELTY.md](../../../docs/NOVELTY.md)). How much CPU it gives here is worked out from request costs measured before launch, and Kubernetes gets that help too in the combined version.
- Only ours is told how many users to expect, and the number was right in every run. Kubernetes by request rate gets the mix of requests through its target.
- Every service launched with one pod, as with plain Kubernetes. What our launch pods are worth remains untested on a cluster.
- Ours lets go of pods after 20 s, the competitors after 60 s. That was never tuned for them.
- "Prophet" is our own rebuild of the base paper's forecasting idea, one per service, without its capacity sharing. So this is not "we beat the base paper".
- One laptop, one application, one kind of day-zero event. Only the shape of the traffic is real.
- Two earlier judged tests failed and stand: the [pilot](../../../docs/RESULTS.md) and the [first launch on this shop](../real-traffic-shop/README.md).

## Checks
- All 90 runs were valid at the first attempt, all at commit `a79afe6`. None was repeated or discarded. Nobody looked at scores before the last one was done.
- Two separate scripts, one on the laptop and one in the cloud, counted the poor seconds again from the raw data, and all 90 agree. The CPU, also recalculated, differs by 0.1%.
- No reading or change of CPU failed beyond what the [study's checks](../../../docs/REAL_TRAFFIC.md) allow (none was logged), and no planned request was dropped. All 12 of Kubernetes' autoscalers worked throughout their 45 runs.
- **Disturbances by Windows itself,** in runs that stand because they are valid: a background download used about 4% of the CPU in the last three minutes of round 3's Kubernetes by request rate on pattern 11, its worst run (220 s). Even with its best run there counted instead, its mean would be about 100 s and Prophet would stay the best competitor. Disk Cleanup ran for 50 s during round 1's run of ours on pattern 14. A few single samples reached 4 to 6%.

Every run in order, with its time, scores and raw data: [runs.csv](runs.csv). The program's own verdict: [verdict.txt](../../../shop/study/judged/verdict.txt). Raw data: `shop/study/judged/`. Graphs: `shop/study/judged_plot.py`.
