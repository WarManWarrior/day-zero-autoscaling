# Looking for a better method (31 December 2026)
The [launch plan](LAUNCH_PLAN.md) had three weak spots in simulation:

1. **More users than expected.** With 30% too few expected, it did worse than Kubernetes scaling on request rate.
2. **Pods that start slowly.** With 40 s of start-up it cut late time by 25% on one set. The rule asks for 30%.
3. **The request weights cost service.** On the shop's logged traffic they saved about 10% CPU but doubled the late time.

The owner asked for this order: search the web, check every method in theory, simulate only what holds up, then one last test on unseen traffic. The request weights and the
forecast had to stay, and the method may not fall back on another autoscaler. RuFlo's researcher collected candidates and its verifier looked for mistakes in the theory.

**Nothing here has run on a cluster.** One slip in the order: two small simulations of weak spots 1 and 3 had already run when the request for theory first arrived.

## What the search and the theory said
| Method | Verdict | Why |
| --- | --- | --- |
| **More CPU for running pods, in place** | simulated | Changing a running container's CPU is stable since Kubernetes 1.35 ([announcement](https://kubernetes.io/blog/2025/12/19/kubernetes-v1-35-in-place-pod-resize-ga)), which our cluster runs. It took about 0.06 s when idle and under 1 s under load, but up to 4 s to give back ([paper](https://arxiv.org/pdf/2311.09526)). A new pod takes 5-40 s |
| **Learn the number of users** | simulated | Above the expected peak the plan had no spare pods and the forecast was cut off. That was a fault in the formulas. Call centres correct a day's forecast from its first hours in the same way ([paper](https://arxiv.org/pdf/0807.4071)) |
| **Weights for the pods, real counts for the CPU** | simulated | On the shop, 3 reports are expected in 5 s and need 0.9 processors. One 5 s count in twenty needs 1.8. A pod started for that comes too late, CPU doesn't |
| Real counts whenever they are higher | simulated | RuFlo's verifier: it can never use less CPU than having no weights. The first simulations agreed: most of the saving went |
| Fading time that grows with start-up | simulated | Cheap to try. It asks for more pods on false alarms too |
| Unanswered requests count as demand | simulated | Safe if open requests are counted, not errors |
| Upper estimate instead of the average, square-root safety | not tried | For the reports it means about twice the CPU all the time |
| Several forecasts weighted by their errors, margins from past errors | not tried | A new application has no past errors, and most jumps give no warning |
| Large pre-trained forecasting models | rejected | On cloud data they lost to simple baselines ([paper](https://arxiv.org/pdf/2502.12944)) |
| Smaller pods when idle | rejected | One report would take about 6 s on half a pod's CPU |
| Faster starts: [CPU boost](https://cloud.google.com/blog/products/containers-kubernetes/gke-cpu-startup-boost-faster-pod-starts-lower-costs), [snapshots](https://cloud.google.com/blog/products/containers-kubernetes/gke-pod-snapshots) | later | Useful, but every autoscaler could use them equally |

In the traffic used for choosing, load was more than 1.5 times higher 10-45 s later in 11-16% of the readings, and more than twice as high in 6-8%. One reading ahead it was about the same, so
**most jumps are sudden**. No forecast can see them, and twice the CPU covers more than nine in ten.

**This idea isn't new.** [Themis](https://arxiv.org/pdf/2407.14843) first gives running instances more CPU and then adds instances, for machine-learning models. [Autothrottle](https://arxiv.org/pdf/2212.12180)
changes CPU in place for microservices. What we haven't found is doing it before an application has any history, with request costs measured before release. That needs a proper check before it is claimed.

## The method now (`DayZeroPolicy.elastic`, off unless asked for)
| Part | What it decides |
| --- | --- |
| Launch plan | enough pods for half of 80% of the expected users, plus a little for arrivals while a pod starts |
| Learned users (weak spot 1) | if more come than planned for, the plan grows to 10% above what is there |
| Request weights and forecast | how many **pods**. A line through the last two readings, fading with 5 s |
| CPU top-up (weak spots 2 and 3) | how much CPU each **running pod** has now: from every request of the last 5 s, those still open, and the forecast. Decided every second, never more than twice the usual, given back after 5 s |

Pods count as full at 100% and are kept for 20 s. The CPU used for a top-up counts as CPU set aside, like any other.

**What it needs from an application:** for each service, whether one pod can use more CPU than it has (`top_up` in the costs file, measured before release). A pod with one busy thread on a whole processor
can't. Then the service gets pods only.

## The last simulated test: fixed before it ran
About 80 combinations were tried on all the traffic used so far. The test then runs once (`python3 simulation/simulate.py last`) on windows of the Azure trace that overlap none of the earlier ones
([last.json](../simulation/last.json), made by `fine_patterns.py`): 7 of three busy apps and 28 of nine other apps. They are quieter than before (from 2,000 and 700 calls), because few busy ones were left, and
some of these apps were in earlier sets. Each window gets new made-up applications (12 and 4, seeds 91 and 92). In a third of the services pods can't use more CPU. Pods start in 5, 15 and 40 s.

- **It passes** if on all six sets it has at least 30% and at least 10 s less late time than `on_rate` at 75%, with at most 10% more CPU. Same rule as always.
- **Weak spot 1 is solved** if it also passes with 30% too few users expected. Half the users and 30% too many are reported.
- **The forecast, the weights and our autoscaler are each worth having** if without them (for the last: `on_rate` with our plan and our top-up) late time is at least 10% longer at the same CPU, on average over the
  sets where that can be compared.
