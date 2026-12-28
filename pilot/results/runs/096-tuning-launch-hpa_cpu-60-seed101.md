# Run 096: HPA on CPU, setting 60

**Tuning** · First launch · seed 101 · peak 1339 requests/s · started 27 Dec 09:45 India time · ok

**The app was short of capacity for 75 of 600 seconds.**

| Measure | Value |
| --- | --- |
| Seconds short of capacity | 75 s |
| CPU set aside (core-seconds) | 1833 |
| 95% of requests were faster than | 1014.2 ms |
| Failed requests | 1.94% |
| Requests sent, whole run | 759,221 |
| Most pods ready | 7 |

![Load over time](096-tuning-launch-hpa_cpu-60-seed101.svg)

Raw data: [`tuning/hpa_cpu-60/launch/hpa_cpu/101`](../../tuning/hpa_cpu-60/launch/hpa_cpu/101)
