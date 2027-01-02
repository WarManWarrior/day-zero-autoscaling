# Results of every run, in order

Built from the raw data by `summarise.py`. Open a number to see that run's page and chart.

- **Pilot progress:** 50 of 50 runs finished.
- **Only rows marked PILOT are evidence for the comparison.** Tuning chose the settings; the other runs checked the set-up.
- **Short of capacity:** seconds, out of 600, when the ready pods could not carry the load. Lower is better.
- **CPU set aside:** core-seconds reserved for pods. Lower is cheaper.
- **p95 latency:** 95% of requests were answered faster than this. **-** means the measure doesn't apply to that run.
- The overall verdict comes from `python3 judge.py runs`. For a spreadsheet, open `runs.csv`.

**The newest judged test, 90 runs on the 12-service shop, passed: [its own page](judged-shop/README.md).** The first launch on the 12-service shop with real traffic patterns has [its own page](real-traffic-shop/README.md). The [tuning trials on the shop](shop-tuning-trials/README.md), the [practice runs of the newest method](shop-practice-runs/README.md), the [practice runs beside Prophet](shop-prophet-runs/README.md), the [practice runs after the change of 1 January](shop-again-runs/README.md)
and the [memory check of Train Ticket](train-ticket-check/README.md) are practice, not results.

## Comparison graphs
- [What each number of pods can carry](graphs/capacity.png)
- [The noise and interference checks](graphs/checks.png)
- [Tuning: every setting tried (practice, not results)](graphs/tuning-practice.png)
- [Pilot: time short and CPU used](graphs/summary.png)
- [Pilot: response times and failures](graphs/supporting.png)
- [Pilot: every first launch over time](graphs/over-time-launch.png)
- [Pilot: every release over time](graphs/over-time-release.png)

## Every run

