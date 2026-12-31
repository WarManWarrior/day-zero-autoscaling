# Fixing the weak spots before the laptop runs (31 December 2026)

The owner asked for the known weak spots to be fixed, and for the problems and the fixes to be questioned, before anything runs on the laptop. This page says what was questioned, what changed and how it was tested.
**The replay uses the pilot's saved data. Everything else here is simulation. Nothing on this page is a cluster result.**

## 1. A pod does less work when more pods run
The owner's idea: costs were measured on one pod, so count on less from each pod as their number grows.

**Is it the real cause?** Yes, for the pilot's failed update (small test app, `pilot/app`). Its load tests, in requests per second for each pod:

| Pods running | 1 | 2 | 4 | 8 | 12 |
| --- | --- | --- | --- | --- | --- |
| Version 1 | 388 | 402 | 362 | 284 | |
| Version 2, the heavier one | 248 | 248 | 231 | 175 | 157 |

The pilot's live runs show the same, whichever autoscaler ran: on version 2 a request took 1.35 times the CPU measured in the sandbox with 5 pods, 1.51 with 7, 1.59 with 8 and 1.64 with 12.

**What we don't know.** In the load tests every pod was full, so more pods also meant a busier machine. The cause may be the machine and not the number of pods. On one laptop that makes little difference for one service. For an application
with many services, or a cluster with several machines, it does. The laptop runs start with a test that separates the two.

**What changed.** Before release, each service is measured with several pods under load (`cpu_factor` in its costs file). `DayZeroPolicy.seeded` works out how many pods the busiest moment it plans for needs, and never counts on more work per pod than they
do then. If still more pods are needed, it counts on less again. The CPU top-up uses the same figure.

**A simpler alternative was tried.** Changing the figure with every pod, exactly as measured, did no better than one figure taken at the busiest moment, and a little worse when the whole machine slows down. So the method uses the single figure as a floor.

**Replay on the pilot's saved requests**, five runs each (arithmetic, not a run: it shows what the method would have asked for, not what would have happened next):

| | Needed | Pilot's method | Newest method, one-pod costs | Newest method, with this fix | The same, using only version 1's slowdown |
| --- | --- | --- | --- | --- | --- |
| First launch | 4 | 5 | 4 | 4 to 5 | 4 to 5 |
| Heavier update | 8 | 7 | **6** | 8 to 9 | 8 to 9 |

Without the fix, the newest method would have failed the update by more than the pilot did. The last column matters most: the slowdown measured on the old version was enough to get the new version right. Both versions ran on the same laptop.

## 2. Fewer users than planned
Expecting 30% too many users put CPU over the limit in two of six simulated sets (up to +18.5%).

**Is it the real cause?** Partly. Both cases had pods that take 40 s to start, where CPU was near the limit even with the right number. So the estimate and the CPU use needed fixing.

**What changed.** The method plans for 80% of the users expected. Planning for too few costs little, because the plan grows as soon as more come. Planning for too many costs CPU as long as the service runs. Letting the plan fade when users don't come was also tried. It helped less and was left out.

