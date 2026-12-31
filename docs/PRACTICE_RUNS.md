# Laptop session of 31 December: plan and pass mark

**Done: the pass mark was missed** ([what came out](../pilot/results/shop-practice-runs/README.md)). The plan below is unchanged.

Application: the 12-service shop (`shop/`), first launch, up to 600 users. **Written before anything ran.** Everything here is a measurement or a practice run, never a result. Nothing starts until the owner gives a time.

Total: about 3 hours 20 minutes with nothing else running on the laptop. It can stop after any step or run and go on later.

## 1. How much less work does a pod do, and why? (about 30 minutes)
`python3 capacity.py run`, from `shop/study`. Eight steps of steady users, each measured for 90 s. No autoscaler runs.

| Steps | What changes | What it answers |
| --- | --- | --- |
| 150, 300 and 600 users | the whole shop grows as at a launch: the storefront from 1 to 3 pods | How much more CPU a request takes in each service. This becomes `cpu_factor`, which the method uses |
| 300 users, with 0, 2 and 4 processors kept busy by something else | only how busy the machine is. Users and pods stay the same | Is it the number of pods, or the busy machine? |
| 1 storefront pod with its usual CPU for 150 users, then twice that for 300 | the size of the pod | Is twice the CPU worth twice the work? |

Two steps repeat others on purpose, which shows how much two equal measurements differ.
At 600 users the shop needs no more than about 3 pods of one service, and the laptop has no room for 8 of each. So this measures the numbers a launch really uses, not 1, 2, 4 and 8 pods as we first planned.

**How the answers are used, fixed now**
- `cpu_factor` goes into the method as measured, whatever it is. It never falls as pods are added.
- **The machine is the cause** if 4 busy processors add at least 10% to the storefront's CPU per request, and more than twice the difference between the two equal steps. Then a service's own number of pods is the wrong thing to go by, and the paper has to say the figures hold for one machine and one application. The practice
  runs go ahead, because on the shop the whole application grows together and the figures are measured that way.
- **The top-up is worth less than assumed** if the doubled pod answers less than 1.8 times as many requests. Then the real figure goes into the cost file before the practice runs (`top_up`).

## 2. Practice runs (about 2 hours 45 minutes)
`python3 tune.py run --plan`. Twelve runs: two Azure traffic patterns that were used for tuning before (6 and 7), each twice, for three autoscalers. The order is random and fixed.

| Autoscaler | Setting |
| --- | --- |
| Ours, `seeded` | spare room of 2 times the forecast's average miss, plans for 80% of 600 users, `cpu_factor` from step 1 |
| Kubernetes by request rate, `hpa_rate` | 85%, its best setting in the [earlier trials](TRIALS.md) |
| The same with our launch pods and the CPU top-up, `hpa_rate_topup` | 85%. Not a competitor: it shows whether our autoscaler is needed once the preparation is done |

**Pass mark.** The method goes on to judged runs if its mean poor service is at least 30% and 10 s below both `hpa_rate` of that session and `prophet` (28 s in the earlier trials), with at most 10% more CPU than either. How it compares with `hpa_rate_topup` is reported either way.
A run is invalid if more than one in ten changes of CPU fails, or if it breaks one of the [study's own checks](REAL_TRAFFIC.md).

**If it misses,** the runs are reported as they are and the method isn't tuned on these two patterns again. The owner then decides.

**A warning.** `prophet` had only 28 s of poor service, and identical runs have differed by up to 110 s. Four runs for each autoscaler can show a big difference and can't show a small one.

## 3. Afterwards, each with its own go-ahead
1. **Judged shop runs:** traffic patterns that were never used, every autoscaler at least three times on each. Patterns, settings and rule are committed first. The rule stays: at least 30% and 10 s less than the best competitor, at most 10% more CPU, better on every pattern.
2. **Train Ticket**, 28 services, the same way.
3. **The heavier update** that failed in the pilot, on the small test app ([SECOND_ROUND.md](SECOND_ROUND.md)). Its design has to be brought up to this method first.
