# Judged runs of the newest method on the shop: design and success rule

**Done on 1 and 2 January 2027. Verdict: PASS, mostly thanks to the borrowed CPU top-up** ([results](../pilot/results/judged-shop/README.md)). The text below is the design as it stood before the runs.

Application: the 12-service e-commerce shop (`shop/`), first launch, up to 600 users. **Written on 1 January 2027 before any judged run, and before the traffic was downloaded.** Nothing runs until the owner gives a start time.

**Question:** when an application is launched with no traffic history, does our autoscaler give clearly less poor service than what people can use today, without costing much more CPU?

Two earlier judged tests failed and stay in the record: the [pilot](RESULTS.md), and the [first launch on this shop](REAL_TRAFFIC.md), where the older version used 21% more CPU. This is a new test of a changed method on new traffic. It doesn't replace either.

## Autoscalers
| Autoscaler | Setting | Role |
| --- | --- | --- |
| Ours, `seeded` ([method](NOVELTY.md)) | spare room of 2.5 times the average miss (2 until 1 January), plans for 80% of 600 users | under test |
| Ours without the borrowed CPU top-up, `seeded_alone` | spare room of 3.5 times the average miss, as in simulation. Never tuned on a cluster | not judged for the verdict. Shows what our own part does |
| Kubernetes by request rate, `hpa_rate` | 85% | competitor |
| Kubernetes by CPU, `hpa_cpu` | 50% | competitor |
| Prophet | 50% | competitor |
| Kubernetes by request rate with the CPU top-up, sized from our measured request costs, `hpa_rate_topup` | 85% | not a competitor, because nobody ships it. Shows whether our autoscaler is needed at all |

**Changed on the morning of 1 January, before any run,** because of a mistake found in our practice report: on this shop "our launch pods" are one pod for every service, the same as plain Kubernetes. Even 1,200 users would still give one. So `hpa_rate_topup` differs from `hpa_rate` only by the top-up, and **this test can't show what launch pods are worth**.
That needs an application whose launch needs more than one pod of a service. `seeded_alone` was added for the same reason. The verdict, its rule and the traffic didn't change, though the traffic's shapes had been seen by then.

**Our method changed on the afternoon of 1 January, also before any run** ([what and why](STRESS_AND_CLUMPS.md)). The owner asked for it after seeing slow sign-ins in practice. It was chosen in simulation on other traffic, and nothing has touched patterns 11 to 15. The boost in `hpa_rate_topup` got the same change. [New practice runs](../pilot/results/shop-again-runs/README.md) came first and met their [pass mark](PRACTICE_AGAIN.md), so the judged runs can start when the owner says so. They also showed that the new record of Kubernetes' autoscalers is right, so a Kubernetes run in which not all of them worked for over a minute is now invalid, as was already so for ours and Prophet. Verdict, rule, competitors and traffic are as they were.

The competitors have their best settings from the [tuning trials](TRIALS.md). Nothing is tuned from here on. Our two versions and the top-up in `hpa_rate_topup` are told to expect 600 users and know the mix of requests. Kubernetes by request rate is given the mix too, through a target worked out from our measured costs; the number of users is ours alone. This must be said with every result. Ours also keeps pods it no longer needs for 20 s, the competitors for 60 s, as in the pilot. That saves us CPU and was never tuned for them.

## Traffic
From another public trace, [Azure Functions 2019](https://github.com/Azure/AzurePublicDataset/blob/master/AzureFunctionsDataset2019.md) (Shahrad et al., USENIX ATC 2020, CC-BY). Every new app with enough calls in the 2021 trace has been used for tuning, simulation or judging. Nothing in this project has used the 2019 one.

The rule, fixed before downloading (`launches()` in `shop/study/judged.py`):
1. Count only calls that came over the web (trigger `http`), all functions of an app together.
2. An app is new if it has no such call on the first of the 14 days. Its launch is the minute of its first call. The ten minutes from there must lie inside the trace.
3. At least five of those ten minutes have calls, because a single burst isn't a launch. Only the busiest app of each owner counts, because an owner's apps can be copies of one another.
4. Take the five apps with the most calls in the ten minutes. They become patterns 11 to 15, whatever they look like.
5. Join the minutes with straight lines and scale the busiest one to 600 users, as before.

**What the rule gave,** applied once after commit `6a011e7`: 340 new apps, of which these five are used. Nobody runs or simulates anything on them before the judged runs. The download is the release linked from Microsoft's page, SHA-256 `aff8b3ca7240a41a109e4ee598e0a96e45fcb92e7b8395ac19cb3748cd260d89`.

| Pattern | App | Web calls in each of the first ten minutes |
| --- | --- | --- |
| 11 | `dd808e1e` | 10, 0, 0, 555, 13163, 17366, 17199, 17648, 17615, 17879 |
| 12 | `d3c1cb67` | 3294, 5324, 5971, 5759, 4501, 1240, 0, 0, 0, 0 |
| 13 | `63182980` | 781, 1084, 745, 532, 540, 543, 535, 542, 538, 550 |
| 14 | `c4dcbaf0` | 145, 520, 409, 502, 541, 555, 522, 414, 526, 526 |
| 15 | `3cd98de4` | 384, 1273, 867, 533, 506, 531, 373, 0, 0, 0 |

This trace counts by the minute and the 2021 one was cut into 30 s, so these rushes will look smoother. That is easier for every autoscaler and may shrink our lead.

## Runs
Six autoscalers, five patterns, three times each: **90 runs, about 18.5 hours**. Each of the three rounds is complete in itself, in a shuffled order fixed in the code. The work can be split over several nights. A repeat has the same traffic and the same random numbers in the load generator, so what differs between repeats is the machine and the autoscaler.

A run is repeated only if it is invalid by the [study's checks](REAL_TRAFFIC.md), never because of its score. If one fails twice in a row, everything stops until the cause is known; then it gets a new chance. A run of Prophet in which over a tenth of its forecasts fail is invalid too. There is no verdict before all 90 are done. One practice run of `seeded_alone` on pattern 8 comes first, because that version has never run on a cluster. It only checks that it works.

## Scoring and success rule
Poor service and CPU are scored exactly as in [REAL_TRAFFIC.md](REAL_TRAFFIC.md). The three runs of a pattern are averaged first. Against whichever competitor has the lowest average of poor seconds, ours must have:
1. at least 30% **and** at least 10 s less poor service;
2. at most 10% more CPU;
3. less poor service on every pattern. A pattern on which neither is ever poor counts for nobody, and ours must win at least 3.

Anything else is a fail, with no extra runs for a near miss. This is the rule the owner confirmed, unchanged.

**Second question, reported either way:** does our autoscaler add something beyond the borrowed top-up? Only if it meets the same three conditions against `hpa_rate_topup`. If it doesn't, the paper doesn't claim that our autoscaler does better than Kubernetes with that top-up. On earlier practice traffic the two were level, so we expect "not shown".

**Third question, reported either way:** does our method meet the same rule without the top-up, against the same competitor? In simulation it didn't, so we expect "no". Its distance to the full version shows how much the top-up is worth to us.

Also reported: every run, each pattern, 95th-percentile reply time, failed requests, comparisons with all three competitors, and the spread between repeats.

**What we expect:** less poor service than all three. CPU is the risk: in practice ours used 10% more than Kubernetes by request rate on the pattern with many bursts.

## Limits, known now
One laptop, one application, one kind of day-zero event. The number of expected users is right in every run. Only the shape of the traffic is real. Azure removed names and dates, and an app that is new in the trace may have existed before it.
