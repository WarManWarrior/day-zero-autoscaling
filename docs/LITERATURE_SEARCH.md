# Literature search, 31 December 2026

**Question:** has anyone published an autoscaler that is set up before a service's first launch from expected users, their mix of requests, measured CPU per request and pod start-up time, and is then corrected by live traffic?

**Answer:** not found. Every single part has been published before, so only the combination, for a service without history, can be called new. A search can't prove that nobody has done it.

The search was done with the RuFlo researcher. The protocol was written before the first query, and changes to it are listed below.

## How it was done
Sources: OpenAlex, Crossref and arXiv, 2015 to 2026, with 18 queries on seven topics: (a) no history, (b) cost per kind of request before release, (c) a launch or an expected number of users, (d) the mix of requests, (e) less work per pod as pods or load grow, (f) spare room
learned from forecast errors, (g) more CPU in place while pods start. Kept: work on sizing or scaling online services that touches at least one topic. Also followed: papers citing Ursa, Sinan and Jindal et al. 2019, and the references of Ursa and Sinan.

| Stage | Number |
| --- | --- |
| Records found | 1,745 |
| After removing duplicates | 1,413 |
| Titles read or skimmed (435 were cut unread by a keyword filter) | 978 |
| Abstracts read in part, from the queries and from citations | 83 + 27 |
| Full texts opened by the researcher, relevant parts only | 7 |
| Of those, the three closest opened again and checked for this page: Idunn, AGAR, Pegasus | 3 |

**How good was the search?** Of 18 relevant works we already knew, the queries found 8 and the citations 3 more. It missed 7. So it probably missed others too.

**Changed after the start:** the first OpenAlex queries were too strict and returned almost nothing, so one looser query per topic was added. One of these matched 890 works, and only the top 100 were kept.

**Not searched directly:** IEEE Xplore, ACM Digital Library, Scopus, Web of Science and Google Scholar. They need a person with library access. Do this before submitting the paper.

## The closest works found
| Work | What it does | What it doesn't do | Read |
| --- | --- | --- | --- |
| [AGAR](https://arxiv.org/abs/2610.36636), arXiv 2026 | Learns how much CPU each kind of request (endpoint) uses in each service, predicts requests one start-up time ahead and sets the number of pods | It learns from a running application. In its tests it is fitted on 6 hours of traffic, though the authors say the models settle in 4 to 12 minutes. They advise fitting again after every code change. No expected users | main parts |
| [Idunn](https://arxiv.org/abs/2612.13934), arXiv 2026 | Notices when a controller's model no longer matches the system (changed request mix, other work on the machine) and has an AI agent repair it | Its load predictor is trained on past traffic. Nothing is set before a launch | main parts |
| [Pegasus](https://arxiv.org/abs/2612.06197), arXiv 2026 | Bounds the response time of a combination of services that was never deployed, from tests of each service alone (about 50 per service) | It isn't an autoscaler: the load is given, and nothing is corrected while running | main parts |
| [Mallorn](https://arxiv.org/abs/2612.17586), arXiv 2026 | Predicts response times at other numbers of pods from staging experiments | Not set up for a launch, no expected users | parts |
| [Load testing for model serving](https://arxiv.org/abs/2606.22013), Meta, arXiv 2026 | Finds the capacity of a new model before its launch, then hands over to an autoscaler | No forecast from expected users | parts |
| [Erms](https://doi.org/10.1145/3567955.3567964), ASPLOS 2023 | Measures each service beforehand, including how others on the machine slow it down | No launch without history | abstract |
| [DeepRest](https://doi.org/10.1145/3492321.3519564), EuroSys 2022 | Learns what each API call costs | Learns it in production | abstract |
| [AHPA](https://arxiv.org/abs/2303.03640), AAAI 2023 | Forecasts with little history | Still needs days of it | parts |

AGAR is the one to compare with most carefully. It shares our request costs, our look-ahead by start-up time and our kind of formula. The difference is when it can start: AGAR after watching traffic, ours before there is any. If its models really settle within minutes, our advantage is limited to those first
minutes and to releases. That is the case our tests cover, and the paper should say so.

**Added on 2 January 2027**, for the [method without the CPU boost](NEW_IDEAS.md#is-it-new) (web and arXiv searches only): [SLO-Scaler](https://arxiv.org/abs/2608.18390) scales by the chance of missing a response-time goal but needs hours of data; [Lipari et al.](https://raw.gpm.name/research/publications/2025LipariDynamic.pdf) combine a queueing model with a forecast for one kind of request, after training; a [queueing autoscaler for language models](https://arxiv.org/abs/2609.20957) has no forecast. None starts from costs measured before a first launch.

## Parts that must be credited to others
| Part | Credit |
| --- | --- |
| Planning by the mix of requests | [Singh et al.](https://doi.org/10.1145/1809049.1809053), ICAC 2010 (abstract read) |
| Spare room for forecast errors, for applications not seen before | [CloudScale](https://doi.org/10.1145/2038916.2038921), SoCC 2011 (abstract read); BACC, see [NOVELTY.md](NOVELTY.md) |
| Less work per unit as units are added | Gunther's Universal Scalability Law, in [*Guerrilla Capacity Planning*](https://doi.org/10.1007/978-3-540-31010-5_1) (catalogue entry only, not read); used for cloud scaling by [Gupta and Mishra](https://doi.org/10.1109/icctwc68241.2026.11583264), 2026, and slowdown under contention by [Grad](https://doi.org/10.1109/hpca61900.2025.00044), HPCA 2025 (abstracts) |
| Chance of waiting with several servers | Erlang; Allen and Cunneen (textbook formulas). Staffing for an uncertain crowd: [Bassamboo, Randhawa and Zeevi](https://doi.org/10.1287/mnsc.1100.1203), 2010 (found, not read) |
| Capacity worked out from expected load | textbook capacity planning, as above |
| CPU per request before release | Ursa, IBM patent 11,663,505, see [NOVELTY.md](NOVELTY.md) |
| More CPU in place while pods start | Themis, Autothrottle, see [NOVELTY.md](NOVELTY.md) |

"Abstract" and "parts" mean exactly that. Read a work in full before the paper relies on a detail of it.
