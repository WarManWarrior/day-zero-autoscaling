# Run 108: HPA on CPU, setting 80

**Tuning (laptop in use, set aside)** · First launch · seed 102 · peak 1339 requests/s · started 27 Dec 12:14 India time · ok

**The app was short of capacity for 120 of 600 seconds.**

| Measure | Value |
| --- | --- |
| Seconds short of capacity | 120 s |
| CPU set aside (core-seconds) | 1592 |
| 95% of requests were faster than | 1087.7 ms |
| Failed requests | 8.12% |
| Requests sent, whole run | 766,214 |
| Most pods ready | 7 |

![Load over time](108-tuning-disturbed-launch-hpa_cpu-80-seed102.svg)

Raw data: [`tuning-disturbed/hpa_cpu-80/launch/hpa_cpu/102`](../../tuning-disturbed/hpa_cpu-80/launch/hpa_cpu/102)
