# Run 118: HPA on CPU, setting 80

**Tuning** · First launch · seed 102 · peak 1339 requests/s · started 27 Dec 23:57 India time · ok

**The app was short of capacity for 136 of 600 seconds.**

| Measure | Value |
| --- | --- |
| Seconds short of capacity | 136 s |
| CPU set aside (core-seconds) | 1287 |
| 95% of requests were faster than | 1077.1 ms |
| Failed requests | 5.85% |
| Requests sent, whole run | 766,197 |
| Most pods ready | 5 |

![Load over time](118-tuning-launch-hpa_cpu-80-seed102.svg)

Raw data: [`tuning/hpa_cpu-80/launch/hpa_cpu/102`](../../tuning/hpa_cpu-80/launch/hpa_cpu/102)
