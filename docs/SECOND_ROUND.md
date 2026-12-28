# Second round: proposed design (28 December 2026)

**Status: a proposal, revised after a review. Nothing here has been built or run.** The success rule and number of runs wait for the
owner's confirmation. The [pilot's result](RESULTS.md) stands whatever comes out of this round, and the two sets of runs are never pooled.

## Question
The pilot's method ran one pod too few after the costlier release, because its costs came from a pod running alone. Do costs measured with
several pods running, with a check against live CPU as a safety net, fix that without losing the gain at first launch?

## What changes in the method
### 1. Costs that depend on the number of pods
- Before release, run each version with 1, 2, 4, 8 and 12 pods under the planned request mix, and measure CPU per request at a load the pods
  can carry. The load at which it is measured is written down, because CPU per request also changes with load.
- Cost of a route with *n* pods = its sandbox cost x (measured CPU per request with *n* pods / what the sandbox costs predict for
  the same mix). Counts in between use straight lines. This also corrects the one-pod costs, which were 9-12% too low for the pilot's mix.
- The controller asks for the smallest *n* that covers the demand priced at *n*. Limits, tolerance and hold time stay as they are.

This is a load test before release, not only a sandbox measurement. The paper has to say so.

### 2. A check against live CPU
- **Pods with room to spare:** every 15 s, compare CPU used per *completed* request over the last minute with the prediction. If it is over 15%
  higher, raise the costs by that ratio, up to 2 times. Never lower them.
- **Full pods:** a full pod cannot use more CPU, so the comparison hides a shortage. If pods average over 95% of their CPU limit for 30 s,
  ask for one more pod, and repeat while it lasts.
- It ignores readings from 30 s after any change in pods, and starts again at each release.

The second part matters most. In the four pilot releases that went wrong, every settled CPU reading was at the limit, so a check that only
looked at pods with spare CPU would never have acted.

## What is compared
| Autoscaler | First launch | Release | Role |
| --- | --- | --- | --- |
| **Ours: new costs and live check** | yes | yes | **our method** |
| Ours: new costs only | yes | yes | shows what the check adds |
| Ours: pilot's costs, tuned again | yes | yes | shows whether more spare room alone would do |
| Ours: pilot's costs and live check | | yes | shows whether the check can rescue wrong costs |
| Ours: new costs and live check, no forecast | yes | | shows what the forecast adds, at the same setting |
| HPA on CPU | yes | yes | competitor |
| HPA on request rate, v1 target kept | yes | yes | competitor |
| **HPA on request rate, target reset for v2** | same as above | yes | competitor |
| Prophet | yes | yes | competitor |

**The reset request-rate HPA is the important competitor.** The new measurements show what a v2 pod can carry with 8 pods running, and
an ordinary autoscaler can use that number too. Its target is a tuned share of that figure and is switched when v2 is deployed. If
it matches ours at the release, measuring before release is what matters and our controller adds little there.

## Tuning
| Autoscaler | Settings tried |
| --- | --- |
| Ours, new costs | Three fill targets, 0.05 apart. The middle one is the lowest that asks for one pod more than needed when the pilot's logged rates are replayed. Worked out after measuring costs and before any tuning run |
| Ours, pilot's costs | Fill 0.65, 0.75, 0.85 |
| HPA on CPU | 60, 70, 80% |
| HPA on request rate | 65, 75, 85% of one v1 pod's capacity |
| The same, reset for v2 | 75, 85, 95% of a v2 pod's capacity with 8 running; release only |
| Prophet | CPU target 60, 70, 80%, looking 15 s ahead. The pilot tuned only how far ahead it looks |

- One first launch (seed 201) and one release (seed 202) per setting. The pilot tuned on first launch only, which hid the weakness that made it fail.
- The choice: least average time short among settings within 1.35 times the ideal CPU in **each** situation. Ties within 5 s go to less CPU;
  if none fits, the least CPU. The ideal must be worked out from v2's capacity at the release, which the pilot's code doesn't do.
- The versions with the live check and without the forecast use the setting chosen for "new costs only".

A [first replay](../prior/second_round_replay.py) shows why the setting has to be tuned again. With costs that rise with the
number of pods, the pilot's 0.75 would ask for 11 pods at the release, where 8 are enough. That is arithmetic using the pilot's load
tests, not a result.

## Proposed success rule
The pilot's rule, unchanged. In **both** situations, against the competitor with the lowest average time short:
1. at least 30% and at least 10 s less time short;
2. at most 10% more CPU;
3. less time short in all 5 pairs, on seeds 11 to 15.

The near-miss rule also stays: five more seeds, once, and then 9 wins out of 10. First launch remains the main claim, and each
situation's result is reported whatever the overall verdict.

**Said in advance:** the release half may be out of reach. The reset HPA has the same information as ours. If it is short for under 10 s,
nobody can beat it by 10 s. That would be reported as a fail, and the rule doesn't change.

## Keeping the measurement apart from the judging
- The controller's costs and the judge's capacities both come from load tests with several pods. They are measured in separate sessions, and the
  controller's are committed first.
- Capacities are measured again for this round, because the laptop's speed drifts.
- The two are then compared once and the difference is reported. Neither is adjusted to match the other.
- The verdict is also given with capacities 5% lower and higher.

## Before any run
- Write down what we expect from each autoscaler, as before the pilot.
- Replay the finished controller on the pilot's logs, to check that the live check acts when pods are full and stays quiet otherwise.
- Repeat the noise check (limit 10%) and the interference check (limit 5%). The second failed twice before the pilot. If it fails again, the
  results carry the same warning.
- Record a new hour of history for Prophet. The pilot's rule for rejecting runs applies unchanged.

## What is new, and what isn't
A short search, not a systematic review, found the parts in earlier work:
[Jindal et al.](https://research.spec.org/icpe_proceedings/2019/proceedings/p25.pdf) (ICPE 2019) load-test a microservice at several replica counts to
find its capacity, and [Slant](https://arxiv.org/html/2610.38778) corrects staging measurements with production feedback. Neither
part can be claimed as new. No source was found that joins them for a service's first minutes, but that needs a proper search first.
The slowdown may also belong to this one laptop, so the main study needs a second kind of machine.

## Time on the laptop
From the pilot's timings, a first launch takes about 14 minutes and a release about 19, rests included.

| Part | Runs | Time |
| --- | --- | --- |
| Costs, capacities, history, noise and interference | | about 8 hours (a guess) |
| Tuning | 33 | about 9 hours |
| Comparison, 5 pairs | 75 | about 21 hours |
| Comparison, 10 pairs instead | 150 | about 41 hours |

The campaign can stop between runs, so this can be spread over several nights.
