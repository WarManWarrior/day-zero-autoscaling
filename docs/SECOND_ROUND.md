# Second round: proposed design (28 December 2026)

**Status: a proposal. Nothing here has been built or run.** The success rule and number of runs wait for the owner's confirmation. The
[pilot's result](RESULTS.md) stands whatever comes out of this round, and the two sets of runs are never pooled.

## Question
The pilot's method ran one pod too few after the costlier release, because its costs came from a pod running alone. Do costs measured with
several pods running, and then a check against live CPU, fix that without losing the gain at first launch?

## What changes in the method
1. **Costs that depend on the number of pods.** Before release, run each version with 1, 2, 4 and 8 pods under the planned request mix and
   record how much CPU a request takes and how much one pod carries. The controller fills in the counts between by straight lines
   and picks the smallest number of pods that can carry the expected demand at that number.
2. **A check against live CPU.** Every 15 s (as often as the CPU readings arrive), compare the CPU used with what the costs predict,
   averaged over the last minute, and scale the costs by the ratio.
   - It is used only while pods have spare CPU. Full pods stop using more, which would hide a shortage.
   - It is limited to between 1 and 2 times the measured cost, so it can add pods but never remove them.
   - It starts again from 1 at each release.

These details are fixed before any tuning run. A change after that starts another round.

## What it is compared with
| Autoscaler | First launch | Release | Counts in the rule as |
| --- | --- | --- | --- |
| **Ours, both changes** | yes | yes | our method |
| Ours, first change only | yes | yes | reported only |
| Ours, as in the pilot | yes | yes | reported only |
| HPA on CPU | yes | yes | competitor |
| HPA on request rate, target kept from v1 | yes | yes | competitor |
| **HPA on request rate, target reset for v2** | same as above | yes | competitor |
| Prophet | yes | yes | competitor |

**The added competitor is the important one.** Measuring with several pods shows what a v2 pod can carry, and an ordinary
request-rate autoscaler can use that number too. If it does as well as ours at the release, measuring before release is
what matters and our controller adds little there. It makes the test harder for us, and a reviewer would ask for it.

The pilot's method is run again, instead of reusing its numbers, because the laptop's speed drifts.

## Tuning
- Three settings for each of five autoscalers: ours with both changes, ours with the first only, HPA on CPU, HPA on request
  rate, and Prophet. The pilot's method keeps 0.75. The reset target uses the share chosen for HPA on request rate.
- **One first launch and one release per setting.** The pilot tuned on first launch only, which could not show the weakness that made it fail.
- The pilot's way of choosing stays: least time short among settings within 1.35 times the ideal CPU, now averaged over both situations.
- Seeds 201 and 202. No seed from the pilot or its tuning is used again.

## Proposed success rule
The pilot's rule, unchanged. In **both** situations, against the competitor with the lowest average time short:
1. at least 30% and at least 10 s less time short;
2. at most 10% more CPU;
3. less time short in all 5 pairs, on seeds 11 to 15.

The near-miss rule also stays: five more seeds, once, and then 9 wins out of 10. First launch remains the main claim, and each
situation's result is reported whatever the overall verdict.

## Before any run
- Measure costs with several pods, then compare the predicted need with the fixed-pod load tests at 1, 2, 4 and 8 pods. If they differ by more
  than 10%, stop and find out why. The load tests are used for this check and for judging, and never given to the controller.
- Write down what we expect to happen, as before the pilot.
- Repeat the noise check (limit 10%) and the interference check (limit 5%). The second failed twice before the pilot. If it fails again, the
  results carry the same warning.
- Look for earlier work that measures costs at several pod counts. Load-testing at several counts is common, so the
  measurement alone may not be new.

## Time on the laptop
From the pilot's timings, a first launch takes about 14 minutes and a release about 19, rests included.

| Part | Runs | Time |
| --- | --- | --- |
| Costs, noise and interference checks | | about 3 to 4 hours |
| Tuning | 30 | about 8 hours |
| Comparison, 5 pairs | 65 | about 18 hours |
| Comparison, 10 pairs instead | 130 | about 36 hours |

The campaign can stop between runs, so this can be spread over several nights.
