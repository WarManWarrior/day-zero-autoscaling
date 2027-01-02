# Gaining without the borrowed CPU boost: ideas tried on 2 January 2027

The [judged runs on the shop](../pilot/results/judged-shop/README.md) passed, but left four problems. The owner asked for fixes and new ideas that keep the work novel and build on what the runs showed.

1. Most of the gain came with a borrowed idea, more CPU for running pods. Kubernetes with the same boost was level with us.
2. Our forecast hadn't clearly helped: about 7% less late time, where we ask for 10%.
3. The method is told how many users to expect, and in every run that number was right.
4. Everything ran on small applications on one laptop.

**Everything on this page is simulation. It chooses what to test on the cluster and proves nothing by itself.**

## What didn't work
| Idea | What came out | Published before? |
| --- | --- | --- |
| Compare the first minutes with launches of other applications and follow the most similar ones | On 70 real launches, one minute ahead, no better than keeping spare room in proportion to the current crowd | For new products and web pages, yes. We found it for no autoscaler |
| Follow users from page to page: those who search now will book soon | Forecast error 12.9% against 12.5% without it | Yes, for serverless functions (ASIP, 2023) |
| A table of how much crowds usually grow, made from other launches | About 4% less late time at the same CPU, under our 10%. A first, smaller sample had promised more | Close to known methods |

The reason is the same each time: most of what a forecast misses are new users, and nothing in the traffic announces them. So the better question is how many pods a forecast needs around it when it is wrong.

## What worked: pods for how long requests would wait
Until now our method filled pods to 100% of the forecast crowd plus spare room. But how full a pod may be depends on what it does. In the judged runs without the boost, 53 of our 81 poor seconds were sign-ins: one pod, 75% busy, with four requests a second of 0.18 s each. They come in clumps and wait for each other. Ten pods with thousands of light requests could be just as full and nobody would wait.

The new rule (`DayZeroPolicy.on_time`, `Waits` in [day_zero.py](../pilot/controllers/day_zero.py)) asks for the fewest pods with which **at most 10% of requests wait longer than their users accept**. It works that out from:
- what each kind of request costs and how often it is asked for, known before launch (the request weights);
- the crowd forecast for the moment a new pod is ready, **and the forecast's own recent misses**: the chance is averaged over 15 crowds from "fewer than forecast" to "many more";
- how long users accept to wait for each kind of request.

