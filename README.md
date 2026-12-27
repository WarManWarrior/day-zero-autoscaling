# Day-zero autoscaling

Experiments and paper on proactive autoscaling for services that have no usage history, building on
[ProSmart HPA](https://doi.org/10.1016/j.jss.2025.112390) and using
[CloudForge](https://github.com/WarManWarrior/CloudForge) as the system under study.

**Status (27 December 2026):** the pilot's settings have been picked with 30 practice runs. None of the 50 pilot runs has started,
so **there are no results yet**. A check that identical runs agree failed while the laptop was in use, and is repeated before the
pilot can start. The success rule was fixed before any run.

## What is here
| Path | Contents |
| --- | --- |
| [`docs/PLAN.md`](docs/PLAN.md) | Research question, experiment design, success rule and next steps |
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
