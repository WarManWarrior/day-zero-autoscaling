# E-commerce shop, first launch, 600 users with real traffic patterns (28-29 December 2026)

**Our method failed the rule we fixed beforehand, because of CPU.** It gave the best service of the methods in the rule, with 63% less poor service than the
best competitor. But it set aside 21% more CPU, where the rule allows 10%, and it lost on one of the five patterns, where the rule wants all five.

25 runs on the 12-service [shop](../../../shop/README.md): five autoscalers x five Azure traffic patterns, up to 600 users, first launch only.
These are early results: no autoscaler was tuned for the shop. The [design, scoring and rule](../../../docs/REAL_TRAFFIC.md) were committed before the first run.

| Autoscaler | Poor service, seconds of 600 | On patterns 1 to 5 | CPU set aside (core-s) | p95 reply, mean of runs | Failed requests |
| --- | --- | --- | --- | --- | --- |
| **Ours** | **11** | 20, 5, 5, 15, 10 | 4,941 | 58 ms | 6 of 335,678 |
| Ours without the forecast (not in the rule) | 9 | 0, 10, 5, 25, 5 | 4,783 | 38 ms | 4 of 335,688 |
| HPA on request rate (best competitor) | 30 | 5, 30, 50, 45, 20 | 4,084 | 119 ms | 21 of 333,210 |
| Prophet | 87 | 30, 90, 110, 105, 100 | 3,825 | 435 ms | 443 of 328,265 |
| HPA on CPU | 147 | 80, 195, 180, 180, 100 | 3,234 | 1,369 ms | 2,039 of 317,489 |

| The rule, against the best competitor | Needed | Got | |
| --- | --- | --- | --- |
| Less poor service | 30% and 10 s | 63% and 19 s | met |
| Extra CPU | at most 10% | 21% | **not met** |
| Patterns won | all 5 | 4 | **not met** |

![Poor service and CPU, every run](summary.png)

## Why it cost more CPU
![CPU set aside in each service](cpu-by-service.png)

Reports, photos and sign-ins account for 87% of the extra CPU. They are few and heavy: one report more or less in 5 seconds changes our estimate of the demand a lot,
and pods added for a short burst stay for a while. On pattern 1 our method went from 3 photo pods to 7 and back to 2 within about a minute, just before the
peak. It lost that pattern to HPA on request rate, 20 s against 5 s.

## What else it shows
- Counting demand by its measured cost was enough here. The version without the forecast did as well as ours with slightly less CPU. It also aims for emptier pods (65% full
  against 75%), so this doesn't separate the forecast's effect. In the pilot the forecast version was better at first launch.
- Prophet and HPA on CPU used less CPU than ours and gave poor service 8 and 13 times as long.
- "We beat the base paper" would be wrong: Prophet here is our own rebuild of its forecasting idea, one per service, without its capacity sharing.

## Every run over time
![Users, pods and poor service in every run](over-time.png)

## Checks
- All 25 runs worked at the first attempt. None was rejected or repeated.
- A separately written calculation from the raw files gave the same poor seconds for every run, and CPU figures within 0.2%.
- Other programs on the laptop used over 5% of its CPU in 2 of 1,890 samples: Windows Disk Cleanup during HPA on request rate, pattern 2, and Office's updater
  during ours, pattern 3. Those runs stand.
- Limits are in the [design](../../../docs/REAL_TRAFFIC.md): one laptop, our own shop and mix of actions, waiting users, and five patterns. The costs' correction for load was settled
  after some trials, before any judged run. Those trials used pattern 4, which is also one of the five judged patterns.

