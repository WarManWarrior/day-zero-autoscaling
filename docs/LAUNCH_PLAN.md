# A launch plan instead of a forecast (31 December 2026)
Why: in the [tuning trials on the shop](../pilot/results/shop-tuning-trials/README.md) our method only tied with the best competitors. In its best version, 35 of
its 50 seconds of poor service fell while only one storefront pod was ready and a second was starting. The forecast asked for that pod about 5 s earlier, and a pod needs
13-14 s. The owner asked for changes that work for any application, use about as much CPU as the other methods, and give clearly less poor service.

**Not run on a cluster. Everything below is simulation or design.** Later the same day its weak spots led to [a better method](METHOD_SEARCH.md), so the practice runs described below won't happen.

## The method now (`DayZeroPolicy.planned`, off unless asked for)
| Part | Worked out from | Same for every application |
| --- | --- | --- |
| **Launch plan.** Each service always keeps enough pods for part of the busiest moment | expected users, what they ask for, measured request costs | 30% |
| On top of current load, enough for the users who can arrive while a pod starts | start-up time, measured before release and updated live | load rises by 0.5% of the busiest moment each second |
| **Frequency weights** (the owner's idea). A kind of request that comes often is believed at once. A rare one is mostly judged by its usual share of all requests | how often each kind comes | weight = n / (n + 20), n = requests expected in 5 s |
| **Look-ahead on the whole crowd.** The trend of all requests together, not of each service, expected to fade | last two readings, start-up time | fades with 10 s |
| Pods count as full at 100%, because the plan already keeps the spare ones, and go after 30 s instead of 60 s | | to be tuned on the cluster like every competitor's setting |

A service that one pod can carry keeps one pod, so most services cost nothing extra. A service that starts slowly keeps more to spare. No service, route or start-up time is named.

**What it needs to know:** the largest number of users expected, and roughly what they do. The other autoscalers aren't told this, so it must be stated with any result.

## How the look-ahead was chosen
The old forecast looked at each service alone, where a few heavy requests look like growth. Read from the whole crowd, the trend is much clearer. In simulation, on the traffic used for choosing,
with the same launch plan and at 5% more CPU than the request-rate autoscaler (pods start in 5 s; the other start-up times rank them alike):

| Look-ahead | Late (s), smooth patterns | Late (s), real 5 s counts |
| --- | --- | --- |
| Request-rate autoscaler, no plan | 62-96 | 139 |
| None | 28 | 83 |
| Straight line, last 2 readings | 12 | 68 |
| Straight line, last 4 or 6 | 20-24 | 73-79 |
| Line that fades (20 or 30 s) | 18-20 | 74-75 |
| Quadratic, exponential | 10-11 | 70, or more than 5% extra CPU |
| Holt's smoothing | 25-26 | 80-81 |
| Largest rises seen so far | 20 | 75 |
| *Perfect knowledge of the future* | | *7* |

- **Smooth patterns flatter every forecast.** They are 30 s averages joined by straight lines, which any trend method can follow. The cluster runs use such patterns too, so a win there must
  be reported with this. The real counts every 5 s ([fine.json](../simulation/fine.json)) are the ones to believe.
- **Curves above the line** (quadratic, exponential) cut late time most, but always wanted more CPU. With pods that start in 15 or 40 s they couldn't stay within 5% extra at any setting.
- **A line that fades** gave most of the gain within the CPU limit, so it is used. Even that is far from perfect knowledge: most sudden rushes give no warning.

## Third version: fixed before its test (31 December 2026)
After two failures on CPU, the method was made cheaper: pods count as full at 100%, are kept for 30 s, and the plan allows for a slightly slower rise. A budget that stops extra pods near the
CPU limit was tried too. It kept to the limit but lost most of the gain where pods start slowly, so it isn't used. About 60 combinations were tried on all the traffic used so far.

The test runs once on traffic nobody has looked at ([fresh.json](../simulation/fresh.json), made by `fine_patterns.py`): real calls every 5 s in 24 other windows of six busy apps, and in 44 windows
of 11 smaller apps. Each has three new made-up applications (seeds 81 and 82), with pods starting in 5, 15 and 40 s. The rule stays the same:

- **It passes** if on all six sets it has at least 30% and at least 10 s less late time than `on_rate` at 75%, with at most 10% more CPU.
- **Each part is worth keeping** (look-ahead, frequency weights) if the method without it is late at least 10% longer at the same CPU, on average over the six sets.
- **More than the plan:** the same 10% against `on_rate` with our plan's smallest number of pods.
- This is the last simulated test. Whatever comes out, the next evidence comes from the cluster.

### What came out: it fails, narrowly, on one set of six
![Late time and CPU in the last simulated test](../simulation/plan.png)

| Traffic, pods start in | Late (s), ours against `on_rate` | CPU | Rule |
| --- | --- | --- | --- |
| Busy apps, 5 s | 96 against 142 (-32%) | +2.7% | passes |
| Busy apps, 15 s | 122 against 208 (-42%) | +5.9% | passes |
| Busy apps, 40 s | 200 against 323 (-38%) | +8.7% | passes |
| Other apps, 5 s | 78 against 115 (-32%) | -2.3% | passes |
| Other apps, 15 s | 115 against 166 (-31%) | +0.7% | passes |
| Other apps, 40 s | 208 against 280 (-25%) | +3.8% | **fails: 30% needed** |

- **CPU stayed within the limit on all six sets.** The service target was missed on one, so by the rule the whole test fails.
- **The look-ahead is worth keeping.** At the same CPU, the method without it was late 34% longer on average.
- **Frequency weights save a little CPU:** about 2%, for 0-7% more late time. They couldn't be compared at the same CPU as the rule asks, because without them the method always used more.
  On the shop's logged traffic, where rare reports and photos caused most of the extra CPU, they saved about 10% but raised late time from 26 to 57 s and from 22 to 39 s. So they trade service for CPU;
  they aren't free.
- **It does more than the plan alone:** at the same CPU, `on_rate` with our plan's smallest numbers was late 50% longer on average. With this small plan those numbers are mostly one pod.
- **A wrong guess hurts.** With 30% too few users expected, it was late longer than `on_rate` on all six sets. With 30% too many, it was late 37-56% less than `on_rate` but used 5-26% more CPU. So the
  expected number of users should be set generously, and this must be reported.

## Next: practice runs on the shop
Twelve runs, about 2 hours 40 minutes, when the owner says so (`python3 tune.py run --plan`, from `shop/study`). Trials, never results. Patterns 6 and 7, each run twice, because one run
says little:

| Autoscaler | Setting | Why |
| --- | --- | --- |
| `planned` | 30% always ready | as in the simulated test. On the shop every service then rests at one pod |
| `planned` | 60% always ready | two storefront, photo and report pods at rest. In simulation on the shop's logged traffic: less late time (35 and 11 s against 57 and 39 s) for 4-7% more CPU |
| `hpa_rate_plan` at 85% | same resting pods as 60% | is it our autoscaler or only the plan? A fair competitor has to be offered it |

**Fixed before the runs:** the setting is chosen by the same rule as every competitor's ([TRIALS.md](TRIALS.md)), from the mean of both runs. The method is worth judging as it is if its mean poor service is at least 30% and
10 s below the best of `hpa_rate` (35 s), `prophet` (28 s) and `hpa_rate_plan`, with at most 10% more CPU than that one. If not, the owner decides what to do. The runs of `hpa_rate` and `prophet` were single ones from the
night before, so this is only a sign.

## Second version and its test (31 December 2026): failed
The plan was then 30% and 0.6%, pods were filled to 90% and kept for 60 s. Test: commit `860d522`, saved as [plan-second.json](../simulation/plan-second.json).

Chosen on the smooth patterns already used (the first 7 new and the 15 older) and on real 5 s counts of three apps, with made-up applications (seeds 21, 22, 31, 41 and 42). About 200 combinations were
tried. `python3 simulation/simulate.py plan` then runs once on six sets it wasn't chosen on: real 5 s counts of four other apps, and the other 10 new patterns, each with new applications (seeds 51 and
52) and pods starting in 5, 15 and 40 s. Those 10 patterns were in the first version's test, and its failure is why the method was changed, so the real counts are the cleaner test.

