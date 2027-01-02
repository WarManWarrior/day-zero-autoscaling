# Live machine stress, slow sign-ins and a better forecast (1 January 2027)

The owner asked for three things to be checked before the judged runs: measure how stressed the machine is and adjust our numbers to it, give extra CPU as soon as several requests are waiting, and improve the forecast.
**The first section uses saved runs on the shop (`shop/`). Everything after it is simulation. Nothing here is a cluster result.**

## In short
| Idea | Verdict | In simulation |
| --- | --- | --- |
| Live machine stress sets the number of pods | **Not added** | 15 to 36% *more* late time at the same CPU. Even a perfect reading gained nothing where it can be compared |
| Extra CPU sooner for waiting requests | **Added** | sign-ins: 2.7 s of poor service down to 0.2 s in replayed shop runs; in the test, 13% less late time for 0.7 points more CPU |
| A new forecast instead of the trend | **Added** | the old trend is late 7.5% longer at the same CPU |
| The forecast against a fixed share of spare room | **Still not shown to help enough** | 7.4% less late time at the same CPU with the boost, 9.9% without it; we asked for 10% |
| Expecting still more users when more come than planned (25 or 50% instead of 10%) | **Not changed** | less late time, paid for with 4 to 8 points more CPU |
| All changes together, against the method as practised | **Adopted** | the same late time (-1.5%) with 4.6 points less CPU |

**CPU is the risk that remains.** On this traffic the new settings use 14% more CPU than Kubernetes by request rate, over our 10% limit, and meet the full success rule in 7 of 30 cases (the old ones in 1). Spare room of 1.5 or 2 times the average miss would meet it in 17 and 14, with more late time.
We saw that only after the test, so the setting wasn't changed to fit it. On the shop's practice runs the old settings used 6% less and 6% more CPU than the two competitors, far less than this simulation gives them.

![Simulated late time against CPU, and sign-ins replayed from the shop](../simulation/stress-test.png)

## What the saved shop runs say
- **The owner is right that a busy machine makes requests cost more.** Over 40 saved runs the CPU for one request rose by 7 to 40% from the quietest to the busiest quarter (storefront 12%, sign-ins 16%, photos 21%, reports 40%, recommendations 7%). Part of that may be fuller pods, not the machine.
- Even at the busiest it stayed below the cost we measured before release, because that was measured on full pods. So on the shop our numbers already include the stress, and a live reading could only have taken pods away.
- **Slow sign-ins** come from several arriving together at one pod. The extra CPU came late, or had just been given back. It was sized to clear the queue in 2 s, when users accept 1 s.

## What was tried (development traffic)
**Stress.** The slowdown curve is measured before release; the live reading gives how busy the machine is, what others use, and corrects the curve. Three versions, each with real and with perfect readings. They only move along the same line: more pods and less late time, or the reverse.
Our reading of why: planning for the busiest moment already includes the slowdown, and what it misses shows within a second as waiting requests, which the extra CPU then clears. A new pod comes 5 to 40 s later. A perfect reading did help in one world: when the pre-release test had overstated the slowdown, it saved CPU.
The simulation shares one machine and doesn't limit the extra CPU when the machine is full, so this says nothing about a machine with no CPU left.

**Waiting requests.** The queue is now cleared in half the time users accept: 1 s, or 2.5 times the heaviest request if that is longer. Faster than that, or extra room for chance, cost more CPU for almost nothing. The replay handles each request separately and matches the real sign-in times roughly (95th percentile 0.61 and 0.63 s against 0.77 and 0.68 s). It shows less poor service than the real runs had, so expect a smaller gain.

