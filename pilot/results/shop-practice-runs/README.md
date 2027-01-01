# Shop: practice runs of the newest method, 31 December 2026

**Application:** the 12-service e-commerce shop (`shop/`), first launch, up to 600 users, Azure traffic patterns 6 and 7. **Practice runs, not results.** The [plan and pass mark](../../../docs/PRACTICE_RUNS.md) were written before anything ran.

**Outcome: the pass mark is missed.** The method clearly beats Kubernetes by request rate, but its lead over Prophet is too small.

![Poor service and CPU in every practice run](practice.png)

| Autoscaler | Poor service in each run (s) | Mean (s) | CPU (core-seconds) |
| --- | --- | --- | --- |
| Ours, seeded forecast | 35, 15, 20, 15 | 21 | 3,835 |
| Kubernetes by request rate, with the CPU top-up | 30, 30, 10, 25 | 24 | 4,042 |
| Kubernetes by request rate | 25, 60, 65, 65 | 54 | 3,618 |
| Prophet at 50%, two runs from the [night before](../shop-tuning-trials/README.md) | 10, 45 | 28 | 4,000 |

The runs are in the order round 1 (patterns 6, 7), round 2 (patterns 6, 7).

| Pass mark: at least 30% and 10 s less poor service, at most 10% more CPU | Poor service | CPU | |
| --- | --- | --- | --- |
| Against Kubernetes by request rate | -60%, 33 s less | +6% | met |
| Against Prophet | -23%, 6 s less | -4% | **missed** |

## What it shows
- **The first seconds of the launch are solved.** On pattern 7, Kubernetes by request rate gave poor service from second 10 to 35. Ours had one poor stretch of 5 s there.
- **The borrowed CPU top-up does most of the work.** Kubernetes with it came within 3 s of our method, for 5% more CPU. Four runs can't separate the two.
  *Corrected on 1 January 2027:* this page first credited "the preparation", meaning our launch pods. On this shop those are one pod for every service, just like plain Kubernetes (`minReplicas` is 1 in every `hpa.json`). The top-up is the only thing that differs between the two Kubernetes rows. Our part in it is the measured request costs that tell it how much CPU to give.
- **What is left is mostly sign-ins.** In our runs, 12 of the 17 poor stretches of 5 s were slow sign-ins, most of them in the rush after second 485. A stretch counts as poor from two slow requests on, so this is close to the smallest amount the measure can see. That leaves little room for a lead of 30% and 10 s over
  a competitor that has 28 s itself.
- **The comparison with Prophet is weak.** It rests on two runs from another night, 10 s and 45 s. The same setting of Kubernetes by request rate gave 25 s and 65 s on one pattern in one evening.

## How much less work a pod does, measured first
![CPU for each storefront request](slowdown.png)

- **The busy machine is the cause.** With the same users and pods, four busy processors made a storefront request cost 27% more CPU. By the rule in the plan, the figures therefore hold for this laptop and this application only.
- **The correction changed almost nothing in these runs, partly because of our mistake.** It works from the shop's cost file. For the storefront, photos, reports and sign-ins that file was already too high, because it was measured on nearly full pods, and the correction never lowers a cost. For catalog, currency and cart it was 16-24% too low at 600 users,
  and the measuring program missed that: it compared CPU with the calls each service answered, while the autoscaler works from requests at the front door. All three stayed at one pod in every run, so we expect little effect on the scores, but that isn't tested. The program and `trials/capacity/costs.json` were corrected
  afterwards; each run's own `costs.json` shows what it really used. The simulated gain from the correction is **not** confirmed on the cluster.
- **A pod with twice the CPU did twice the work**, 1.97 times. It was only about 35% busy, so this doesn't show what it can carry at most.

## Checks
- All 12 runs were valid the first time. None of the 3,308 changes of CPU failed.
- Two scripts were corrected during the measurement, before the practice runs: `answered()` now reads the request counts from inside the cluster, and `measure.py` now adds up the CPU of all pods of a service instead of reading one. A step measured wrongly was set aside in `shop/study/trials/capacity/discarded` and repeated.
  Neither change touches an autoscaler or the scoring. The runs' `env.txt` shows commit `1f50fa1`, without these two changes.
- Learning costs from live CPU raised catalog, currency and cart by 10-56%. The corrected measurement agrees that their costs were too low (16-24%), so the learning went the right way and probably too far.
- The laptop was idle except for two short moments in our first run (an Office helper and OneDrive, 5-7% of the CPU).
- The costs measured on the laptop one pod at a time, which the first version of the report used, are in `trials/capacity/alone`.

Raw data: `shop/study/trials/seeded-1`, `seeded-2` and `capacity`. Graphs: `shop/study/tune_plot.py`.
