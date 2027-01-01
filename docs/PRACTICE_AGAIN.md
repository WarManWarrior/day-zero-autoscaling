# Practice after the change of 1 January: plan and pass mark

**Done on 1 January, mark met:** [outcome](../pilot/results/shop-again-runs/README.md). The text below is the plan as it stood before the runs.

Application: the 12-service shop (`shop/`), first launch, up to 600 users. **Written on 1 January 2027 before any of these runs.** Practice, never results. Nothing starts until the owner says so.

The method [changed](STRESS_AND_CLUMPS.md): waiting requests get CPU sooner (not counting those being worked on as usual), the forecast is a weighted average of simple guesses, spare room is 2.5 times the average miss, and cost learning no longer adds up noise. None of that has run on a cluster.

`python3 tune.py run --again`, from `shop/study`: 12 runs, about 2 hours 45 minutes. Ours (2.5), Prophet (50%) and Kubernetes by request rate (85%), on two patterns, each twice, in a shuffled order fixed in the code.

**Traffic.** Patterns 16 and 17: the sixth and seventh busiest new apps in the 2019 Azure trace, by the [same rule](JUDGED_SHOP.md) that gave the judged patterns 11 to 15, so neither is one of those. They were among the 70 launches of the last simulated test, but no setting was chosen on them.

**Pass mark,** as last time: averaged over its four runs, ours has at least 30% and 10 s less poor service than Prophet **and** than Kubernetes by request rate, with at most 10% more CPU than either. If the better competitor has under 15 s of poor service, the mark counts as missed and the report says the patterns were too easy.

**What follows, fixed now.** Met: the judged runs can start when the owner says. Missed on CPU alone: spare room goes to 2 times the average miss, and new practice runs follow. Missed otherwise: the cause is found first. Poor sign-in seconds are reported separately, since they are what the change was for: 5-second stretches in which more than one in twenty sign-ins, and at least two, failed or took over 1 s. On the earlier practice runs this gives, in seconds per run:

| | Patterns 8 and 9, twice | Patterns 6 and 7, twice |
| --- | --- | --- |
| Ours | 0, 0, 0, 0 | 30, 15, 15, 0 |
| Kubernetes by request rate | 15, 25, 20, 20 | 25, 25, 20, 30 |
| Prophet | 15, 25, 10, 25 | not run then |

**Checked before the runs:** the code was [reviewed by RuFlo, Ponytail and EGM](STRESS_AND_CLUMPS.md#found-afterwards-by-checking-the-code-before-the-practice-runs) on 1 January. During these runs a new record (`hpa.csv`) notes every five seconds how many Kubernetes autoscalers work. If it proves right, a judged run in which they don't for over a minute will be repeated, as is already done for ours and Prophet.

## Starting them
1. The owner gives a start time. The laptop is plugged in, other programs are closed, and nothing else needs it for about three hours.
2. In WSL, in the repository: `git fetch origin && git switch -C practice-again origin/main`. `git status` must be clean before and after.
3. `k3d cluster start pilot`, then `kubectl get nodes` until it says Ready. The images don't have to be rebuilt: the current code is mounted over them.
4. `cd shop/study && python3 tune.py run --again`. To stop after the current run: `python3 tune.py stop`. The same `run` command goes on from there.
5. It prints the averages, the pass mark and the poor sign-in seconds only when all 12 runs are done. Runs are in `trials/again-1` and `trials/again-2`. Commit them, then `k3d cluster stop pilot`.
