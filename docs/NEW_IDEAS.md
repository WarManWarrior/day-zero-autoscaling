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
