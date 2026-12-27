# Day-zero autoscaling research

This repository holds the experiments, results and paper. The system under study is CloudForge
(https://github.com/WarManWarrior/CloudForge). Use it at a pinned commit; the starting pin is `36a3c8f`.

Read these before starting work:
- `docs/BASE_PAPER.md`: what the base paper does, measures and leaves open
- `docs/FINDINGS.md`: what is already known about CloudForge, including its weaknesses
- `docs/PLAN.md`: research question, experiment design, success rule and next steps

## Rules
- Real cluster runs are the evidence. Simulation may help choose settings, and is always labelled as simulation.
- Fix the success rule and the analysis before running an experiment. Report failed and negative results.
- Never invent results, citations or numbers. Mark anything not verified.
- Measure demand independently of the autoscaler being tested. Every autoscaler gets the same load, seeds and limits.
- Tune baselines as carefully as our own method, and write down the settings used.
- Keep raw data for every run, with the commit, configuration, seed, cluster details and time.
- Changes to CloudForge go through its own repository, followed by a new pin here.
- This repository holds no keys, server addresses, account IDs or personal details.
- Do not commit the base paper's PDF: it is the publisher's copy. Cite it by DOI.

## Status
Load tests, cost measurements and tuning runs exist. No pilot run has been made, so there are no results. Next: repeat the failed
noise check, then the pilot in `docs/PLAN.md`.
