# Run 160: HPA on request rate

**PILOT** · First launch · seed 4 · peak 1339 requests/s · started 28 Dec 11:10 India time · ok

**The app was short of capacity for 47 of 600 seconds.**

| Measure | Value |
| --- | --- |
| Seconds short of capacity | 47 s |
| CPU set aside (core-seconds) | 1418 |
| 95% of requests were faster than | 1000.7 ms |
| Failed requests | 1.82% |
| Requests sent, whole run | 771,785 |
| Most pods ready | 5 |

![Load over time](160-runs-launch-hpa_rate-seed4.svg)

Raw data: [`runs/launch/hpa_rate/4`](../../runs/launch/hpa_rate/4)
