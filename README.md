# Day-zero autoscaling

Experiments and paper on proactive autoscaling for services that have no usage history, building on
[ProSmart HPA](https://doi.org/10.1016/j.jss.2025.112390) and using
[CloudForge](https://github.com/WarManWarrior/CloudForge) as the system under study.

**Newest result (2 January 2027):** in 90 judged runs on the 12-service shop, with traffic patterns from Azure nobody had used before, our method **passed** its rule. It had 5 s of poor service in ten minutes, against 60 s for Prophet, the best competitor, with 18% less CPU.
Most of the gain comes with a borrowed idea, giving running pods more CPU during a rush: Kubernetes by request rate with the same help is level with ours (5.3 s), and ours without it is worse than Prophet (81 s). See the [results](pilot/results/judged-shop/README.md).

**Since then, in simulation only:** a new version of our method needs no extra CPU for running pods and can start without knowing how many users will come. It passed its simulated test, and for the first time the forecast clearly helps. It hasn't run on a cluster yet ([what was tried and what came out](docs/NEW_IDEAS.md), [next tests](docs/OWN_PART.md)).

![Poor service and CPU in all 90 judged runs](pilot/results/judged-shop/summary.png)

**Before that:** the 50-run pilot is finished and **failed its success rule**, which was fixed before any run. At first
launch our method was short of capacity for 9.8 s of 600, against 49.8 s for the best competitor, with 2% more CPU. After a costlier
release it was short for 423 s, against 41.6 s. A second round to fix that is ready but not yet run. See the [results](docs/RESULTS.md).

**First launch on the 12-service shop:** with 600 users following real Azure patterns, our method had 11 s of poor service against 30 s for the best competitor, but set aside 21% more CPU where the rule allows 10%, and lost one of five patterns, so it **failed** too. See the [results](pilot/results/real-traffic-shop/README.md).

**Since then:** the method has been changed to spend less CPU and to work with any application. In tuning trials on the shop (30-31 December) the CPU fell by 25%
but service got worse. After a correction, our method without its forecast was level with the best competitors, and the forecast didn't help.
Trials choose settings and are never results. See the [trials](pilot/results/shop-tuning-trials/README.md), [the first changes](docs/CPU_FIX.md) and [the second application](docs/SECOND_APP.md).

**Newest version (31 December):** one forecast that is set up before launch from expected users, what each request costs and how long a pod takes to start, and is then corrected by live traffic. Running pods can also get more CPU during a rush, a borrowed idea.
In simulation it failed on unseen traffic without the borrowed part; with it, it passed. A tougher simulated test followed, with users who wait for slow pages and pods that slow each other down: 39-67% less late work than Kubernetes by request rate in all 18 cases, with at most 8% more CPU.
In simulation most of the gain comes from the preparation before launch: Kubernetes given the same preparation is sometimes level or better. On the shop it comes mostly from the borrowed CPU top-up, because one pod per service is enough to launch there. [The test and its limits](docs/SLOWDOWN.md), [what is new](docs/NOVELTY.md), [literature search](docs/LITERATURE_SEARCH.md). In twelve practice runs on the shop it had 21 s of poor service, against 54 s for Kubernetes by request rate and 28 s for Prophet, so it **missed its pass mark** against Prophet ([practice runs](pilot/results/shop-practice-runs/README.md)). Twelve more on two new patterns, with Prophet beside it, **met the mark**: no poor service, against 41 s for Prophet and 36 s for Kubernetes by request rate ([practice beside Prophet](pilot/results/shop-prophet-runs/README.md)). These are practice, not results.

**Changed on 1 January:** requests that wait get extra CPU sooner, and the forecast is now an average of simple guesses, each trusted by how little it missed. In simulation that gives the same service with less CPU. Measuring live machine stress was tried and didn't help, and the forecast still isn't shown to help enough ([details](docs/STRESS_AND_CLUMPS.md)). Twelve new [practice runs](pilot/results/shop-again-runs/README.md) on the shop met their pass mark: 5 s of poor service against 61 s for Kubernetes by request rate and 65 s for Prophet, with 5% more CPU than the first and 10% less than the second. They are practice, not results. The [judged runs](docs/JUDGED_SHOP.md) followed.

![Time short of capacity and CPU used, every pilot run](pilot/results/graphs/summary.png)

## What is here
| Path | Contents |
| --- | --- |
| [`docs/PLAN.md`](docs/PLAN.md) | Research question, experiment design, success rule and next steps |
| [`docs/RESULTS.md`](docs/RESULTS.md) | The pilot's results, checks and limits |
| [`pilot/results/`](pilot/results/README.md) | Every run in order, with a page each, a spreadsheet and graphs |
| [`docs/REAL_TRAFFIC.md`](docs/REAL_TRAFFIC.md) | Design and rule of the first launch on the shop with real traffic patterns ([results](pilot/results/real-traffic-shop/README.md)) |
| [`docs/HANDOVER.md`](docs/HANDOVER.md) | Everything needed to take the project over: architecture, decisions, limits |
| [`docs/BASE_PAPER.md`](docs/BASE_PAPER.md) | What the base paper does, measures and leaves open |
| [`docs/FINDINGS.md`](docs/FINDINGS.md) | What is known about CloudForge, including its weaknesses |
| [`pilot/`](pilot/README.md) | The pilot: five autoscalers, test app, load, recorder, judging and graph scripts, with set-up steps |
| [`shop/`](shop/README.md) | A 12-service online shop for the main study, with cheap, CPU-heavy and memory-heavy requests |
| [`docs/TRIALS.md`](docs/TRIALS.md) | Trial runs that choose every autoscaler's setting on the shop: plan and rule. Never results |
| [`docs/CPU_FIX.md`](docs/CPU_FIX.md), [`simulation/`](simulation/README.md) | Less CPU, learned costs and memory, and the simulation behind the settings |
| [`docs/SECOND_APP.md`](docs/SECOND_APP.md), [`second-app/`](second-app/README.md) | Train Ticket, the second application |
| `docs/graphs/` | Graphs drawn from the saved runs. So far: the [load tests](docs/graphs/capacity.png) |
| `prior/` | Earlier scripts: a day-zero simulation and a campaign rerun |

## Running the tests
```bash
pip install pytest prophet kubernetes matplotlib
python -m pytest pilot/tests
pip install -r shop/services/requirements.txt && python -m pytest shop/tests
```
They need no cluster. The pilot's tests cover the autoscalers' decisions, the success rule and the graphs; the shop's cover its
pages and services. To run the pilot itself, follow
[`pilot/README.md`](pilot/README.md).

## Contributing
Changes go through a pull request that says what changed, why, and how it was checked. Settings and the success rule are
committed before the runs they apply to. [`CLAUDE.md`](CLAUDE.md) lists the research rules.
