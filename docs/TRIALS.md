# Trial runs on the laptop: plan and tuning rule
Written on 30 December 2026, before the first of these runs. **Trials choose settings. They are never results**, and none of them can count towards a verdict.

| | |
| --- | --- |
| **Application tuned on** | The e-commerce shop (`shop/`, 12 services). The one-service pilot app isn't used |
| **Application checked only** | Train Ticket (`second-app/`, 28 services): does it stay up and fit in memory? No autoscalers are compared on it |
| **Where** | The laptop: k3d cluster `pilot`, one node |
| **When** | From 23:00 IST on 30 December until the owner says stop. A stop lets the current run finish, and the next session goes on from there |
| **Load** | 600 users, first launch, 10 minutes, following real Azure traffic patterns |

## Tuning on the shop
Every autoscaler gets three settings and the same two patterns, so six runs each. The setting is the share of a pod that the autoscaler tries to fill.

| Autoscaler | Settings tried |
| --- | --- |
| `steady`: ours after the CPU fix ([CPU_FIX.md](CPU_FIX.md)) | 0.75, 0.85, 0.95 |
| `steady_reactive`: the same without the forecast | 0.75, 0.85, 0.95 |
| `hpa_rate`: Kubernetes autoscaler on request rate | 0.65, 0.75, 0.85 |
| `hpa_cpu`: Kubernetes autoscaler on CPU | 0.60, 0.70, 0.80 |
| `prophet`: Prophet forecast of CPU, 15 s ahead | 0.60, 0.70, 0.80 |
| `ours`: before the CPU fix, exactly as judged on 29 December | 0.75 only. A reference, not tuned |

**Patterns:** numbers 6 and 7 of the Azure apps that appear during the trace, in the order they were found. Numbers 1 to 5 were judged on 29 December.
Numbers 6 to 17 were also used in the simulation's held-out check. After tonight 6 and 7 can't be used for judging.

**Order:** all 16 runs on pattern 6, shuffled with a fixed seed, then all 16 on pattern 7. `python3 shop/study/tune.py list` prints it.

