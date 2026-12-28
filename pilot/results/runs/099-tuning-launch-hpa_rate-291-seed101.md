# Run 099: HPA on request rate, setting 291

**Tuning** · First launch · seed 101 · peak 1339 requests/s · started 27 Dec 10:23 India time · ok

**The app was short of capacity for 43 of 600 seconds.**

| Measure | Value |
| --- | --- |
| Seconds short of capacity | 43 s |
| CPU set aside (core-seconds) | 1404 |
| 95% of requests were faster than | 318.9 ms |
| Failed requests | 0.90% |
| Requests sent, whole run | 759,221 |
| Most pods ready | 5 |

![Load over time](099-tuning-launch-hpa_rate-291-seed101.svg)

Raw data: [`tuning/hpa_rate-291/launch/hpa_rate/101`](../../tuning/hpa_rate-291/launch/hpa_rate/101)
