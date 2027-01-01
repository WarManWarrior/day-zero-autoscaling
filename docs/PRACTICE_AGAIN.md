# Practice after the change of 1 January: plan and pass mark

Application: the 12-service shop (`shop/`), first launch, up to 600 users. **Written on 1 January 2027 before any of these runs.** Practice, never results. Nothing starts until the owner says so.

The method [changed](STRESS_AND_CLUMPS.md): waiting requests get CPU sooner, the forecast is a weighted average of simple guesses, spare room is 2.5 times the average miss, and cost learning no longer adds up noise. None of that has run on a cluster.

`python3 tune.py run --again`, from `shop/study`: 12 runs, about 2 hours 45 minutes. Ours (2.5), Prophet (50%) and Kubernetes by request rate (85%), on two patterns, each twice, in a shuffled order fixed in the code. Rebuild the `pilot-controllers` image first.

**Traffic.** Patterns 16 and 17: the sixth and seventh busiest new apps in the 2019 Azure trace, by the [same rule](JUDGED_SHOP.md) that gave the judged patterns 11 to 15, so neither is one of those. They were among the 70 launches of the last simulated test, but no setting was chosen on them.

**Pass mark,** as last time: averaged over its four runs, ours has at least 30% and 10 s less poor service than Prophet **and** than Kubernetes by request rate, with at most 10% more CPU than either. If the better competitor has under 15 s of poor service, the mark counts as missed and the report says the patterns were too easy.

**What follows, fixed now.** Met: the judged runs can start when the owner says. Missed on CPU alone: spare room goes to 2 times the average miss, and new practice runs follow. Missed otherwise: the cause is found first. Poor sign-in seconds are reported separately, since they are what the change was for.
