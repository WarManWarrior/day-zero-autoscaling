# Tuning trials on the e-commerce shop, 30-31 December 2026
**Application:** the e-commerce shop (`shop/`, 12 services). **Load:** first launch, up to 600 users, Azure traffic patterns 6 and 7. **Place:** the laptop, one node.

**These are trials. They chose settings and changed our method, so they are not results**, and nothing here shows that one autoscaler is better than another. Plan, rule and
the change made on the way: [docs/TRIALS.md](../../../docs/TRIALS.md). Raw data: [shop/study/trials/tuning](../../../shop/study/trials/tuning). Every run: [runs.csv](runs.csv).

## What we learned
1. **The CPU fix alone wasn't good enough.** It cut our CPU by 25%, but poor service rose from 15 to 58 seconds in 600, worse than all three competitors.
2. **The corrected method is level with the best competitors.** It has 25 s of poor service without the forecast. Prophet has 28 s for the same CPU, and Kubernetes on request rate has 35 s for 7% less.
   The success rule asks for 30% less poor service than the best competitor, and this is about 9% less.
3. **The forecast didn't help.** With it, poor service was lower in 4 of 14 pairs, equal in 3 and higher in 7. It used more CPU in 10 of the 14.
4. **Tuning mattered most for the competitors.** Prophet went from 80 s at the target used in the pilot (70%) to 28 s at 50%. Earlier comparisons on the shop used untuned settings, and that favoured us.
5. **What is left is sudden rushes.** Of the corrected method's 50 seconds over both patterns, 45 fall in the two rushes of pattern 7, where hundreds of users arrive
   within 15-60 seconds and a new pod takes about 13. Every autoscaler struggled there. Our unfixed method handled the second rush well, by holding far more pods.

![Every autoscaler at its chosen setting](compared.png)

| Autoscaler | Setting | Poor service (s), patterns 6 and 7 | Mean | CPU (core-s) | Times the ideal |
| --- | --- | --- | --- | --- | --- |
| Ours, corrected, no forecast (`relief_reactive`) | 85% | 5, 45 | 25 | 3,973 | 1.32 |
| Prophet | 50% | 10, 45 | 28 | 4,000 | 1.33 |
| Kubernetes, request rate | 85% | 15, 55 | 35 | 3,681 | 1.23 |
| Kubernetes, CPU | 50% | 20, 80 | 50 | 3,743 | 1.24 |
| Ours, CPU fix (`steady`) | 65% | 25, 90 | 58 | 3,827 | 1.27 |
| Ours, CPU fix, no forecast (`steady_reactive`) | 75% | 45, 90 | 68 | 3,536 | 1.18 |
| Ours, corrected (`relief`) | 95% | 45, 90 | 68 | 3,789 | 1.26 |
| Ours before the CPU fix (`ours`), not tuned | 75% | 15, 15 | 15 | 5,130 | 1.71 |

![What each setting costs and gives](settings.png)
![With and without the forecast](forecast.png)
![Every chosen setting over time](over-time.png)

## Limits
- One run per setting and pattern. Differences of 5-10 seconds can be chance.
- Our method was changed after seeing these patterns, and it had 28 tuning runs in four versions. Each competitor had 8. Judged runs need patterns nobody has tuned on.
- "Corrected" is three changes at once: pods kept for 60 s, learned costs never below the measured ones, and one more pod when all pods are full. The last one never acted in these
  12 runs. The trials can't say how much each of the other two contributed.
- The rule allows one step beyond the settings first tried. Prophet and Kubernetes on CPU ended on their lowest setting, so an even lower one might do better.
- `steady_reactive` at 65% missed the CPU limit by a hair (1.3501 against 1.35). The rule was applied as written.
