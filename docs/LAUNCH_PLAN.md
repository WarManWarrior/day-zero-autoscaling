# A launch plan instead of a forecast (31 December 2026)
Why: in the [tuning trials on the shop](../pilot/results/shop-tuning-trials/README.md) our method only tied with the best competitors. In its best version, 35 of
its 50 seconds of poor service fell while only one storefront pod was ready and a second was starting. The forecast asked for that pod about 5 s earlier, and a pod needs
13-14 s. The owner asked for changes that work for any application, use about as much CPU as the other methods, and give clearly less poor service.

**Not run on a cluster. Everything below is simulation or design.**

## What changed (`DayZeroPolicy.planned`, off unless asked for)
| Change | Worked out from | Same for every application |
| --- | --- | --- |
| **Launch plan.** Each service always keeps enough pods for 60% of the busiest moment | expected users, what they ask for, measured request costs | 60% |
| On top of current load, enough for the users who can arrive while a pod starts | start-up time, measured before release and updated live | load rises by 0.6% of the busiest moment each second |
| **Steadier counting.** Demand is averaged over as few readings as make chance small, up to 60 s, plus half a standard deviation | request costs and rates | the two limits |
| No forecast | | |

A service that one pod can carry keeps one pod, so most services cost nothing extra. A service that starts slowly keeps more to spare. No service, route or start-up time is named.

**What it needs to know:** the largest number of users expected, and roughly what they do. The other autoscalers aren't told this, so it must be stated with any result.

## Fixed before the test (31 December 2026)
The settings were chosen on the shop's logged traffic from patterns 6 and 7 and on 30 made-up applications (seed 1, the first 5 patterns), with pods starting in 5, 15 and 40 s. About 60
combinations were tried. `python3 simulation/simulate.py plan` then runs once, on applications not used before (seeds 12 and 13), with the other 12 new and the 15 older traffic patterns, each
with pods starting in 5, 15 and 40 s: six sets. Those patterns, not those applications, were already used on 30 December to test the CPU fix.

- **It passes** if on all six sets it has at least 30% and at least 10 s less late time than the request-rate autoscaler (`on_rate` at 75%), with at most 10% more CPU.
- **Is it the plan or the autoscaler?** `on_rate` also runs with our plan's smallest number of pods. Ours is better beyond the plan if, at the same CPU, it is late at least 10% less on all six sets.
- **Wrong guess:** 30% fewer and 30% more users expected than come. Reported, not judged.
- One slip to disclose: before this was committed, the program was tried once with 14 other applications (seed 99) on patterns that included the 12 new ones, to see that it runs.
  No setting was changed afterwards.