**Rule for choosing** (the pilot's tuning rule, applied to the shop):
1. Average both patterns. Keep the settings that set aside at most 1.35 times the ideal CPU: what the fewest pods that carry the users of each
   second would take, by the shop's measured costs. If none fits, take the one with the least CPU.
2. Among those, the least poor service wins. Settings within 5 seconds of the best count as equal, and the one with less CPU is taken.
3. If the choice is the lowest or highest setting tried, one more is run 0.10 further out, on both patterns, but never above 0.95. Once for each autoscaler.
4. A run that fails for a technical reason is repeated once. The failed attempt is kept.

**With and without the forecast:** `steady` and `steady_reactive` share their settings, so there are six pairs that differ in nothing else. We'll report the
differences whichever way they go. Six pairs with one run each can't prove an effect.

**What this can't show:** that our method wins. Two patterns and one run per setting are enough to choose a setting, not to compare autoscalers. The ideal
CPU is worked out from our measured costs, and it is the same number for every autoscaler on a pattern. On the runs of 29 December, which we had seen when
writing this, the competitors used 1.0 to 1.35 times the ideal and our unfixed method 1.5 to 1.7. The limit was the pilot's already and wasn't chosen from that.

## Train Ticket check
`second-app/fit.py`, after the shop. Pattern 6, 600 passengers, `steady` with at most 4 copies per service, once with the draft mix of actions and once with
more searches. It records memory, restarts, kills for lack of memory, which services scaled and the share of proper answers. A mix fits if no pod was
killed or restarted and at least 0.5 GB stayed free. If both fit, the search-heavy one is preferred because more services have to scale.

## Running it
```bash
cd shop/study
python3 tune.py run && (cd ../../second-app && python3 fit.py)     # tune.py ends with an error code when it was stopped early
python3 tune.py stop                                              # from another window: finishes the current run, then stops
python3 tune.py report
```
Raw data: `shop/study/trials/tuning/<autoscaler>-<setting>-pattern-<n>/`, with commit, setting, time and machine in `env.txt`. Failed or interrupted attempts
are in `discarded/`. The write-up and graphs go to `pilot/results/shop-tuning-trials/`. Each graph names the application and says that it shows trials.

## Change after the first six trials (31 December 2026, about 01:00 IST)
Written while the first plan was still running, and after seeing its first six runs. The first plan, its rule and its runs stay as they are.

**What we saw on the shop, pattern 6:** the CPU fix saved CPU but gave poor service in two of its three runs.

| Run | Poor service (s) | CPU (core-s) |
| --- | --- | --- |
| Ours before the CPU fix, 75% | 15 | 4,688 |
| Ours, 75% | 30 | 3,763 |
| Ours, 85% | 175 | 3,370 |
| Ours without the forecast, 95% | 150 | 3,112 |

**Why:** in both bad runs the storefront's only pod was completely full for about 100 seconds. Users waiting for slow pages asked for less, so the count at the
front door fell, and our method concluded that one pod was enough. In one run it even removed the second pod. The CPU readings showed the full pod all along,
but the method used them only to learn costs. It's the same blind spot that failed the pilot's release test. The second round's live check was meant for that, and we
had left it out of the CPU fix.

**The change (`relief`):** when a live CPU reading shows all of a service's pods more than 95% full, add one pod and keep it for the usual hold time. The rule is the same for
every application. Before writing it we checked the readings of the six runs: in ours it would have fired only for the storefront in the two bad runs.
In simulation on made-up applications it cut the time short by 20% for 6% more CPU. It hasn't run on a cluster.

**Extended at about 07:00 IST,** after 37 trials and before any `relief` run. The first plan's 32 runs were finished: the ordinary request-rate autoscaler had about
35 s of poor service at 75% and 85%, and our fixed method at least 50 s at every setting, although some of them used less CPU. Full pods weren't the only cause:

- **Learning lowered the costs too far.** For reports it ended at about half the measured cost. A request does cost less CPU while the pods are half empty, but pods have to be planned for
  when they are busy. Putting the learned costs into the simulation reproduced most of the real drop in CPU, to within 8% at settings from 65% to 85%. So `relief` lets learning raise costs, never lower them.
- **Pods were removed too soon.** We kept them for three start-ups, about 27 s, while the other autoscalers keep them for 60 s. In the run we looked at second by second (75%, pattern 7), poor service
  began right after a removal several times. `relief` keeps them for 60 s too.

In simulation on the traffic logged in these trials, `relief` at 85% had 20-30 s short for about 4,060-4,320 core-s, and the request-rate autoscaler 46 s for 4,070. The simulation overstates
the shortage of the request-rate autoscaler (46 s against 28 s in the real runs), so the real runs have to decide.

**Added trials:** `relief` and `relief_reactive` (without the forecast), at 75%, 85% and 95% on patterns 6 and 7: 12 runs, about 2 hours 40 minutes, after the first plan is finished
(`python3 tune.py run --added`). The same rule chooses their setting. If `relief` does better than `steady`, it becomes the method for the judged runs.

**To disclose with any later result:** our method was changed after seeing trials on these patterns and gets more trial runs than each competitor. That is one
more reason to judge only on patterns that nobody has tuned on. Runs 1 to 3 of the first plan were also disturbed: Windows was short of memory during runs 1 and 2, and its own
background work took CPU in run 3. They stay in the tuning and are repeated afterwards as a check. If a repeat would change a choice, that choice is reported as unsettled.

## Outcome (31 December 2026)
All 54 shop runs were valid at the first attempt, and the three repeats and both Train Ticket checks were done. Tables and graphs: [shop](../pilot/results/shop-tuning-trials/README.md),
[Train Ticket](../pilot/results/train-ticket-check/README.md).

- **Settings chosen:** ours corrected 95%, and 85% without the forecast. Ours with only the CPU fix 65%, and 75% without the forecast. Kubernetes on request rate 85%, on CPU 50%, Prophet 50%.
- **`relief` or `steady`?** With the forecast, `relief` did no better (68 s against 58 s), so by the rule above it doesn't become the method. Without the forecast it did much better (25 s against 68 s).
  That version wasn't named in the rule, so using it was a new decision. The owner chose to improve it once more first: [the launch plan](LAUNCH_PLAN.md).
- **The forecast** didn't help in these trials.
- **The three repeats** changed no choice, but one pair of identical runs differed by 110 seconds. Judged runs need repeats of each pattern.
- **Train Ticket** stays up with 600 passengers in both mixes, with about 1 GB of memory to spare in the heavier one.
