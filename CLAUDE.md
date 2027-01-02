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
The pilot is finished and failed its rule: our method passed at first launch and failed after the costlier release
(`docs/RESULTS.md`). The first launch on the shop with real traffic patterns is finished and failed on CPU
(`pilot/results/real-traffic-shop/README.md`). Never change or re-run either to improve the verdict. The method has since been changed to
spend less CPU (`docs/CPU_FIX.md`) and tuned with every competitor in trials on the shop, where it came out level with the best ones and the forecast didn't
help (`pilot/results/shop-tuning-trials/README.md`; trials, never results). Train Ticket (`second-app/`) just fits on the laptop. The owner then chose one
more improvement: a launch plan (`docs/LAUNCH_PLAN.md`), then more CPU for running pods during a rush (`docs/METHOD_SEARCH.md`). Novelty is the owner's main goal, so the newest
method is one forecast seeded before launch, with that CPU as a borrowed helper (`docs/NOVELTY.md`: what is new, what may be claimed; `docs/LITERATURE_SEARCH.md`). Its weak spots were questioned, fixed and tested in simulation
(`docs/SLOWDOWN.md`, with the limits that remain). Twelve practice runs on the shop beat Kubernetes by request rate but missed the
pass mark against Prophet (`pilot/results/shop-practice-runs/README.md`; practice, never results). Twelve more beside Prophet on new patterns met it
(`pilot/results/shop-prophet-runs/README.md`; practice too). On 1 January
the method changed again: quicker extra CPU for waiting requests and a new forecast, chosen in simulation (`docs/STRESS_AND_CLUMPS.md`). Twelve new practice runs met their mark that day (`pilot/results/shop-again-runs/README.md`; practice). The 90 judged shop runs of 1 and 2 January **passed** (`pilot/results/judged-shop/README.md`, design in `docs/JUDGED_SHOP.md`), mostly thanks to the borrowed CPU top-up: Kubernetes with the same top-up was level, and our method without it was worse than Prophet. Always say so with the result. Never re-run them or tune on patterns 11 to 15. The same day the owner asked for ideas without the top-up: one passed its simulated test (`docs/NEW_IDEAS.md`, `DayZeroPolicy.on_time`; simulation only, and the simulator flatters us). Next: `docs/OWN_PART.md`, fixed before any run: that method on the shop, then on Train Ticket as the second application. Laptop sessions need the owner's start time. Never run or simulate anything on patterns 18 to 27 before their judged runs.