| No. | Started (IST) | Purpose | Test | What was tested | Seed | Peak load | Short of capacity | CPU set aside | p95 latency | Failed | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [001](runs/001-smoke-launch-hpa_rate-seed101.md) | 26 Dec 23:57 | Trial run | First launch | HPA on request rate | 101 | 60/s | 0 s | 300 | 3.5 ms | 0.00% | ok |
| [002](runs/002-smoke-flat-fixed-seed1.md) | 27 Dec 00:36 | Trial run | Steady load | 2 fixed pods, v1 | 1 | 200/s | - | - | 3.2 ms | 0.00% | ok |
| [003](runs/003-overload-flat-fixed-seed1.md) | 27 Dec 00:42 | Overload check | Steady load | 1 fixed pod, v1 | 1 | 1300/s | - | - | 1089.5 ms | 65.68% | ok |
| [004](runs/004-capacity-flat-fixed-seed1.md) | 27 Dec 00:45 | Load test | Steady load | 1 fixed pod, v1 | 1 | 350/s | - | - | 3.5 ms | 0.00% | ok |
| [005](runs/005-capacity-flat-fixed-seed1.md) | 27 Dec 00:48 | Load test | Steady load | 1 fixed pod, v1 | 1 | 402/s | - | - | 289.6 ms | 0.15% | ok |
| [006](runs/006-capacity-flat-fixed-seed1.md) | 27 Dec 00:51 | Load test | Steady load | 1 fixed pod, v1 | 1 | 375/s | - | - | 197.7 ms | 0.00% | ok |
| [007](runs/007-capacity-flat-fixed-seed1.md) | 27 Dec 00:54 | Load test | Steady load | 1 fixed pod, v1 | 1 | 388/s | - | - | 88.4 ms | 0.00% | ok |
| [008](runs/008-capacity-flat-fixed-seed1.md) | 27 Dec 00:58 | Load test | Steady load | 1 fixed pod, v1 | 1 | 388/s | - | - | 49.0 ms | 0.00% | ok |
| [009](runs/009-capacity-flat-fixed-seed1.md) | 27 Dec 01:01 | Load test | Steady load | 2 fixed pods, v1 | 1 | 776/s | - | - | 198.0 ms | 0.00% | ok |
| [010](runs/010-capacity-flat-fixed-seed1.md) | 27 Dec 01:04 | Load test | Steady load | 2 fixed pods, v1 | 1 | 892/s | - | - | 1081.4 ms | 8.24% | ok |
| [011](runs/011-capacity-flat-fixed-seed1.md) | 27 Dec 01:08 | Load test | Steady load | 2 fixed pods, v1 | 1 | 832/s | - | - | 835.0 ms | 0.42% | ok |
| [012](runs/012-capacity-flat-fixed-seed1.md) | 27 Dec 01:11 | Load test | Steady load | 2 fixed pods, v1 | 1 | 804/s | - | - | 183.3 ms | 0.00% | ok |
| [013](runs/013-capacity-flat-fixed-seed1.md) | 27 Dec 01:15 | Load test | Steady load | 2 fixed pods, v1 | 1 | 804/s | - | - | 142.3 ms | 0.00% | ok |
| [014](runs/014-capacity-flat-fixed-seed1.md) | 27 Dec 01:18 | Load test | Steady load | 4 fixed pods, v1 | 1 | 1608/s | - | - | 1089.7 ms | 11.91% | ok |
| [015](runs/015-capacity-flat-fixed-seed1.md) | 27 Dec 01:21 | Load test | Steady load | 4 fixed pods, v1 | 1 | 1398/s | - | - | 40.7 ms | 0.00% | ok |
| [016](runs/016-capacity-flat-fixed-seed1.md) | 27 Dec 01:25 | Load test | Steady load | 4 fixed pods, v1 | 1 | 1499/s | - | - | 217.4 ms | 0.00% | ok |
| [017](runs/017-capacity-flat-fixed-seed1.md) | 27 Dec 01:28 | Load test | Steady load | 4 fixed pods, v1 | 1 | 1553/s | - | - | 373.2 ms | 0.00% | ok |
| [018](runs/018-capacity-flat-fixed-seed1.md) | 27 Dec 01:32 | Load test | Steady load | 4 fixed pods, v1 | 1 | 1499/s | - | - | 265.1 ms | 0.00% | ok |
| [019](runs/019-capacity-flat-fixed-seed1.md) | 27 Dec 01:35 | Load test | Steady load | 4 fixed pods, v1 | 1 | 1303/s | - | - | 3.7 ms | 0.00% | ok |
| [020](runs/020-capacity-flat-fixed-seed1.md) | 27 Dec 01:38 | Load test | Steady load | 4 fixed pods, v1 | 1 | 1448/s | - | - | 60.8 ms | 0.00% | ok |
| [021](runs/021-capacity-flat-fixed-seed1.md) | 27 Dec 01:42 | Load test | Steady load | 4 fixed pods, v1 | 1 | 1448/s | - | - | 121.7 ms | 0.00% | ok |
| [022](runs/022-capacity-flat-fixed-seed1.md) | 27 Dec 01:45 | Load test | Steady load | 8 fixed pods, v1 | 1 | 2896/s | - | - | 1106.9 ms | 18.79% | load generator could not keep up: rate counted as too high |
| [023](runs/023-capacity-flat-fixed-seed1.md) | 27 Dec 01:49 | Load test | Steady load | 8 fixed pods, v1 | 1 | 2518/s | - | - | 1098.8 ms | 6.35% | load generator could not keep up: rate counted as too high |
| [024](runs/024-capacity-flat-fixed-seed1.md) | 27 Dec 01:52 | Load test | Steady load | 8 fixed pods, v1 | 1 | 2190/s | - | - | 42.9 ms | 0.00% | ok |
| [025](runs/025-capacity-flat-fixed-seed1.md) | 27 Dec 01:55 | Load test | Steady load | 8 fixed pods, v1 | 1 | 2348/s | - | - | 598.4 ms | 0.11% | ok |
| [026](runs/026-capacity-flat-fixed-seed1.md) | 27 Dec 01:59 | Load test | Steady load | 8 fixed pods, v1 | 1 | 2268/s | - | - | 85.0 ms | 0.00% | ok |
| [027](runs/027-capacity-flat-fixed-seed1.md) | 27 Dec 02:02 | Load test | Steady load | 8 fixed pods, v1 | 1 | 2268/s | - | - | 71.3 ms | 0.00% | ok |
| [028](runs/028-capacity-flat-fixed-seed1.md) | 27 Dec 02:06 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1400/s | - | - | 1189.7 ms | 7.64% | ok |
| [029](runs/029-capacity-flat-fixed-seed1.md) | 27 Dec 02:09 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1217/s | - | - | 53.5 ms | 0.00% | ok |
| [030](runs/030-capacity-flat-fixed-seed1.md) | 27 Dec 02:13 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1305/s | - | - | 1115.9 ms | 0.38% | ok |
| [031](runs/031-capacity-flat-fixed-seed1.md) | 27 Dec 02:16 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1260/s | - | - | 100.7 ms | 0.00% | ok |
| [032](runs/032-capacity-flat-fixed-seed1.md) | 27 Dec 02:20 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1260/s | - | - | 128.1 ms | 0.00% | ok |
| [033](runs/033-capacity-flat-fixed-seed1.md) | 27 Dec 02:23 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1400/s | - | - | 360.0 ms | 0.00% | ok |
| [034](runs/034-capacity-flat-fixed-seed1.md) | 27 Dec 02:27 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1217/s | - | - | 6.3 ms | 0.00% | ok |
| [035](runs/035-capacity-flat-fixed-seed1.md) | 27 Dec 02:30 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1305/s | - | - | 8.9 ms | 0.00% | ok |
| [036](runs/036-capacity-flat-fixed-seed1.md) | 27 Dec 02:34 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1352/s | - | - | 36.9 ms | 0.00% | ok |
| [037](runs/037-capacity-flat-fixed-seed1.md) | 27 Dec 02:37 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1352/s | - | - | 34.8 ms | 0.00% | ok |
| [038](runs/038-capacity-flat-fixed-seed1.md) | 27 Dec 02:41 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1400/s | - | - | 54.9 ms | 0.00% | ok |
| [039](runs/039-capacity-flat-fixed-seed1.md) | 27 Dec 02:44 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1610/s | - | - | 1152.1 ms | 4.11% | ok |
| [040](runs/040-capacity-flat-fixed-seed1.md) | 27 Dec 02:48 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1501/s | - | - | 378.9 ms | 0.00% | ok |
| [041](runs/041-capacity-flat-fixed-seed1.md) | 27 Dec 02:51 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1450/s | - | - | 266.6 ms | 0.00% | ok |
| [042](runs/042-capacity-flat-fixed-seed1.md) | 27 Dec 02:54 | Load test | Steady load | 8 fixed pods, v2 | 1 | 1400/s | - | - | 52.2 ms | 0.00% | ok |
| [043](runs/043-capacity-flat-fixed-seed1.md) | 27 Dec 02:58 | Load test | Steady load | 1 fixed pod, v2 | 1 | 175/s | - | - | 3.3 ms | 0.00% | ok |
| [044](runs/044-capacity-flat-fixed-seed1.md) | 27 Dec 03:01 | Load test | Steady load | 1 fixed pod, v2 | 1 | 201/s | - | - | 3.2 ms | 0.00% | ok |
| [045](runs/045-capacity-flat-fixed-seed1.md) | 27 Dec 03:05 | Load test | Steady load | 1 fixed pod, v2 | 1 | 231/s | - | - | 3.3 ms | 0.00% | ok |
| [046](runs/046-capacity-flat-fixed-seed1.md) | 27 Dec 03:08 | Load test | Steady load | 1 fixed pod, v2 | 1 | 266/s | - | - | 1068.2 ms | 1.71% | ok |
| [047](runs/047-capacity-flat-fixed-seed1.md) | 27 Dec 03:12 | Load test | Steady load | 1 fixed pod, v2 | 1 | 248/s | - | - | 76.9 ms | 0.00% | ok |
| [048](runs/048-capacity-flat-fixed-seed1.md) | 27 Dec 03:15 | Load test | Steady load | 1 fixed pod, v2 | 1 | 257/s | - | - | 1029.4 ms | 0.42% | ok |
| [049](runs/049-capacity-flat-fixed-seed1.md) | 27 Dec 03:18 | Load test | Steady load | 1 fixed pod, v2 | 1 | 248/s | - | - | 95.2 ms | 0.00% | ok |
| [050](runs/050-capacity-flat-fixed-seed1.md) | 27 Dec 03:22 | Load test | Steady load | 2 fixed pods, v2 | 1 | 496/s | - | - | 88.8 ms | 0.00% | ok |
| [051](runs/051-capacity-flat-fixed-seed1.md) | 27 Dec 03:25 | Load test | Steady load | 2 fixed pods, v2 | 1 | 570/s | - | - | 1095.8 ms | 6.27% | ok |
| [052](runs/052-capacity-flat-fixed-seed1.md) | 27 Dec 03:28 | Load test | Steady load | 2 fixed pods, v2 | 1 | 532/s | - | - | 1085.0 ms | 2.10% | ok |
| [053](runs/053-capacity-flat-fixed-seed1.md) | 27 Dec 03:32 | Load test | Steady load | 2 fixed pods, v2 | 1 | 514/s | - | - | 691.8 ms | 0.00% | ok |
| [054](runs/054-capacity-flat-fixed-seed1.md) | 27 Dec 03:35 | Load test | Steady load | 2 fixed pods, v2 | 1 | 496/s | - | - | 82.8 ms | 0.00% | ok |
| [055](runs/055-capacity-flat-fixed-seed1.md) | 27 Dec 03:39 | Load test | Steady load | 4 fixed pods, v2 | 1 | 992/s | - | - | 1099.0 ms | 2.99% | ok |
| [056](runs/056-capacity-flat-fixed-seed1.md) | 27 Dec 03:42 | Load test | Steady load | 4 fixed pods, v2 | 1 | 863/s | - | - | 41.6 ms | 0.00% | ok |
| [057](runs/057-capacity-flat-fixed-seed1.md) | 27 Dec 03:46 | Load test | Steady load | 4 fixed pods, v2 | 1 | 925/s | - | - | 147.2 ms | 0.00% | ok |
| [058](runs/058-capacity-flat-fixed-seed1.md) | 27 Dec 03:49 | Load test | Steady load | 4 fixed pods, v2 | 1 | 958/s | - | - | 1096.7 ms | 2.20% | ok |
| [059](runs/059-capacity-flat-fixed-seed1.md) | 27 Dec 03:52 | Load test | Steady load | 4 fixed pods, v2 | 1 | 925/s | - | - | 200.6 ms | 0.00% | ok |
| [060](runs/060-capacity-flat-fixed-seed1.md) | 27 Dec 03:56 | Load test | Steady load | 12 fixed pods, v2 | 1 | 2775/s | - | - | 1201.8 ms | 26.96% | load generator could not keep up: rate counted as too high |
| [061](runs/061-capacity-flat-fixed-seed1.md) | 27 Dec 04:01 | Load test | Steady load | 12 fixed pods, v2 | 1 | 2413/s | - | - | 1200.7 ms | 17.40% | load generator could not keep up: rate counted as too high |
| [062](runs/062-capacity-flat-fixed-seed1.md) | 27 Dec 04:05 | Load test | Steady load | 12 fixed pods, v2 | 1 | 2098/s | - | - | 1182.3 ms | 4.84% | ok |
| [063](runs/063-capacity-flat-fixed-seed1.md) | 27 Dec 04:09 | Load test | Steady load | 12 fixed pods, v2 | 1 | 1824/s | - | - | 43.9 ms | 0.00% | ok |
| [064](runs/064-capacity-flat-fixed-seed1.md) | 27 Dec 04:13 | Load test | Steady load | 12 fixed pods, v2 | 1 | 1956/s | - | - | 1143.7 ms | 0.86% | ok |
| [065](runs/065-capacity-flat-fixed-seed1.md) | 27 Dec 04:17 | Load test | Steady load | 12 fixed pods, v2 | 1 | 1889/s | - | - | 162.6 ms | 0.00% | ok |
| [066](runs/066-capacity-flat-fixed-seed1.md) | 27 Dec 04:21 | Load test | Steady load | 12 fixed pods, v2 | 1 | 1889/s | - | - | 190.6 ms | 0.00% | ok |
| [067](runs/067-interference-flat-fixed-seed1.md) | 27 Dec 04:36 | Interference check | Steady load | 8 fixed pods, v1, load on other processors: no | 1 | 1588/s | - | - | 3.6 ms | 0.00% | ok |
| [068](runs/068-interference-flat-fixed-seed1.md) | 27 Dec 04:39 | Interference check | Steady load | 8 fixed pods, v1, load on other processors: yes | 1 | 1588/s | - | - | 4.3 ms | 0.00% | ok |
| [069](runs/069-interference-flat-fixed-seed1.md) | 27 Dec 04:43 | Interference check | Steady load | 8 fixed pods, v1, load on other processors: no | 1 | 1588/s | - | - | 3.8 ms | 0.00% | ok |
| [070](runs/070-interference-flat-fixed-seed1.md) | 27 Dec 04:46 | Interference check | Steady load | 8 fixed pods, v1, load on other processors: yes | 1 | 1588/s | - | - | 4.2 ms | 0.00% | ok |
| [071](runs/071-interference-flat-fixed-seed1.md) | 27 Dec 04:50 | Interference check | Steady load | 8 fixed pods, v1, load on other processors: no | 1 | 1588/s | - | - | 3.7 ms | 0.00% | ok |
| [072](runs/072-interference-flat-fixed-seed1.md) | 27 Dec 04:54 | Interference check | Steady load | 8 fixed pods, v1, load on other processors: yes | 1 | 1588/s | - | - | 4.2 ms | 0.00% | ok |
| [073](runs/073-interference-flat-fixed-seed1.md) | 27 Dec 05:03 | Interference check | Steady load | 8 fixed pods, v1, load on other processors: no | 1 | 1588/s | - | - | 3.6 ms | 0.00% | ok |
| [074](runs/074-interference-flat-fixed-seed1.md) | 27 Dec 05:06 | Interference check | Steady load | 8 fixed pods, v1, load on other processors: yes | 1 | 1588/s | - | - | 4.1 ms | 0.00% | ok |
| [075](runs/075-interference-flat-fixed-seed1.md) | 27 Dec 05:10 | Interference check | Steady load | 8 fixed pods, v1, load on other processors: no | 1 | 1588/s | - | - | 3.7 ms | 0.00% | ok |
| [076](runs/076-interference-flat-fixed-seed1.md) | 27 Dec 05:14 | Interference check | Steady load | 8 fixed pods, v1, load on other processors: yes | 1 | 1588/s | - | - | 4.0 ms | 0.00% | ok |
| [077](runs/077-interference-flat-fixed-seed1.md) | 27 Dec 05:17 | Interference check | Steady load | 8 fixed pods, v1, load on other processors: no | 1 | 1588/s | - | - | 3.7 ms | 0.00% | ok |
| [078](runs/078-interference-flat-fixed-seed1.md) | 27 Dec 05:21 | Interference check | Steady load | 8 fixed pods, v1, load on other processors: yes | 1 | 1588/s | - | - | 4.0 ms | 0.00% | ok |
| [079](runs/079-history-history-record_history-seed103.md) | 27 Dec 05:26 | Prophet's history | Past traffic | Recording for Prophet | 103 | 1339/s | - | - | 3.9 ms | 1.16% | ok |
| [080](runs/080-noise-launch-fixed-seed1.md) | 27 Dec 06:28 | Noise check | First launch | 8 fixed pods, v1 | 1 | 1339/s | 0 s | 2400 | 3.4 ms | 0.00% | ok |
| [081](runs/081-noise-launch-fixed-seed1.md) | 27 Dec 06:40 | Noise check | First launch | 8 fixed pods, v1 | 1 | 1339/s | 0 s | 2400 | 3.4 ms | 0.00% | ok |
| [082](runs/082-tuning-launch-hpa_rate-330-seed102.md) | 27 Dec 06:52 | Tuning | First launch | HPA on request rate, setting 330 | 102 | 1339/s | 49 s | 1146 | 891.3 ms | 1.48% | ok |
| [083](runs/083-tuning-launch-hpa_rate-252-seed102.md) | 27 Dec 07:04 | Tuning | First launch | HPA on request rate, setting 252 | 102 | 1339/s | 43 s | 1662 | 411.7 ms | 1.43% | ok |
| [084](runs/084-tuning-launch-hpa_rate-330-seed101.md) | 27 Dec 07:17 | Tuning | First launch | HPA on request rate, setting 330 | 101 | 1339/s | 59 s | 1132 | 997.4 ms | 1.39% | ok |
| [085](runs/085-tuning-launch-hpa_cpu-80-seed101.md) | 27 Dec 07:29 | Tuning | First launch | HPA on CPU, setting 80 | 101 | 1339/s | 118 s | 1290 | 1059.4 ms | 4.36% | ok |
| [086](runs/086-tuning-launch-ours-0.75-seed102.md) | 27 Dec 07:42 | Tuning | First launch | Ours, setting 0.75 | 102 | 1339/s | 10 s | 1461 | 3.5 ms | 0.13% | ok |
| [087](runs/087-tuning-launch-hpa_rate-252-seed101.md) | 27 Dec 07:54 | Tuning | First launch | HPA on request rate, setting 252 | 101 | 1339/s | 33 s | 1640 | 77.1 ms | 0.67% | ok |
| [088](runs/088-tuning-launch-hpa_cpu-70-seed101.md) | 27 Dec 08:06 | Tuning | First launch | HPA on CPU, setting 70 | 101 | 1339/s | 144 s | 1486 | 1077.5 ms | 5.76% | ok |
| [089](runs/089-tuning-launch-reactive_costs-0.85-seed102.md) | 27 Dec 08:19 | Tuning | First launch | Ours without the forecast, setting 0.85 | 102 | 1339/s | 49 s | 1148 | 1001.0 ms | 1.75% | ok |
| [090](runs/090-tuning-launch-prophet-25-seed101.md) | 27 Dec 08:31 | Tuning | First launch | Prophet, setting 25 | 101 | 1339/s | 124 s | 1705 | 1067.0 ms | 5.30% | ok |
| [091](runs/091-tuning-launch-hpa_cpu-70-seed102.md) | 27 Dec 08:44 | Tuning | First launch | HPA on CPU, setting 70 | 102 | 1339/s | 124 s | 1536 | 1068.2 ms | 5.01% | ok |
| [092](runs/092-tuning-launch-reactive_costs-0.75-seed101.md) | 27 Dec 08:56 | Tuning | First launch | Ours without the forecast, setting 0.75 | 101 | 1339/s | 43 s | 1364 | 536.0 ms | 0.95% | ok |
| [093](runs/093-tuning-launch-ours-0.85-seed102.md) | 27 Dec 09:08 | Tuning | First launch | Ours, setting 0.85 | 102 | 1339/s | 9 s | 1174 | 46.7 ms | 0.19% | ok |
| [094](runs/094-tuning-launch-prophet-15-seed102.md) | 27 Dec 09:21 | Tuning | First launch | Prophet, setting 15 | 102 | 1339/s | 139 s | 1658 | 1072.6 ms | 7.60% | ok |
| [095](runs/095-tuning-launch-ours-0.85-seed101.md) | 27 Dec 09:33 | Tuning | First launch | Ours, setting 0.85 | 101 | 1339/s | 19 s | 1192 | 24.4 ms | 0.04% | ok |
| [096](runs/096-tuning-launch-hpa_cpu-60-seed101.md) | 27 Dec 09:45 | Tuning | First launch | HPA on CPU, setting 60 | 101 | 1339/s | 75 s | 1833 | 1014.2 ms | 1.94% | ok |
| [097](runs/097-tuning-launch-reactive_costs-0.65-seed102.md) | 27 Dec 09:58 | Tuning | First launch | Ours without the forecast, setting 0.65 | 102 | 1339/s | 32 s | 1434 | 5.5 ms | 0.89% | ok |
| [098](runs/098-tuning-launch-prophet-25-seed102.md) | 27 Dec 10:10 | Tuning | First launch | Prophet, setting 25 | 102 | 1339/s | 108 s | 1930 | 1055.6 ms | 5.90% | ok |
| [099](runs/099-tuning-launch-hpa_rate-291-seed101.md) | 27 Dec 10:23 | Tuning | First launch | HPA on request rate, setting 291 | 101 | 1339/s | 43 s | 1404 | 318.9 ms | 0.90% | ok |
| [100](runs/100-tuning-launch-prophet-35-seed101.md) | 27 Dec 10:35 | Tuning | First launch | Prophet, setting 35 | 101 | 1339/s | 114 s | 1854 | 1058.3 ms | 5.27% | ok |
| [101](runs/101-tuning-launch-hpa_rate-291-seed102.md) | 27 Dec 10:47 | Tuning | First launch | HPA on request rate, setting 291 | 102 | 1339/s | 42 s | 1416 | 506.2 ms | 1.45% | ok |
| [102](runs/102-tuning-launch-reactive_costs-0.85-seed101.md) | 27 Dec 11:00 | Tuning | First launch | Ours without the forecast, setting 0.85 | 101 | 1339/s | 57 s | 1133 | 1075.0 ms | 2.68% | ok |
| [103](runs/103-tuning-disturbed-launch-hpa_cpu-60-seed102.md) | 27 Dec 11:12 | Tuning (laptop in use, set aside) | First launch | HPA on CPU, setting 60 | 102 | 1339/s | 78 s | 2114 | 1062.0 ms | 5.73% | ok |
| [104](runs/104-tuning-launch-ours-0.65-seed101.md) | 27 Dec 11:25 | Tuning | First launch | Ours, setting 0.65 | 101 | 1339/s | 5 s | 1512 | 25.6 ms | 0.01% | ok |
| [105](runs/105-tuning-launch-ours-0.75-seed101.md) | 27 Dec 11:37 | Tuning | First launch | Ours, setting 0.75 | 101 | 1339/s | 3 s | 1390 | 193.1 ms | 0.29% | ok |
| [106](runs/106-tuning-disturbed-launch-prophet-15-seed101.md) | 27 Dec 11:50 | Tuning (laptop in use, set aside) | First launch | Prophet, setting 15 | 101 | 1339/s | 119 s | 1977 | 1071.2 ms | 6.75% | ok |
| [107](runs/107-tuning-launch-reactive_costs-0.75-seed102.md) | 27 Dec 12:02 | Tuning | First launch | Ours without the forecast, setting 0.75 | 102 | 1339/s | 41 s | 1396 | 922.4 ms | 1.37% | ok |
| [108](runs/108-tuning-disturbed-launch-hpa_cpu-80-seed102.md) | 27 Dec 12:14 | Tuning (laptop in use, set aside) | First launch | HPA on CPU, setting 80 | 102 | 1339/s | 120 s | 1592 | 1087.7 ms | 8.12% | ok |
| [109](runs/109-tuning-disturbed-launch-prophet-35-seed102.md) | 27 Dec 12:27 | Tuning (laptop in use, set aside) | First launch | Prophet, setting 35 | 102 | 1339/s | 109 s | 2253 | 1082.0 ms | 6.66% | ok |
| [110](runs/110-tuning-launch-ours-0.65-seed102.md) | 27 Dec 12:39 | Tuning | First launch | Ours, setting 0.65 | 102 | 1339/s | 9 s | 1501 | 3.9 ms | 0.13% | ok |
| [111](runs/111-tuning-launch-reactive_costs-0.65-seed101.md) | 27 Dec 12:52 | Tuning | First launch | Ours without the forecast, setting 0.65 | 101 | 1339/s | 29 s | 1417 | 244.7 ms | 0.43% | ok |
| [112](runs/112-noise-failed-launch-fixed-seed1.md) | 27 Dec 13:05 | Noise check (failed, kept) | First launch | 8 fixed pods, v1 | 1 | 1339/s | 0 s | 2400 | 3.6 ms | 0.00% | ok |
| [113](runs/113-noise-failed-launch-fixed-seed1.md) | 27 Dec 13:17 | Noise check (failed, kept) | First launch | 8 fixed pods, v1 | 1 | 1339/s | 0 s | 2400 | 4.7 ms | 0.06% | ok |
| [114](runs/114-discarded-launch-hpa_cpu-seed102.md) | 27 Dec 21:50 | Discarded | First launch | HPA on CPU | 102 | 1339/s | - | - | - | - | not valid: kept, not counted |
| [115](runs/115-tuning-launch-hpa_cpu-60-seed102.md) | 27 Dec 22:45 | Tuning | First launch | HPA on CPU, setting 60 | 102 | 1339/s | 68 s | 1848 | 1001.6 ms | 4.22% | ok |
| [116](runs/116-tuning-launch-prophet-15-seed101.md) | 27 Dec 22:57 | Tuning | First launch | Prophet, setting 15 | 101 | 1339/s | 114 s | 1816 | 1066.3 ms | 5.53% | ok |
| [117](runs/117-discarded-launch-hpa_cpu-seed102.md) | 27 Dec 23:10 | Discarded | First launch | HPA on CPU | 102 | 1339/s | - | - | - | - | not valid: kept, not counted |
| [118](runs/118-tuning-launch-hpa_cpu-80-seed102.md) | 27 Dec 23:57 | Tuning | First launch | HPA on CPU, setting 80 | 102 | 1339/s | 136 s | 1287 | 1077.1 ms | 5.85% | ok |
| [119](runs/119-tuning-launch-prophet-35-seed102.md) | 28 Dec 00:09 | Tuning | First launch | Prophet, setting 35 | 102 | 1339/s | 100 s | 1992 | 1061.9 ms | 5.26% | ok |
| [120](runs/120-noise-launch-fixed-seed1.md) | 28 Dec 00:22 | Noise check | First launch | 8 fixed pods, v1 | 1 | 1339/s | 0 s | 2400 | 3.6 ms | 0.00% | ok |
| [121](runs/121-noise-launch-fixed-seed1.md) | 28 Dec 00:34 | Noise check | First launch | 8 fixed pods, v1 | 1 | 1339/s | 0 s | 2400 | 3.6 ms | 0.00% | ok |
| [122](runs/122-runs-release-ours-seed1.md) | 28 Dec 00:51 | PILOT | Release of v2 | Ours | 1 | 1339/s | 12 s | 2472 | 124.1 ms | 0.00% | ok |
| [123](runs/123-runs-release-prophet-seed1.md) | 28 Dec 01:10 | PILOT | Release of v2 | Prophet | 1 | 1339/s | 43 s | 3218 | 1000.7 ms | 0.93% | ok |
| [124](runs/124-runs-release-hpa_cpu-seed1.md) | 28 Dec 01:29 | PILOT | Release of v2 | HPA on CPU | 1 | 1339/s | 104 s | 2755 | 1107.0 ms | 2.61% | ok |
| [125](runs/125-runs-launch-hpa_cpu-seed1.md) | 28 Dec 01:43 | PILOT | First launch | HPA on CPU | 1 | 1339/s | 158 s | 1232 | 1072.8 ms | 8.66% | ok |
| [126](runs/126-runs-launch-ours-seed1.md) | 28 Dec 01:57 | PILOT | First launch | Ours | 1 | 1339/s | 19 s | 1400 | 4.9 ms | 0.12% | ok |
| [127](runs/127-runs-launch-reactive_costs-seed1.md) | 28 Dec 02:11 | PILOT | First launch | Ours without the forecast | 1 | 1339/s | 26 s | 1416 | 81.9 ms | 0.43% | ok |
| [128](runs/128-runs-release-reactive_costs-seed1.md) | 28 Dec 02:30 | PILOT | Release of v2 | Ours without the forecast | 1 | 1339/s | 0 s | 2776 | 7.4 ms | 0.00% | ok |
| [129](runs/129-runs-release-hpa_rate-seed1.md) | 28 Dec 02:49 | PILOT | Release of v2 | HPA on request rate | 1 | 1339/s | 586 s | 1548 | 1171.5 ms | 18.83% | ok |
| [130](runs/130-runs-launch-hpa_rate-seed1.md) | 28 Dec 03:02 | PILOT | First launch | HPA on request rate | 1 | 1339/s | 50 s | 1396 | 958.6 ms | 1.22% | ok |
| [131](runs/131-runs-launch-prophet-seed1.md) | 28 Dec 03:17 | PILOT | First launch | Prophet | 1 | 1339/s | 118 s | 1802 | 1068.0 ms | 5.07% | ok |
| [132](runs/132-runs-launch-prophet-seed2.md) | 28 Dec 03:31 | PILOT | First launch | Prophet | 2 | 1339/s | 122 s | 1830 | 1063.0 ms | 4.87% | ok |
| [133](runs/133-runs-launch-reactive_costs-seed2.md) | 28 Dec 03:45 | PILOT | First launch | Ours without the forecast | 2 | 1339/s | 23 s | 1412 | 4.6 ms | 0.20% | ok |
| [134](runs/134-runs-launch-hpa_rate-seed2.md) | 28 Dec 03:58 | PILOT | First launch | HPA on request rate | 2 | 1339/s | 54 s | 1384 | 1000.8 ms | 1.42% | ok |
| [135](runs/135-runs-release-ours-seed2.md) | 28 Dec 04:17 | PILOT | Release of v2 | Ours | 2 | 1339/s | 579 s | 2166 | 1067.9 ms | 0.44% | ok |
| [136](runs/136-runs-release-hpa_cpu-seed2.md) | 28 Dec 04:36 | PILOT | Release of v2 | HPA on CPU | 2 | 1339/s | 119 s | 2764 | 1102.5 ms | 2.45% | ok |
| [137](runs/137-runs-launch-ours-seed2.md) | 28 Dec 04:50 | PILOT | First launch | Ours | 2 | 1339/s | 14 s | 1372 | 5.0 ms | 0.02% | ok |
| [138](runs/138-runs-release-reactive_costs-seed2.md) | 28 Dec 05:09 | PILOT | Release of v2 | Ours without the forecast | 2 | 1339/s | 13 s | 2470 | 46.2 ms | 0.00% | ok |
| [139](runs/139-runs-release-prophet-seed2.md) | 28 Dec 05:28 | PILOT | Release of v2 | Prophet | 2 | 1339/s | 44 s | 3220 | 719.8 ms | 0.84% | ok |
| [140](runs/140-runs-launch-hpa_cpu-seed2.md) | 28 Dec 05:42 | PILOT | First launch | HPA on CPU | 2 | 1339/s | 107 s | 1310 | 1063.5 ms | 4.15% | ok |
| [141](runs/141-runs-release-hpa_rate-seed2.md) | 28 Dec 06:01 | PILOT | Release of v2 | HPA on request rate | 2 | 1339/s | 586 s | 1550 | 1170.9 ms | 20.86% | ok |
| [142](runs/142-runs-release-hpa_cpu-seed3.md) | 28 Dec 06:19 | PILOT | Release of v2 | HPA on CPU | 3 | 1339/s | 96 s | 2720 | 1095.4 ms | 1.89% | ok |
| [143](runs/143-runs-release-hpa_rate-seed3.md) | 28 Dec 06:38 | PILOT | Release of v2 | HPA on request rate | 3 | 1339/s | 585 s | 1550 | 1156.1 ms | 17.46% | ok |
| [144](runs/144-runs-release-prophet-seed3.md) | 28 Dec 06:57 | PILOT | Release of v2 | Prophet | 3 | 1339/s | 34 s | 3480 | 192.3 ms | 0.32% | ok |
| [145](runs/145-runs-release-reactive_costs-seed3.md) | 28 Dec 07:16 | PILOT | Release of v2 | Ours without the forecast | 3 | 1339/s | 40 s | 2476 | 102.0 ms | 0.00% | ok |
| [146](runs/146-runs-launch-reactive_costs-seed3.md) | 28 Dec 07:30 | PILOT | First launch | Ours without the forecast | 3 | 1339/s | 24 s | 1406 | 16.7 ms | 0.20% | ok |
| [147](runs/147-runs-launch-ours-seed3.md) | 28 Dec 07:44 | PILOT | First launch | Ours | 3 | 1339/s | 2 s | 1413 | 3.8 ms | 0.00% | ok |
| [148](runs/148-runs-launch-hpa_cpu-seed3.md) | 28 Dec 07:58 | PILOT | First launch | HPA on CPU | 3 | 1339/s | 121 s | 1294 | 1070.2 ms | 4.49% | ok |
| [149](runs/149-runs-launch-prophet-seed3.md) | 28 Dec 08:12 | PILOT | First launch | Prophet | 3 | 1339/s | 111 s | 1832 | 1064.1 ms | 5.30% | ok |
| [150](runs/150-runs-release-ours-seed3.md) | 28 Dec 08:31 | PILOT | Release of v2 | Ours | 3 | 1339/s | 550 s | 2166 | 1164.2 ms | 4.87% | ok |
| [151](runs/151-runs-launch-hpa_rate-seed3.md) | 28 Dec 08:45 | PILOT | First launch | HPA on request rate | 3 | 1339/s | 47 s | 1392 | 750.6 ms | 0.99% | ok |
| [152](runs/152-runs-release-prophet-seed4.md) | 28 Dec 09:04 | PILOT | Release of v2 | Prophet | 4 | 1339/s | 44 s | 3458 | 538.8 ms | 0.80% | ok |
| [153](runs/153-runs-launch-reactive_costs-seed4.md) | 28 Dec 09:18 | PILOT | First launch | Ours without the forecast | 4 | 1339/s | 32 s | 1437 | 540.5 ms | 0.89% | ok |
| [154](runs/154-runs-release-hpa_cpu-seed4.md) | 28 Dec 09:37 | PILOT | Release of v2 | HPA on CPU | 4 | 1339/s | 94 s | 2790 | 1099.2 ms | 1.94% | ok |
| [155](runs/155-runs-release-hpa_rate-seed4.md) | 28 Dec 09:55 | PILOT | Release of v2 | HPA on request rate | 4 | 1339/s | 585 s | 1548 | 1168.5 ms | 17.97% | ok |
| [156](runs/156-runs-launch-prophet-seed4.md) | 28 Dec 10:10 | PILOT | First launch | Prophet | 4 | 1339/s | 128 s | 1836 | 1073.1 ms | 7.05% | ok |
| [157](runs/157-runs-launch-hpa_cpu-seed4.md) | 28 Dec 10:23 | PILOT | First launch | HPA on CPU | 4 | 1339/s | 138 s | 1270 | 1077.2 ms | 7.62% | ok |
| [158](runs/158-runs-release-ours-seed4.md) | 28 Dec 10:42 | PILOT | Release of v2 | Ours | 4 | 1339/s | 424 s | 2257 | 1098.5 ms | 0.78% | ok |
| [159](runs/159-runs-launch-ours-seed4.md) | 28 Dec 10:56 | PILOT | First launch | Ours | 4 | 1339/s | 8 s | 1494 | 3.8 ms | 0.15% | ok |
| [160](runs/160-runs-launch-hpa_rate-seed4.md) | 28 Dec 11:10 | PILOT | First launch | HPA on request rate | 4 | 1339/s | 47 s | 1418 | 1000.7 ms | 1.82% | ok |
| [161](runs/161-runs-release-reactive_costs-seed4.md) | 28 Dec 11:29 | PILOT | Release of v2 | Ours without the forecast | 4 | 1339/s | 0 s | 2778 | 7.6 ms | 0.00% | ok |
| [162](runs/162-runs-release-prophet-seed5.md) | 28 Dec 11:48 | PILOT | Release of v2 | Prophet | 5 | 1339/s | 43 s | 3459 | 744.1 ms | 0.59% | ok |
| [163](runs/163-runs-release-hpa_cpu-seed5.md) | 28 Dec 12:07 | PILOT | Release of v2 | HPA on CPU | 5 | 1339/s | 100 s | 2874 | 1099.3 ms | 1.88% | ok |
| [164](runs/164-runs-launch-reactive_costs-seed5.md) | 28 Dec 12:21 | PILOT | First launch | Ours without the forecast | 5 | 1339/s | 32 s | 1428 | 20.9 ms | 0.82% | ok |
| [165](runs/165-runs-release-reactive_costs-seed5.md) | 28 Dec 12:40 | PILOT | Release of v2 | Ours without the forecast | 5 | 1339/s | 25 s | 2470 | 109.0 ms | 0.00% | ok |
| [166](runs/166-runs-release-hpa_rate-seed5.md) | 28 Dec 12:59 | PILOT | Release of v2 | HPA on request rate | 5 | 1339/s | 585 s | 1550 | 1167.9 ms | 19.98% | ok |
| [167](runs/167-runs-launch-prophet-seed5.md) | 28 Dec 13:13 | PILOT | First launch | Prophet | 5 | 1339/s | 107 s | 1912 | 1064.5 ms | 5.78% | ok |
| [168](runs/168-runs-launch-hpa_rate-seed5.md) | 28 Dec 13:27 | PILOT | First launch | HPA on request rate | 5 | 1339/s | 51 s | 1408 | 1001.2 ms | 1.75% | ok |
| [169](runs/169-runs-launch-ours-seed5.md) | 28 Dec 13:41 | PILOT | First launch | Ours | 5 | 1339/s | 6 s | 1429 | 4.4 ms | 0.06% | ok |
| [170](runs/170-runs-release-ours-seed5.md) | 28 Dec 14:00 | PILOT | Release of v2 | Ours | 5 | 1339/s | 550 s | 2164 | 1140.2 ms | 2.06% | ok |
| [171](runs/171-runs-launch-hpa_cpu-seed5.md) | 28 Dec 14:13 | PILOT | First launch | HPA on CPU | 5 | 1339/s | 132 s | 1484 | 1075.9 ms | 7.39% | ok |
| [172](runs/172-noise-launch-fixed-seed1.md) | 28 Dec 14:27 | Noise check | First launch | 8 fixed pods, v1 | 1 | 1339/s | 0 s | 2400 | 3.6 ms | 0.00% | ok |
| [173](runs/173-noise-launch-fixed-seed1.md) | 28 Dec 14:40 | Noise check | First launch | 8 fixed pods, v1 | 1 | 1339/s | 0 s | 2400 | 3.7 ms | 0.00% | ok |