The chance of waiting is a textbook formula for several servers (Erlang C, with Allen and Cunneen's correction for unequal requests). Running pods get no extra CPU. Nothing in the rule belongs to one application. If nobody knows how many users to expect, it starts with the crowd that fills one pod and learns from there.

Forecast and request weights now decide how many pods run, instead of adjusting a fill level. That is why they matter more here.

## The simulator
[`simulation/waits.py`](../simulation/waits.py) follows single requests. Kubernetes looks every 15 s, as it does by default. Against the 28 practice runs of Kubernetes on the shop, its CPU comes out within 6%. Poor service comes out too high for scaling by request rate (60 s against 48 s at 85%) and too low by CPU (30 against 50 s at 50%), so single numbers can be a third or more off. The comparison "at the same CPU" is a straight line between Kubernetes' settings, for request rate and CPU separately, and takes the better of the two.

**On 70 launches used before** ([full output](../simulation/waits-try.txt)), with the setting that was chosen on them:

| Less poor service than the better Kubernetes at the same CPU | Right number of users | Half of them expected | No number at all |
| --- | --- | --- | --- |
| Shop | 75% | 56% | 59% |
| Made-up applications, pods start in 5 s | 56% | 47% | 41% |
| 15 s | 65% | 38% | 29% |
| 40 s | 59% | 30% | 8% |

What each part is worth, as poor service saved against the same method without it, at the same CPU:

| | Shop | 5 s | 15 s | 40 s | Shop, mix of requests changing | 15 s, mix changing |
| --- | --- | --- | --- | --- | --- | --- |
| Planning by waiting (without: by full pods) | 26% | 19% | 17% | 19% | 19% | 24% |
| The forecast (without: only the crowd now) | 44% | 7% | 47% | 53% | 40% | 39% |
| The request weights (without: every request costs the average) | -4% | 14% | -4% | 12% | 23% | 28% |

So the weights are worth having when the mix changes during a launch, and hardly when it doesn't. RuFlo's reviewer read the formula and the first simulator. At its request we added requests that cost 1.5 times what was measured (the lead stays: 68% on the shop, 29% on made-up applications), Kubernetes looking every 5 s (68% and 64%) and pods picked at random (57% and 25%).

## The final simulated test: fixed before it ran
**Traffic:** the launches at places 86 to 155 of the 2019 trace's ranking, which nothing has used. They are small: their apps got few calls in the first ten minutes, so the shapes are coarse. There is no better unused launch in that trace. Huawei's public trace would be, but its files can't be downloaded from here.
New made-up applications (seeds from 5000). Run once: `python3 simulation/waits.py test`. Setting 1.2, as above.

- **It passes** if, on the shop and on made-up applications starting in 5, 15 and 40 s, it has at least 30% and at least 10 s less poor service than the better Kubernetes at the same CPU.
- **The forecast** and **planning by waiting** are each worth having if they save at least 10% at the same CPU, on average over those four.
- **The request weights** are worth having if they save at least 10% on average over the two cases in which the mix changes.
- **It works without a number of users** if it saves at least 10% on each of the four. We expect this to fail at 40 s.
- Reported without a rule: half and twice the users, wrong costs, 5 s looks, random pods, and a fixed number of pods.

### What came out: the method passes, two of its parts don't
![Poor service against CPU in the final simulated test](../simulation/waits-test.png)

Run once, on the committed rule (`65eefa6`), 14 to 41 calls per launch. [Full output](../simulation/waits-test.txt), [raw numbers](../simulation/waits-test.json). It ran under PyPy to save time; that gave the same numbers as ordinary Python on the launch where both were tried.

| | Ours: poor service (s), CPU | The better Kubernetes at that CPU | Difference | Not told the number of users | Forecast saves | Planning by waiting saves |
| --- | --- | --- | --- | --- | --- | --- |
| Shop | 6.5 s, 3,903 | 24 s | **-73%** | -56% | 40% | **-41%** (worse) |
| Made-up, 5 s | 38 s, 3,273 | 99 s | **-62%** | -44% | 9% | 21% |
| Made-up, 15 s | 49 s, 4,055 | 132 s | **-63%** | -27% | 31% | 23% |
| Made-up, 40 s | 59 s, 4,315 | 164 s | **-64%** | -20% | 52% | **-25%** (worse) |

- **It passes**, without the CPU boost.
- **The forecast is worth having:** 33% on average. It is the first test in which it clears our 10%. With pods that start in 5 s it hardly matters, as one would expect.
- **Planning by waiting is not:** -5% on average. Keeping more spare room around the forecast, 10 times its average miss or more, does as well or better on the shop and at 40 s. So the gain comes from the forecast and enough room around its own misses, and not from the queueing formula.
- **The request weights just miss:** 0% on the shop and 18% on made-up applications, 9% on average where we asked for 10%. They stay, because without measured costs there is nothing to turn a forecast into pods, but we don't claim that telling requests apart makes the difference.
- **It works without a number of users**, better than we expected. The number still matters most where pods start slowly.
- **Costs 1.5 times what was measured:** -68% and -41%. Kubernetes looking every 5 s: -67% and -59%. Random pods: -60% and -34%.
- **Half the users expected:** -54%, -46%, -33%, -32%. **Twice:** less poor service still, but 12 to 37% more CPU than with the right number.
- **A fixed number of pods for the expected peak does well too**, if the number of users is right: on the shop 8 s at 3,600, a little less CPU than ours. When the mix changes it has 41 s, where ours has 9 s. It belongs in the paper as a comparison.

We don't change the method now, because this traffic has been used. The simpler form, more room and no formula, is the first thing to try if it is ever changed again.

### Why the cluster may say something else
The same simulator gives our *judged* method without the boost half as much poor service as Kubernetes at the same CPU. On the cluster it had 81 s against 106 s for Kubernetes by request rate, with 4% less CPU, and was worse than Prophet. So the simulator flatters us, and the lead on the cluster will be smaller than in the table. Prophet and Kubernetes with the boost aren't in this simulator.

## Is it new?
- **Not new:** sizing by a queueing formula, scaling that allows for an uncertain forecast ([SLO-Scaler](https://arxiv.org/abs/2608.18390), 2026), staffing for an uncertain crowd ([Bassamboo, Randhawa and Zeevi](https://doi.org/10.1287/mnsc.1100.1203), 2010), queueing with a forecast for autoscaling ([Lipari et al.](https://raw.gpm.name/research/publications/2025LipariDynamic.pdf), 2025). Each of them learns from hours of traffic or from practice workloads, or has one kind of request. A [2026 queueing autoscaler for language models](https://arxiv.org/abs/2609.20957) has no forecast.
- **Possibly new, and ours:** for a first launch without any history, the number of pods follows from costs measured before release and from a forecast that learns, during the launch, how wrong it usually is. It needs no extra CPU for running pods, and it also starts when nobody can say how many users will come. Two targeted searches on 2 January found no published work that does this. The library databases still need a person ([LITERATURE_SEARCH.md](LITERATURE_SEARCH.md)).
- **Not to be claimed yet:** any of it on a cluster. US patent 11,683,391, on predicting which services a request will need, was found but couldn't be read.

## What this does for the four problems
| Problem | Now |
| --- | --- |
| The gain was the borrowed boost | A method without it passes in simulation. The cluster has to confirm it |
| The forecast didn't help | It saves a third of the poor service in simulation. Train Ticket, whose pods start slowly, is the place to show it |
| The number of users was always right | Tested with half, twice and none. Never yet on a cluster |
| Small applications, one laptop | Unchanged. With Train Ticket's measured costs the simulation gives 16 s against 85 s, with at most 8 pods more than one each ([output](../simulation/waits-tickets.txt)) |

The [test plan](OWN_PART.md) was changed to fit.