- **It passes** by the same rule as the first version, on all six sets: at least 30% and 10 s less late time than `on_rate` at 75%, with at most 10% more CPU.
- **Each part is worth keeping** if, at the same CPU, the method without it is late at least 10% longer on average over the six sets: the look-ahead, and the frequency weights.
- **More than the plan:** the same 10% against `on_rate` with our plan's smallest number of pods.

**What came out:** far less late time in all six sets, but too much CPU in four of them. The two real-count sets differ from the ones it was chosen on: their traffic jumps more.

| Traffic, pods start in | Late time | CPU | |
| --- | --- | --- | --- |
| Real 5 s counts, 5 / 15 / 40 s | -59% / -55% / -55% | +17.5% / +19.3% / +21.7% | fails |
| New apps' patterns, 5 / 15 s | -66% / -64% | +2.1% / +5.6% | passes |
| New apps' patterns, 40 s | -65% | +13.9% | fails |

At the same CPU, leaving out the look-ahead made it late 23-85% longer.

## First version and its test (31 December 2026): failed
The settings were chosen on the shop's logged traffic from patterns 6 and 7 and on 30 made-up applications (seed 1, the first 5 patterns), with pods starting in 5, 15 and 40 s. About 60
combinations were tried. The test (`simulate.py plan` at commit `65cac3c`, saved as [plan-first.json](../simulation/plan-first.json)) then ran once, on applications not used before (seeds 12 and 13), with the other 12 new and the 15 older traffic patterns, each
with pods starting in 5, 15 and 40 s: six sets. Those patterns, not those applications, were already used on 30 December to test the CPU fix.

- **It passes** if on all six sets it has at least 30% and at least 10 s less late time than the request-rate autoscaler (`on_rate` at 75%), with at most 10% more CPU.
- **Is it the plan or the autoscaler?** `on_rate` also runs with our plan's smallest number of pods. Ours is better beyond the plan if, at the same CPU, it is late at least 10% less on all six sets.
- **Wrong guess:** 30% fewer and 30% more users expected than come. Reported, not judged.
- One slip to disclose: before this was committed, the program was tried once with 14 other applications (seed 99) on patterns that included the 12 new ones, to see that it runs.
  No setting was changed afterwards.

**What came out:** late time fell by 37-63% on all six sets. CPU was 5-10% higher on the older apps' patterns, which passes, and 12-18% higher on the new apps' patterns, which fails.
At the same CPU, `on_rate` with our plan's smallest number of pods came within 10% of ours on two of the six sets, so most of the gain came from the plan.
