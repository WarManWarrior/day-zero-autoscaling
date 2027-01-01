# Live machine stress, slow sign-ins and a better forecast (1 January 2027)

The owner asked for three things to be checked before the judged runs: measure how stressed the machine is and adjust our numbers to it, give extra CPU as soon as several requests are waiting, and improve the forecast.
**The first section uses saved runs on the shop (`shop/`). Everything after it is simulation. Nothing here is a cluster result.**

## The test, fixed before it ran
`python3 simulation/improve.py test`, run once, on [traffic](../simulation/launches.json) nothing has used: the first ten minutes of 70 new apps in the 2019 Azure Functions trace, the 6th to the 75th busiest. The five busiest are kept for the judged runs and are not in it.
The trace counts calls a minute, so the 5-second detail is added by us (`simulation/launches.py`). Each gets a new made-up application (seed 401). Pods start in 5, 15 and 40 s. Five worlds: no slowdown; the machine slows down as it fills, measured correctly,
half as much as it is, or half as much again; and the same with another program taking 40% of the machine for four minutes. That makes 30 cases. Live cost learning is now simulated too, which the earlier tests left out.

"Less late time at the same CPU" compares with straight lines between the other method's settings, on means over the cases.

1. **The new settings are adopted** if they have at most 5% more late time than the method as practised on the shop, with at least 2 points less CPU.
2. **The quicker boost stays** if it has less late time for at most 1.5 points more CPU.
3. **The new forecast replaces the old trend** if the old trend has no less late time at the same CPU.
4. **The forecast helps** if it has at least 10% less late time than a fixed share of free room at the same CPU. Checked with and without the boost, and for each start-up time.
5. **Live stress is added** if it has at least 10% less late time at the same CPU in the world with another program or the one measured too low, and is nowhere more than 5% worse.
6. Against Kubernetes by request rate with our boost: reported either way.

Expected: 1 to 3 hold, 4 holds only for slow starts, 5 fails.
