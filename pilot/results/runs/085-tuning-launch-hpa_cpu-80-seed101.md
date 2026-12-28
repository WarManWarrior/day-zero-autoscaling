# Run 085: HPA on CPU, setting 80

**Tuning** · First launch · seed 101 · peak 1339 requests/s · started 27 Dec 07:29 India time · ok

**The app was short of capacity for 118 of 600 seconds.**

| Measure | Value |
| --- | --- |
| Seconds short of capacity | 118 s |
| CPU set aside (core-seconds) | 1290 |
| 95% of requests were faster than | 1059.4 ms |
| Failed requests | 4.36% |
| Requests sent, whole run | 759,225 |
| Most pods ready | 5 |

![Load over time](085-tuning-launch-hpa_cpu-80-seed101.svg)

Raw data: [`tuning/hpa_cpu-80/launch/hpa_cpu/101`](../../tuning/hpa_cpu-80/launch/hpa_cpu/101)