**Forecast.** On 215 windows used before, continuing the recent trend was worse than assuming nothing changes: crowds tend to go back towards the last minute's average. Now five simple guesses (no change, a short trend, a longer trend, the last minute's average, half way back) are averaged, each weighted by how little it missed in the last two minutes.
That is a [standard method](https://arxiv.org/html/2508.12773v1) and not our invention. Looking 10 to 45 s ahead it left about 20 to 35% less shortage than the old trend did. The forecast can now also say that the crowd will shrink; then fewer pods are kept, if extra CPU can carry the rest.
The range the forecast leaves free, from its own misses, was already there. It is now 2.5 times the average miss, 2 before.

**Learning costs from live CPU** turned out to waste CPU: it could only raise each cost, so chance readings added up. Now a kind of request may turn out cheaper, as long as all together never count for less than measured. With half of the costs measured 40% too low, learning still cuts late time by about 30%. Earlier simulated tests had left cost learning out, which flattered our CPU there.

**Also considered:** reacting to waiting requests by adding pods (too slow, costs CPU), and [moving or slowing down other programs on a busy machine](https://arxiv.org/html/2507.18005v1), which is a job for the cluster and not for an autoscaler.

## The test, fixed before it ran
`python3 simulation/improve.py test`, run once, on [traffic](../simulation/launches.json) nothing has used: the first ten minutes of 70 new apps in the 2019 Azure Functions trace, the 6th to the 75th busiest. The five busiest are kept for the judged runs and are not in it.
The trace counts calls a minute, so the 5-second detail is added by us (`simulation/launches.py`). Each gets a new made-up application (seed 401). Pods start in 5, 15 and 40 s. Five worlds: no slowdown; the machine slows down as it fills, measured correctly,
half as much as it is, or half as much again; and the same with another program taking 40% of the machine for four minutes. That makes 30 cases. Live cost learning is now simulated too, which the earlier tests left out.

"Less late time at the same CPU" compares with straight lines between the other method's settings, on means over the cases.

1. **The new settings are adopted** if they have at most 5% more late time than the method as practised on the shop, with at least 2 points less CPU.
2. **The quicker boost stays** if it has less late time for at most 1.5 points more CPU.
3. **The new forecast replaces the old trend** if the old trend has no less late time at the same CPU.
4. **The forecast helps** if it has at least 10% less late time than a fixed share of free room at the same CPU. Checked with and without the boost, and for each start-up time.
5. **Live stress is added** if it has at least 10% less late time at the same CPU in the world with another program or the one measured too low, and is nowhere more than 5% worse.
6. Against Kubernetes by request rate with our boost: reported either way.

Expected: 1 to 3 hold, 4 holds only for slow starts, 5 fails.

## What came out
Commit `0c06fcf`, raw numbers in [stress-test.json](../simulation/stress-test.json). Means over the 30 cases; CPU against Kubernetes by request rate at 75%, which is late 161.5 s.

| | Late (s) | CPU | Meets the success rule |
| --- | --- | --- | --- |
| Ours as practised | 65.0 | +18.8% | 1 of 30 |
| **Ours, new** | **64.1** | **+14.1%** | 7 of 30 |
| New, but the old 2 s boost | 73.4 | +13.4% | 8 |
| New, but the old trend | 54.4 | +19.4% | 1 |
| No forecast, 20% or 25% always free | 72.7 / 64.7 | +13.1% / +15.5% | 7 / 5 |
| With live stress | 64.5 | +18.6% | 5 |
| Kubernetes by request rate with our boost, 70% or 80% | 87.9 / 113.2 | +11.5% / +1.9% | 10 / 11 |
| New, with 30% too few / too many users expected | 80.6 / 52.6 | +11.8% / +16.4% | 12 / 5 |

1. **Adopted:** 1.5% less late time, 4.6 points less CPU.
2. **The quicker boost stays:** 12.8% less late time, 0.7 points more CPU.
3. **The new forecast replaces the trend:** the trend is late 7.5% longer at the same CPU.
4. **The forecast fails its own bar:** 7.4% with the boost and 9.9% without, where 10% was asked. By start-up time 3.5 to 4.6% with the boost; without it -1% at 5 s, 4% at 15 s, 8.5% at 40 s. (The means over all cases are larger because the lines are drawn through different points.)
5. **Live stress fails:** worse wherever it can be compared (15 to 36%). The perfect reading: +3%, -21% and -5% in three worlds, and more CPU than any setting to compare with in the other two.
6. At the chosen setting no Kubernetes setting uses as much CPU, so there is no comparison. Looked at afterwards: with room for 2 times the average miss, ours is late 18% less than Kubernetes with our boost at the same CPU.

Expected beforehand: 1 to 3 hold, 5 fails, 4 only for slow starts. Right on all but 4, which didn't reach 10% there either.

## Found afterwards, by checking the code before the practice runs
RuFlo's reviewer, Ponytail and EGM (Google's Elephant-Goldfish Model) read the code on the same afternoon, RuFlo the method too. Nothing had run on a cluster yet. Each point was checked again before anything changed:

- **The boost took busy for waiting.** On the cluster we count every request that isn't answered yet, including those being worked on. The test above counted only work that no pod had got to, so it couldn't show what that costs. Now the number that is always being worked on (arrivals a second times the seconds each takes) is left out first.
  In the replay of the shop's requests, which does count both (`clumps.py 6`), the extra CPU falls from 368 to 201 core-seconds a run, below the 311 of the old 2 s boost. Sign-ins then have 0.7 s of poor service instead of 0.4 s; the old boost had 3.2 s. Time spent in other services still counts as waiting.
- **The 4.6 points less CPU may not carry over in full,** for the same reason, and the test above wasn't run again with this change, because it can't see it.
- **A late reading bent the forecast.** The last minute's average took every reading to have lasted as long as the newest one. After a failed reading the average came out far too high for a moment. Fixed. The simulation always reads every 5 s, so its figures don't change.
- **Cost learning is faster in the simulation than on the cluster:** every 15 s there, while the cluster needs about 50 s without a change in the number of pods. During a rush it may hardly learn. The promise "never less than measured" also holds for the recent mix of requests, not for a sudden different one.
- **Running and scoring.** A run that failed twice was skipped quietly and the averages used fewer runs: now everything stops, and no averages are given. One unreadable answer from the cluster could end the night, and a command could hang for ever: both handled. The program works out the pass mark and the poor sign-in seconds itself.
  Ours and Prophet were checked for silence all through a run, Kubernetes' autoscalers only at the end, which could have favoured us: now recorded every five seconds. All 106 finished shop runs stay valid, and the real-traffic verdict recalculates to the same FAIL.
- **Known and left as it is:** right after a pod is removed the boost may still count it for up to 5 s (signs of it after 1 of 69 removals); when traffic falls to exactly nothing the forecast learns from a guess it didn't use; of a checkout's two requests only the second is scored, for every autoscaler alike.
- **Shortened** where nothing changes: shared start-up code, duplicated parsing, unused fields. Eight versions of the method make exactly the same decisions on random traffic before and after, and the simulated test above gives exactly the same file.

## Next
The method has changed after the last practice runs and before any judged run. So it needed [new practice runs](PRACTICE_AGAIN.md) first, which met their mark ([outcome](../pilot/results/shop-again-runs/README.md)): 4.5% more CPU than Kubernetes by request rate on the shop, not the 14% of this simulation. The [judged runs](../pilot/results/judged-shop/README.md) gave 4.4%. Older simulated tests (`next`, `final`, `slowdown`) used the method as it was then; running them again now gives other numbers.