## Every run, in order
| No. | Load started (IST) | Autoscaler | Azure pattern | Poor service | CPU set aside | p95 reply | Failed | Requests | Raw data |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 28 Dec 22:15 | Ours without the forecast | 1 | 0 s | 4,197 | 34 ms | 0% | 46,821 | [data](../../../shop/study/runs/reactive_costs/1) |
| 2 | 28 Dec 22:27 | Ours | 1 | 20 s | 4,425 | 93 ms | 0% | 46,542 | [data](../../../shop/study/runs/ours/1) |
| 3 | 28 Dec 22:40 | HPA on request rate | 1 | 5 s | 3,785 | 78 ms | 0.0% | 46,711 | [data](../../../shop/study/runs/hpa_rate/1) |
| 4 | 28 Dec 22:53 | Prophet | 1 | 30 s | 3,581 | 55 ms | 0.01% | 46,709 | [data](../../../shop/study/runs/prophet/1) |
| 5 | 28 Dec 23:06 | HPA on CPU | 1 | 80 s | 3,067 | 2,001 ms | 1.18% | 42,891 | [data](../../../shop/study/runs/hpa_cpu/1) |
| 6 | 28 Dec 23:19 | HPA on request rate | 2 | 30 s | 3,905 | 237 ms | 0.02% | 60,256 | [data](../../../shop/study/runs/hpa_rate/2) |
| 7 | 28 Dec 23:32 | Ours | 2 | 5 s | 4,679 | 90 ms | 0% | 61,482 | [data](../../../shop/study/runs/ours/2) |
| 8 | 28 Dec 23:45 | Ours without the forecast | 2 | 10 s | 4,576 | 48 ms | 0% | 61,451 | [data](../../../shop/study/runs/reactive_costs/2) |
| 9 | 28 Dec 23:58 | Prophet | 2 | 90 s | 3,577 | 1,161 ms | 0.49% | 58,476 | [data](../../../shop/study/runs/prophet/2) |
| 10 | 29 Dec 00:11 | HPA on CPU | 2 | 195 s | 3,021 | 3,251 ms | 1.58% | 53,185 | [data](../../../shop/study/runs/hpa_cpu/2) |
| 11 | 29 Dec 00:23 | HPA on CPU | 3 | 180 s | 3,474 | 383 ms | 0.1% | 78,383 | [data](../../../shop/study/runs/hpa_cpu/3) |
| 12 | 29 Dec 00:36 | Ours | 3 | 5 s | 5,601 | 42 ms | 0% | 80,381 | [data](../../../shop/study/runs/ours/3) |
| 13 | 29 Dec 00:49 | HPA on request rate | 3 | 50 s | 4,282 | 138 ms | 0.01% | 79,674 | [data](../../../shop/study/runs/hpa_rate/3) |
| 14 | 29 Dec 01:02 | Prophet | 3 | 110 s | 4,164 | 218 ms | 0.06% | 78,711 | [data](../../../shop/study/runs/prophet/3) |
| 15 | 29 Dec 01:15 | Ours without the forecast | 3 | 5 s | 5,325 | 24 ms | 0% | 80,410 | [data](../../../shop/study/runs/reactive_costs/3) |
| 16 | 29 Dec 01:28 | Prophet | 4 | 105 s | 4,309 | 580 ms | 0.12% | 73,466 | [data](../../../shop/study/runs/prophet/4) |
| 17 | 29 Dec 01:41 | HPA on request rate | 4 | 45 s | 4,509 | 114 ms | 0.0% | 74,963 | [data](../../../shop/study/runs/hpa_rate/4) |
| 18 | 29 Dec 01:54 | Ours | 4 | 15 s | 5,194 | 23 ms | 0.01% | 75,693 | [data](../../../shop/study/runs/ours/4) |
| 19 | 29 Dec 02:07 | Ours without the forecast | 4 | 25 s | 5,300 | 59 ms | 0.01% | 75,312 | [data](../../../shop/study/runs/reactive_costs/4) |
| 20 | 29 Dec 02:19 | HPA on CPU | 4 | 180 s | 3,368 | 1,091 ms | 0.8% | 71,947 | [data](../../../shop/study/runs/hpa_cpu/4) |
| 21 | 29 Dec 02:32 | Ours without the forecast | 5 | 5 s | 4,520 | 24 ms | 0% | 71,694 | [data](../../../shop/study/runs/reactive_costs/5) |
| 22 | 29 Dec 02:45 | HPA on CPU | 5 | 100 s | 3,243 | 119 ms | 0.06% | 71,083 | [data](../../../shop/study/runs/hpa_cpu/5) |
| 23 | 29 Dec 02:58 | Ours | 5 | 10 s | 4,808 | 40 ms | 0.0% | 71,580 | [data](../../../shop/study/runs/ours/5) |
| 24 | 29 Dec 03:11 | Prophet | 5 | 100 s | 3,493 | 161 ms | 0.02% | 70,903 | [data](../../../shop/study/runs/prophet/5) |
| 25 | 29 Dec 03:24 | HPA on request rate | 5 | 20 s | 3,938 | 30 ms | 0% | 71,606 | [data](../../../shop/study/runs/hpa_rate/5) |

`runs.csv` has the same numbers. To repeat them: `cd shop/study && python3 shop_study.py judge && python3 shop_study.py graphs`.
