# Less CPU, for any application (30 December 2026)

**Status, 31 December 2026: tried on the shop in [tuning trials](../pilot/results/shop-tuning-trials/README.md). The CPU fell by 25%, but service got clearly worse, so the fix was
corrected ([how](TRIALS.md#change-after-the-first-six-trials-31-december-2026-about-0100-ist)). What follows is the fix as first written, from saved data and simulation. None of it is a result.** Everything here is off
unless asked for. The pilot and the shop's first launch stand as they were; replaying 28,940 of their decisions gives the same answers.

The owner asked for fixes that work for any application, not only the shop. So nothing in the autoscaler names a service or a route. What
differs between applications is their costs file, and how HAProxy names the actions users take.

## What went wrong on the shop
Our method set aside 21% more CPU than the best competitor. 87% of that went to rare, heavy requests. A few of them arriving together looked
like growth, and the 60 s hold then kept the pods that the highest of these jumpy counts had asked for.

## The CPU fix (`DayZeroPolicy.steady`, `--steady`)
| Change | Why |
| --- | --- |
| A rise is measured over two readings against the two before, not one against one | Chance evens out |
| It must be larger than chance explains (2 standard deviations of random arrivals) | One extra heavy request isn't a trend |
| It is expected to fade (20 s), not to continue in full until the new pod is ready | A straight line overshoots |
| Pods that only the forecast wanted go soon after they are ready if demand hasn't followed | A wrong guess costs seconds, not a minute |
| Pods that demand wanted stay for three start-up times | A slow starter keeps spare pods longer than a quick one |
| Pods are filled to 85%, not 75% | To be tuned again on the cluster, like every competitor |

In [simulation](../simulation/README.md), on traffic and applications it wasn't tuned on, extra CPU fell from about 50% to 11% and 9%. The limit
is 10%, so **it narrowly failed the test set for it beforehand** on one of the two sets.

## Does the forecast help?
**Not reliably.** With everything else equal, and at the same CPU, it cut late time by 1% and 11% on the two held-out sets. On the shop's real
runs the version without a forecast also did as well. The gain at launch comes from knowing what each request costs. The paper shouldn't claim
more for the forecast unless new cluster runs show it, so both versions stay in the trial runs at the same fill target.

## Learning costs from live CPU (`CostLearner`, `--learn-costs`)
It starts from the costs measured before release, so it works from the first request. Then it compares the CPU really used with the prediction
and corrects each kind of request, up or down, by at most a factor of two. It is a Kalman filter; there is no training and nothing to set per app.

On the pilot's real CPU readings the measured costs were 30% off, and the learned ones 5%. Limits:
- It learns only while the same pods have been ready for 50 s, so not during the first rise, when it would matter most.
- Routes whose shares never change can't be told apart. The total is still right.
- Completely full pods can't show that a cost is higher than expected. The second round's live check covers that case.
  **Update, 31 December:** the first trials on the shop showed that leaving it out was a mistake: a full storefront pod went unnoticed for 100 s. [What changed](TRIALS.md#change-after-the-first-six-trials-31-december-2026-about-0100-ist).

## Memory
The costs file can now hold how much memory each request takes and for how long. Pods needed for memory = rate x memory x time held / the memory
one pod has free. **The scarcer of CPU and memory decides.** That is the owner's rule from 30 December: any shortage adds pods, and pods go
only when nothing needs them.

- **Weights** for each metric were suggested. In simulation equal weights left services short for 526 s against 140 s, because idle CPU hides a memory
  shortage in an average. Weights that adapt came close to our rule but were still worse (176 s). So there are no weights.
- **Adding a pod whenever requests are slow** cut shortage from 140 to 126 s for 7% more CPU, and from 120 to 89 s for 12% more where only
  CPU matters. It isn't used, because CPU is what we failed on.
- **Live memory is recorded, not acted on.** Python and Java keep memory after a request ends, so pods added for it would never go.
- The time held must be measured in a busy pod. In a pod working alone it is too short.
- The shop wouldn't have needed this: HAProxy gives a photo or report pod at most two at once, and they fit. Its costs file has no memory yet.

## Which metrics are used
| Metric | Before | Now |
| --- | --- | --- |
| Requests arriving, including those queued | decides | decides |
| Pod start-up time, learned as pods start | decides | decides |
| CPU | measured before release | also learned live |
| Memory | measured on the shop, unused | can decide; each pod's use is recorded in every new shop run (`use.csv`) |
| Response time (p95, p99), slow and failed requests | judged or reported | the same. Not used to decide |
| Restarts for running out of memory | in the saved pod states | the same |

## Using it on another application
1. Put HAProxy, or anything that reports its counters in the same format, at the front door.
2. Measure what each action costs in every service, and write the costs file (`shop/study/costs.json` shows the format).
3. Run `shop/study/scaler.py steady --costs ... --namespace ... --front-door ... --max-pods ... --metrics-url ...`

Step 2 is still done by programs written for the shop (`shop/measure.py`). It is the largest piece of work left for a new application.

## Before any judged run
Short trials on the laptop, thrown away afterwards, tune the fill target of every autoscaler equally. Then the rule and new traffic patterns are
fixed in writing. The five shop patterns can't be used again: this fix was made by looking at them.
