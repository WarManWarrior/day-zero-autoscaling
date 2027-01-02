# What is new in our method, and what isn't

On 31 December the owner made novelty the main goal: remove what weakens it, and still fix the weak spots (sudden rushes, pods that start slowly, more users than planned, CPU).
This page says what was removed, what replaced it, what published work already does, and what we may claim. **The tests on this page are simulation. What the cluster has shown is in [On the shop](#on-the-shop).**

**Read this first.** A [third simulated test](SLOWDOWN.md) corrects part of what follows. Its users wait for slow pages, as real ones do, and pods slow each other down. The method still beats ordinary Kubernetes in all 18 cases, but its lead over
*Kubernetes with our launch pods and top-up* shrinks from 73% to between 86% and 6%, and that combination wins when pods take 40 s to start. So the contribution is **what is worked out before launch**. The live forecast adds to it only in some conditions.
The settings also changed: 2 times the average miss instead of 2.2, 80% of the expected users, less work per pod as pods are added, and an alarm for full pods.

**Changed again on 1 January** ([STRESS_AND_CLUMPS.md](STRESS_AND_CLUMPS.md)): the trend became a weighted average of five simple guesses, spare room is 2.5 times the average miss, and waiting requests get CPU sooner. Weighting guesses by their errors is a standard method, credited and not claimed. Live machine stress was tried and left out. The claim below doesn't change:
against a fixed share of spare room the forecast saves 7 to 10% of late time in simulation, still under the 10% we asked for.

**Changed again on 2 January** ([NEW_IDEAS.md](NEW_IDEAS.md)): after the judged runs the CPU top-up was taken out once more, and this time the method passes its simulated test without it (`DayZeroPolicy.on_time`). The forecast, with room for its own misses, now saves a third of the poor service. The queueing formula that was added with it does not earn its place, and the request weights just miss 10%. Simulation only: the claims below hold until the cluster has spoken.

## What was wrong
The method before this one ([METHOD_SEARCH.md](METHOD_SEARCH.md), `DayZeroPolicy.elastic`) passed its simulated test because running pods got more CPU during a rush. That idea is published (Themis, Autothrottle), and ordinary
Kubernetes with our launch plan and that top-up did about as well as our autoscaler. So the gain wasn't ours. The first step was to take the CPU top-up out and
get the gain back from our own parts. It then came back as a borrowed helper that Kubernetes gets too (see the second test).

## The method now: one forecast, seeded before launch (`DayZeroPolicy.seeded`)
Instead of a launch plan, a forecast and spare pods beside each other, there is one forecast of what users will ask for when a pod asked for now is ready.

| | Known before launch | Corrected by live traffic |
| --- | --- | --- |
| How many users | the number expected | if more come, 10% above what is there |
| What they ask for (request weights) | the usual share of each kind of request | each kind's own count, weighted n / (n + 20), so frequent kinds are believed at once and rare ones slowly |
| What that costs | CPU per request, measured in the sandbox | `CostLearner` on the cluster (not in this simulation) |
| How the crowd moves while a pod starts | start-up time; the crowd usually ends up 8% of the busiest moment above the forecast in 20 s, growing with the square root of the time | the forecast's own misses over the last two minutes |

The forecast is: the crowd now, plus a trend that fades with 4 s, plus 3.5 times its average miss, never above the number of users expected. Before anyone arrives that alone gives the number of pods to launch with. It then
changes with every reading. Pods count as full at 100% and are kept for 30 s. No number belongs to one application.

### What was tried on the way (development traffic, not a test)
- **Why the old forecast hardly helped.** It drew a line through recent traffic. In this traffic a rising crowd is followed by a *smaller* further rise than a falling one (correlation -0.13 to -0.17). What a line misses matters more
  than the line, so the forecast now learns its own misses.
- **A "bounce back" forecast** (the crowd returns to its recent high) was worse at the same CPU: keeping pods for 30 s already covers short dips. Ruled out.
- **Forgetting expected users who don't come** saves CPU, and costs too much service when a rush does come later. Ruled out.
- **A separate share of pods kept ready** made no difference once the forecast had its room. Removed.
- About 90 settings were tried on `fine.json` and `fresh.json`. The one chosen passes on each third of the made-up applications; so do its neighbours.

## First test, without the top-up: fixed before it ran
Run once, `python3 simulation/simulate.py next`, on windows of the Azure trace that overlap none used before ([next.json](../simulation/next.json), made by `fine_patterns.py`): 12 of four busy apps and 35 of fifteen other apps.
They are quieter (from 1,000 and 400 calls, averaged over 15 s), because few busy windows are left, and some of these apps gave windows to earlier sets. Each window gets new made-up applications (9 and 3; seeds 101 and 102). Pods start in 5, 15 and 40 s.

- **It passes** if on all six sets it has at least 30% and at least 10 s less late time than `on_rate` at 75%, with at most 10% more CPU. Same rule as always.
- **The gain is ours** if `on_rate`, given the number of pods our method launches with as its minimum, is late at least 10% longer at the same CPU, on average over the sets that can be compared.
- **The forecast is worth having** if a constant spare room (the same method, no forecast, any constant) is late at least 10% longer at the same CPU, on average.
- **The request weights are worth having** by the same measure. On development traffic they were not (5%), so the expectation is that they fail this and matter only where rare requests are heavy.
- Reported without a rule: the forecast without its trend, the forecast without the values from before launch, 50% and 30% too few users expected, 30% too many, and every kind of request expected equally often.
  On development traffic, 30% too few users expected missed the rule.

### What came out: it fails
Commit `8379df8`, raw numbers in [next-test.json](../simulation/next-test.json).

| Traffic, pods start in | Late (s), ours against `on_rate` | CPU | Rule |
| --- | --- | --- | --- |
| Busy apps, 5 s | 66 against 94 (-29%) | -3.1% | **misses 30%** |
| Busy apps, 15 s | 103 against 131 (-21%) | -2.3% | **misses 30%** |
| Busy apps, 40 s | 186 against 228 (-19%) | -0.9% | **misses 30%** |
| Other apps, 5 s | 57 against 129 (-56%) | +0.8% | passes |
| Other apps, 15 s | 94 against 191 (-51%) | +4.2% | passes |
| Other apps, 40 s | 161 against 297 (-46%) | +7.3% | passes |

- **The gain is ours:** `on_rate` with our launch pods is late 69% longer at the same CPU (five sets). **The forecast is worth having:** 19% longer with a constant room. **The request weights are not** by this measure: 5%.
- With 30% too few users expected it misses the rule on five of six sets, and on the busy apps it is 7-15% worse than `on_rate`.
- **Why:** these busy apps stay near the number of users planned for (above 90% of it for a fifth of the time, against a seventh before). There the forecast is cut off and our pods run full, while a 75% target always keeps a
  third to spare. Lifting the limit, a lower fill target and room for chance were each tried on all traffic used so far. Each fixes the busy apps only by going over the CPU limit elsewhere.

So our own parts alone don't meet the rule everywhere.

## Second test, with the top-up as a borrowed helper: fixed before it ran
A top-up takes nothing from the novelty if it is credited and if our gain stays when the competitor has it too. That is now part of the rule. `DayZeroPolicy.seeded` as above, with these changes, chosen on all traffic used so far:
running pods can get up to twice their CPU in place (`TopUp`, unchanged), so the forecast keeps 2.2 times its average miss instead of 3.5, and pods are kept for 20 s instead of 30. The number of pods to launch with is also the fewest
ever kept, because a top-up multiplies only pods that are there.

Run once, `python3 simulation/simulate.py final`, on windows that overlap none of the earlier ones ([final.json](../simulation/final.json)): 14 of two busy apps and 54 of eleven other apps, from 1,000 and 300 calls. **They are other times
of apps seen before, because the trace has few others left.** Each window gets new made-up applications (3 and 2; seeds 111 and 112). In a third of the services a pod can't use more CPU.

- **It passes** by the same rule: on all six sets at least 30% and 10 s less late time than `on_rate` at 75%, at most 10% more CPU.
- **The gain is ours** if `on_rate` **with our launch pods and our top-up** is late at least 10% longer at the same CPU, on average over the sets that can be compared.
- **The forecast** (against a constant room) and **the request weights** are each worth having by the same measure.
- **More users than planned is solved** if it also meets the rule with 30% too few users expected. Half the users and 30% too many are reported. So are the method before this one and the method without the top-up.

### What came out: it passes, and two extra questions don't
![Late time and CPU in the second simulated test](../simulation/final-test.png)

Commit `c18b79a`, raw numbers in [final-test.json](../simulation/final-test.json).

| Traffic, pods start in | Late (s), ours against `on_rate` | CPU | Rule | 30% too few users expected | Kubernetes with our launch pods and top-up, at our CPU |
| --- | --- | --- | --- | --- | --- |
| Busy apps, 5 s | 40 against 89 (-55%) | -9.7% | passes | -41%, passes | late 169% longer than ours |
| Busy apps, 15 s | 69 against 130 (-47%) | -7.3% | passes | -34%, passes | 79% longer |
| Busy apps, 40 s | 104 against 220 (-53%) | -3.2% | passes | -33%, passes | 37% longer |
| Other apps, 5 s | 57 against 151 (-62%) | -1.7% | passes | -52%, passes | 99% longer |
| Other apps, 15 s | 84 against 219 (-62%) | +2.9% | passes | -50%, passes | 41% longer |
| Other apps, 40 s | 111 against 337 (-67%) | +7.4% | passes | -53%, passes | 12% longer |

- **It passes on all six sets, and the gain is ours:** Kubernetes with our launch pods and the same top-up is late 73% longer on average (12% to 169%).
- **More users than planned is solved here.** With half the users expected it passes on five of six sets (29% less on the other).
- **30% too many users expected** costs CPU: up to +10.3% and +18.5% on two sets, over the limit. An estimate that is too high is the weak spot that remains.
- **The learned forecast is not shown to be worth having** by our measure. A constant spare room, chosen as well as ours, is late only 5% longer (10% was asked; it was 19% without the top-up). So most of the gain comes from *what the forecast is
  seeded with*: room worked out from expected users, request costs and start-up time. The learning mainly saves choosing the constant.
- **The request weights** come close: 9% on average, but only three sets can be compared. On the other three they save so much CPU that no setting without them gets as low. On the shop's logged traffic they save about 6% CPU.
- **The method before** this one also passes. Without the top-up ours misses the rule on the busy apps again (-11 to -26%).

On the shop's logged traffic (seen before, so not a test) ours is late 0 and 1 s, Kubernetes with our launch pods and top-up at 85% 0 and 3 s, and `on_rate` at 85% 55 and 83 s. Ours uses 2% less CPU than the second and 3% more than the third. So **on the shop
the first two may look the same**; the difference should show on applications with bigger or slower services.

## Compared with published work
| Part of the method | Already published | What we found open |
| --- | --- | --- |
| CPU cost of each kind of request, measured before release | [Ursa](https://arxiv.org/abs/2401.02920) profiles services and request classes before managing them. An [IBM patent](https://patents.google.com/patent/US11663505) predicts CPU cycles per API call before a version is deployed. Sandbox profiling is common | using it for a service's first minutes, with no earlier traffic |
| Pods ready before a known launch | [Launch-Aware Predictive Autoscaling](https://www.researchgate.net/publication/414824592_Launch-Aware_Predictive_Autoscaling_Provisioning_Ahead_of_Scheduled_Load_Spikes_with_Non-Stationary_Extreme_Value_Regression) does it from past peaks and a calendar; capacity planning; every cloud's advice on pre-warming | **not new.** Open: working out the number with no history, from expected users and measured request costs |
| Spare room learned from the forecast's own misses | [BACC](https://arxiv.org/abs/2606.20575) scales the forecast by its recent errors, and has no margin until its first forecasts can be checked. [A study for language models](https://arxiv.org/abs/2609.20874) adds 1.5 standard deviations of recent errors | having the margin **before the first request**, from expected users, request costs and start-up time |
| Trend that fades; start-up time as the horizon | standard; [ADAPT](https://arxiv.org/abs/2605.15788) learns the start-up time itself, its forecasters are trained on earlier traffic | nothing |
| Request weights n / (n + 20) | shrinking small samples towards an expected value is old statistics. Weighting by how often something is called is in the IBM patent, for services in a performance estimate | its use for rare, heavy requests in an autoscaler, starting from the mix expected at launch |
| Correcting expected users from the first arrivals | [call centres](https://arxiv.org/abs/0807.4071) do it within a day | its use here |
| CPU top-up in place | [Themis](https://arxiv.org/abs/2407.14843), [Autothrottle](https://arxiv.org/abs/2212.12180), Kubernetes 1.35 | **nothing. Borrowed, and always credited** |
| Less work per pod as pods or load grow | Gunther's scalability law, Erms, Grad ([search](LITERATURE_SEARCH.md)) | nothing. Only its place in a plan made before launch |
| All of it for a service without history | not found | **the combination** |

The table began as a targeted search. A [systematic search](LITERATURE_SEARCH.md) of OpenAlex, Crossref and arXiv followed on 31 December. It didn't find the combination either. The closest new work is AGAR (October 2026), which shares our costs per kind of request and look-ahead by start-up time, but learns them from a
running application. Library databases still have to be searched by hand. Read in part or as answers about the full text: BACC, ADAPT, the language-model study. Read in full on 31 December: Launch-Aware Predictive Autoscaling, Panorama and the IBM patent, each compared below.

### The closest by title: Launch-Aware Predictive Autoscaling
Yarra et al., "[Launch-Aware Predictive Autoscaling: Provisioning Ahead of Scheduled Load Spikes with Non-Stationary Extreme Value Regression](https://www.researchgate.net/publication/414824592_Launch-Aware_Predictive_Autoscaling_Provisioning_Ahead_of_Scheduled_Load_Spikes_with_Non-Stationary_Extreme_Value_Regression)", Liberte Journal 13(12), 2025, pp. 730-735. Read in full on 31 December 2026. It reads the calendar of
releases, feature flags and marketing, predicts how high load will peak from past peaks under similar conditions, and starts pods before the event.

| | Launch-Aware | Ours |
| --- | --- | --- |
| Pods ready before a known launch | yes, hours ahead | yes |
| Where the size of the launch comes from | a statistical model of this service's past peaks | the number of users expected, given by people |
| Service with no history | its own stated limit: few past peaks, or a kind of launch never seen, give "too little signal" (Section IX) | the case it is made for |
| CPU cost and mix of requests | not used; it predicts load as one number | measured before release, and weighted |
| During the launch | hands over to the ordinary autoscaler; learns after each extreme peak | corrected at every reading, every 5 s |
| Several services | each predicted alone, named as a limitation | each service's demand is worked out from what users ask at the front door; capacity isn't shared |
| Evidence | none measured: its figures are "projected design targets" | simulation, and 90 judged runs on a 12-service shop |

**What it takes from us:** "capacity is ready before a known launch" and "the autoscaler is launch-aware" can't be claimed as new. Nor can updating a launch forecast from live observations in general, because it does that after each extreme.
**What stays open:** doing it with no traffic history, from measured request costs and expected users, and correcting it within the launch. It has no measured numbers, so we can't say we are better or worse than it. It also names a weak spot we share: a wrong
input. Its calendar can miss an event, our number of users can be wrong.

### The closest on measuring before release: an IBM patent
Hwang, Zhang, Vukovic and Youssef, "[Estimating performance and required resources from shift-left analysis](https://patents.google.com/patent/US11663505)", US 11,663,505 B2, IBM, filed 10 March 2020, granted 30 May 2023. Description and all 20 claims read on 31 December 2026.
A model learns from a version that is already running what each path through the code costs, then predicts a version that isn't deployed yet from its source code, settings and design documents.

| | IBM patent | Ours |
| --- | --- | --- |
| Known before release | CPU cycles, memory and network per call path, which may be one API call (columns 5 and 7) | CPU per kind of request |
| Where it comes from | predicted by a model trained on runtime measurements of a deployed version (columns 4 and 7) | measured directly on the new version in a sandbox; no earlier version needed |
| Weights by frequency | services called more often count more in the overall performance estimate (column 5) | kinds of request count by how often users send them, starting from the expected mix and corrected live |
| Scaling | the estimate helps a person choose scale in/out thresholds or plan cloud resources (columns 3 and 7); a module works out capacity by trying configurations (column 5) | the numbers drive the autoscaler itself, from the launch pods on |
| Expected users, traffic forecast, pod start-up time | not mentioned | all three seed the forecast |
| After launch | runtime data and people's feedback improve the model | corrected at every reading, every 5 s |
| Evidence | none reported | simulation so far |

**What it takes from us:** working out CPU per API call before release, using that to plan scaling, and weighting by call frequency can't be claimed as new on their own.
**What stays open:** joining measured request costs with expected users, their mix and the start-up time into a forecast that runs the autoscaler from the first second and is corrected by live traffic. Cite it.
This compares ideas for a paper. It isn't legal advice on whether anything falls under the patent.

### Checked and further away: Panorama
Chen et al., "[Panorama: Unveiling Latent Dependencies for Microservice Autoscaling via Meta-learning](https://arxiv.org/abs/2612.13727)", ASE 2026, DOI 10.1145/3832783.3837485. Text read in full on 31 December 2026. It works out how services slow each other down (direct calls, sharing a machine,
waiting for one another), and a neural network predicts how many pods each service needs next.

| | Panorama | Ours |
| --- | --- | --- |
| Before it can work | trained on 5 hours of traffic, about 4 hours of training | expected users, request mix, measured request costs, start-up time; no traffic |
| Traffic it wasn't trained on | adapts with about 24 minutes of recent data, on an application it already knows | corrected at every reading, every 5 s |
| First launch of a new service | not discussed | the case it is made for |
| CPU per kind of request | not used; it learns from each service's measured use | measured before release, and weighted |
| How often it scales | at least 6 minutes between changes | every 5 s |
| Several services | its strength: it models how they affect each other | each service's demand is worked out from what users ask at the front door; sharing a machine or waiting for another service isn't modelled |
| Evidence | a 12-machine cluster, four applications including Train Ticket (41 services), an Alibaba traffic trace, three seeds | simulation so far |

**What it takes from us:** nothing in the claim below. **What it shows we lack:** effects between services, and evidence of that size. On Train Ticket it reports 2.08 s mean response time against 3.57 s for Kubernetes by CPU, with 1.51 pods per service against 4.74. Those are its own
numbers, on its own cluster, for a system already trained; they can't be set beside ours. Cite it.

## What we may claim
**For the whole method, top-up included, on the shop we tested:** "For a service with no traffic history, an autoscaler can be seeded before launch with expected users, per-request CPU costs, the expected mix of requests and the start-up time, and corrected by live traffic from the first seconds of the launch. It leaves less late
work than request-rate scaling at similar CPU." The [90 judged runs](../pilot/results/judged-shop/README.md) agree: 95% less poor service than Kubernetes by request rate with 4.4% more CPU. We found no published work that does this. The same paragraph must say that the top-up is borrowed and that most of the gain comes with it.

**Withdrawn on 31 December:** "even when that is given the same launch pods and the same in-place CPU". The [third test](SLOWDOWN.md) doesn't support it when the whole machine slows down or pods start slowly. The honest wording is that most of the gain comes from the preparation, and that ordinary Kubernetes can use that
preparation too. That is good for the paper: it makes the preparation useful beyond our own autoscaler.

**Not:** that the request weights make the difference (about 2% CPU, no less late time); that preparing capacity before a known launch is new; that estimating CPU per API call before release, planning scaling from it or weighting by call frequency is new; that the forecast by itself makes the difference; that learning from forecast errors, in-place CPU or measuring costs before release is new; that we beat ProSmart HPA or Ursa, which weren't run; that our autoscaler does better than Kubernetes with the same top-up (judged, not shown); or that our method is better than today's autoscalers without the top-up (judged, it isn't).

## Which comparisons are fair
- **Competitors**, which people can use today: Kubernetes by request rate, Kubernetes by CPU, Prophet. The success rule is judged against the best of them.
- **What belongs to us:** Kubernetes with our launch pods and our top-up. Nobody ships it, so it is no competitor. It is always reported, because it shows whether our autoscaler is needed at all.
- **Which part does what:** our method with a constant room, without request weights, without the top-up.

## On the shop
**Our launch pods aren't tested on the shop:** every service needs only one, as with plain Kubernetes. "Kubernetes with our launch pods and top-up" is there just Kubernetes with the borrowed top-up, sized from our request costs. So nothing measured so far supports the claim that the preparation is the contribution. That rests on simulation.
Twelve practice runs on the cluster: ours 21 s of poor service, Kubernetes with the top-up 24 s, ordinary Kubernetes by request rate 54 s. The lead over Prophet (28 s) was too small for the [pass mark](PRACTICE_RUNS.md). They are practice, not results ([details](../pilot/results/shop-practice-runs/README.md)).
Twelve more on two other patterns met the mark against Prophet and Kubernetes by request rate ([details](../pilot/results/shop-prophet-runs/README.md)). Kubernetes with the top-up wasn't among them, so they say nothing about what our forecast adds to the borrowed top-up. The same holds for the twelve after the change of 1 January, which also met the mark ([details](../pilot/results/shop-again-runs/README.md)).

**The judged runs (1 and 2 January 2027, [results](../pilot/results/judged-shop/README.md)) settle three things for this shop.** Our whole method is clearly better than the three autoscalers people can use today. Kubernetes by request rate with the same top-up is as good (5.3 s of poor service against 5.0 s, with 5% more CPU). Our part without the top-up is not good enough alone: 81 s against 60 s for Prophet.

**What that means for novelty.** The combination is still ours, and it works. But here the measured gain comes with a borrowed part that our request costs size, not from the seeded forecast. To show what the seeding is worth, the next test needs an application that must launch with more than one pod of a service, or whose pods start slowly. The first plan for that used the shop with small pods. Since the same day there is a [method without the top-up](NEW_IDEAS.md), and the [plan](OWN_PART.md) tests that one instead: on the shop against today's autoscalers, and on Train Ticket, whose pods start slowly, with and without the forecast.