## 3. Found by questioning the rest
An independent review (RuFlo's reviewer) went through the method, the code and the simulation. These points changed something:

- **The simulated users never waited.** Real users who wait for a slow page ask for less, so an autoscaler that serves them badly also uses less CPU. The simulation ignored that, which flattered our CPU figures. Its users now wait, as in our load generator (3 s between requests).
- **The newest method had lost the alarm for full pods** that did best in the [shop trials](TRIALS.md). It is back, and a pod counts as full only when it uses its largest top-up.
- **Two hand-picked numbers became one.** Spare room was 3.5 times the average miss at launch and 2.2 times while running. It is now 2 for both.
- **The extra CPU was assumed to be fully useful.** The test below also tries it at half its worth.

These held up: costs are not corrected twice, the number of pods always has one answer, and the lead over plain Kubernetes stays when Kubernetes gets other settings.

## The test, fixed before it ran
`python3 simulation/simulate.py slowdown`, run once, on [windows](../simulation/slowdown.json) of the Azure trace that overlap none used before (16 of two busy apps, 75 of fifteen others). They are quiet ones (from 700 and 200 calls), because few busy windows are left. Each gets new
made-up applications (seeds 121 and 122). Users wait 3 s between requests. Pods start in 5, 15 and 40 s. Three worlds: pods don't slow each other down; a service slows down with its own pods as measured on the laptop; the whole machine slows down as it gets busier, by up to 42%.

- **It passes in a world** if on all six sets it has at least 30% and 10 s less late time, with at most 10% more CPU, than the better of two request-rate autoscalers at 75%: one with a target from a single pod, one with a target from pods under full load.
- **Fix 1 is worth having** if one-pod costs meet that rule on fewer sets.
- **Fix 2 works** if the rule is also met on all six sets with 30% too many and with 30% too few users expected.
- **Preparing before launch is worth having** if Kubernetes with the reset target and the same top-up, but without our launch pods, is late at least 10% longer at our CPU, on average.
- **Our autoscaler adds something beyond the preparation** if Kubernetes that also gets our launch pods is late at least 10% longer at our CPU, on average.
- Reported without a rule: slowdown measured half as large and half as large again, no request weights, no alarm, planning for everyone expected, top-up at half its worth.

**Expected, from development traffic:** a pass on most sets, with misses most likely for pods that start in 40 s and in the world where the whole machine slows down. The last question is open: on one development set Kubernetes with everything of ours was level with us or better.

## What came out
![Late time in the third simulated test](../simulation/slowdown-test.png)

Commit `45a34b8`, run once, raw numbers in [slowdown-test.json](../simulation/slowdown-test.json). Between writing the rule and running the test, one detail was changed on old traffic: the single figure for work per pod now belongs to the busiest moment the method plans for, not to all expected users.

| Question | Answer | Numbers |
| --- | --- | --- |
| Does the method pass? | **Yes, in all three worlds, 18 of 18 cases** | 39-67% less late time than Kubernetes by request rate, CPU from -6.3% to +7.6% |
| Is counting on less work per pod worth having? | **Yes** | With one-pod costs it passes 12 of 18. All six misses are in the world where the whole machine slows down |
| Is a wrong number of expected users solved? | **No, not fully** | 30% too many: 16 of 18, with CPU +12.0% and +13.0% in the misses. 30% too few: 14 of 18, late time 10-29% lower instead of 30% |
| Is preparing before launch worth having? | **Yes** | Kubernetes with the top-up but without our launch pods is late 98%, 66% and 31% longer at our CPU |
| Does our autoscaler add something beyond the preparation? | **Only where the machine doesn't slow down as a whole** | Kubernetes with our launch pods and top-up is late 86%, 51% and 6% longer. The last is below the 10% asked |

The three numbers in a row are for: no slowdown, slowdown by a service's own pods, slowdown of the whole machine.

**What to take from it**
- **Slow-starting pods are where we are weakest.** When pods take 40 s to start, Kubernetes with our launch pods and top-up beats us in five of six cases, by 5% to 36%. It was given the larger launch count of the earlier method, which plans for everyone expected. Five of the six misses with
  a wrong number of users are also at 40 s.
- **Planning for 80% is a trade, not a gain.** Planning for everyone cuts late time by another 4-15% on average for 1-3% more CPU, but goes over the CPU limit in two of 18 cases. We keep 80%, because it was fixed before the test and meets the rule everywhere when the estimate is right.
- **The slowdown has to be measured well.** If the whole machine slows down and the measurement finds only half of it, the method passes one of six cases. If it finds half too much, three of six. So the laptop session starts with this measurement.
- **The request weights** save about 2% CPU and don't change late time (under 1%). They stay because the owner wants them and they cost nothing, but the paper can't claim they make the difference.
- **The alarm for full pods** made no difference here. It stays as protection against costs that are wrong, which this simulation mostly doesn't have.
- With a top-up worth half as much, the method passes 17 of 18.

Nothing was tuned after this test, and these windows can't be used again.
