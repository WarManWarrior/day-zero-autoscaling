# What is new in our method, and what isn't

On 31 December the owner made novelty the main goal: remove what weakens it, and still fix the weak spots (sudden rushes, pods that start slowly, more users than planned, CPU).
This page says what was removed, what replaced it, what published work already does, and what we may claim. **Everything measured here is simulation. Nothing on this page has run on a cluster.**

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
