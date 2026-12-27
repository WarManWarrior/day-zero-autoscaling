# Day-zero autoscaling

Experiments and paper on proactive autoscaling for services that have no usage history, building on
[ProSmart HPA](https://doi.org/10.1016/j.jss.2025.112390) and using
[CloudForge](https://github.com/WarManWarrior/CloudForge) as the system under study.

**Status:** the pilot's code is written and its success rule is fixed. No experiment has been run, so there are no results.

## What is here
| Path | Contents |
| --- | --- |
| [`docs/PLAN.md`](docs/PLAN.md) | Research question, experiment design, success rule and next steps |
| [`docs/HANDOVER.md`](docs/HANDOVER.md) | Everything needed to take the project over: architecture, decisions, limits |
| [`docs/BASE_PAPER.md`](docs/BASE_PAPER.md) | What the base paper does, measures and leaves open |
| [`docs/FINDINGS.md`](docs/FINDINGS.md) | What is known about CloudForge, including its weaknesses |
| [`pilot/`](pilot/README.md) | The pilot: five autoscalers, test app, load, recorder and judging script, with set-up steps |
| [`shop/`](shop/README.md) | A 12-service online shop for the main study, with cheap, CPU-heavy and memory-heavy requests |
| `prior/` | Earlier scripts: a day-zero simulation and a campaign rerun |

## Running the tests
```bash
pip install pytest prophet kubernetes
python -m pytest pilot/tests
```
These cover the autoscalers' decisions and the success rule, and need no cluster. To run the pilot itself, follow
[`pilot/README.md`](pilot/README.md).

## Contributing
Changes go through a pull request that says what changed, why, and how it was checked. Settings and the success rule are
committed before the runs they apply to. [`CLAUDE.md`](CLAUDE.md) lists the research rules.
