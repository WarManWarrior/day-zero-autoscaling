# Day-zero autoscaling

Experiments and paper on proactive autoscaling for services that have no usage history, building on
[ProSmart HPA](https://doi.org/10.1016/j.jss.2025.112390) and using
[CloudForge](https://github.com/WarManWarrior/CloudForge) as the system under study.

**Status (28 December 2026):** the 50-run pilot is finished and **failed its success rule**, which was fixed before any run. At first
launch our method was short of capacity for 9.8 s of 600, against 49.8 s for the best competitor, with 2% more CPU. After a costlier
release it was short for 423 s, against 41.6 s. A second round to fix that is ready but not yet run. See the [results](docs/RESULTS.md).

![Time short of capacity and CPU used, every pilot run](pilot/results/graphs/summary.png)

## What is here
| Path | Contents |
| --- | --- |
| [`docs/PLAN.md`](docs/PLAN.md) | Research question, experiment design, success rule and next steps |
| [`docs/RESULTS.md`](docs/RESULTS.md) | The pilot's results, checks and limits |
| [`pilot/results/`](pilot/results/README.md) | Every run in order, with a page each, a spreadsheet and graphs |
| [`docs/HANDOVER.md`](docs/HANDOVER.md) | Everything needed to take the project over: architecture, decisions, limits |
| [`docs/BASE_PAPER.md`](docs/BASE_PAPER.md) | What the base paper does, measures and leaves open |
| [`docs/FINDINGS.md`](docs/FINDINGS.md) | What is known about CloudForge, including its weaknesses |
| [`pilot/`](pilot/README.md) | The pilot: five autoscalers, test app, load, recorder, judging and graph scripts, with set-up steps |
| [`shop/`](shop/README.md) | A 12-service online shop for the main study, with cheap, CPU-heavy and memory-heavy requests |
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
