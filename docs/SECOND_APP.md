# The second application (30 December 2026)

**Choice: Train Ticket, without its administration pages. It runs on a Kubernetes test cluster in the cloud, and our autoscaler has scaled it
once as a set-up check. It has not run on the laptop, and no autoscalers have been compared on it.** Files: [`second-app/`](../second-app/README.md)

The owner wants a second application that is heavy, has many routes, is close to a production system, and isn't our own shop. It
doesn't have to be built.

| Application | What it is | Why or why not |
| --- | --- | --- |
| **[Train Ticket](https://github.com/FudanSELab/train-ticket)** | Train booking. Java, 45 service folders, 262 route declarations, MySQL. Apache-2.0 | Closest to a large company's system, and used in autoscaling research ([PBScaler](https://arxiv.org/abs/2303.14620)). One search passes through 10 services. Last changed in November 2022 |
| [Mastodon](https://github.com/mastodon/mastodon) | Social network people really use. Ruby, AGPL-3.0 | The most real, with a very large API. But nearly all of it is one web service, so it can't test scaling many services |
| [DeathStarBench Social Network](https://github.com/delimitrou/DeathStarBench) | Posts and timelines. C++ | About ten front-door routes, and light requests |
| DeathStarBench Hotel Reservation | Hotel search and booking. Go | Suggested first. Too few routes and too light |
| [Online Boutique](https://github.com/GoogleCloudPlatform/microservices-demo) | The base paper's shop | Another shop, and light. Still needed to compare numbers with the base paper |

## Does it fit on the laptop?
The laptop has 16 GB, and Docker gets about 11 GB of it. This was measured in a cloud container with 4 processors and 16 GB, using
`second-app/train_ticket.py`. No Kubernetes was involved.

| | Measured |
| --- | --- |
| As published, one service at rest | about 320 MB, so all of them need roughly 14 GB before any scaling: **doesn't fit** |
| With smaller Java settings | about 250 MB |
| The 28 services a passenger needs, with database, registry and queue | **8 GB at rest** |
| Those 28 services | 192 of the 262 route declarations; log in, search, book, pay and cancel all worked |
| Start-up of one service | about 13 s with a processor to itself; 45 s when seven start together |

That leaves about 3 GB for extra pods and Kubernetes itself. **It is tight.** If a short trial shows it is
too tight, food, parcels and notifications could probably go (6 services and the queue, about 1.6 GB; not tried). Otherwise it needs a machine with 32 GB.

## What its requests cost
CPU of the whole application per action, sent four at a time after warming up. Measured twice, on newly started services; both figures are shown:

| Action | CPU | Busiest services |
| --- | --- | --- |
| Book | 161-183 ms | order, preserve, basic |
| Log in | 110-113 ms | auth |
| Search, fast trains / other trains | 68-77 / 62-78 ms | spread over 10 services |
| Food on the train | 34-42 ms | food |
| My orders | 9-11 ms | order |
| Stations, contacts, insurance | 6-8 ms | their own service |

With 20% searches, 3% log-ins, 2% bookings and the rest light, 600 users asking every 3 s would need about 5 to 6 processors. That mix is an
example, not a decision.

## On Kubernetes
Checked on a cloud cluster with 4 processors and 16 GB, with every action working:

- **Copies need to be small.** With one processor each, nearly every service could serve 600 users with a single copy, so there would be nothing to scale.
  Copies now get half a processor.
- **They start slowly:** 20 to 31 s, 27 on average, against 13 s on the shop. That makes a late decision costlier.
- **Memory:** the 28 services peaked at 6.5 GB together, about 230 MB each, after some hundred requests of each kind.
- **New copies get work at once.** Three services were given a second copy under load. Four seconds after they were ready, the new copies were
  doing 67-88% of the work.
- **The registry is left out.** Callers use plain Kubernetes names instead of asking Nacos, by settings alone. That saves 0.6 GB and one source of delay.
  `manifests.py --registry` keeps it as published, but that version hasn't been tried.

### Our autoscaler on it, once
`scaler.py steady` ran unchanged for 3.5 minutes with 100 users: only its command line named the application. It made 1,108 decisions for 28 services
without an error, and gave four of them more copies. All 3,860 requests were answered properly. To make so few users need scaling, it was told
that a copy can use only 0.1 processor. So this shows that it works on another application, not how well.

## What could spoil a test
- **Few services will scale.** By the measured costs, 600 users with the draft mix need more than one copy of about three services (log-in, orders and
  the gateway). A mix with more searches scales about nine, but needs about 10 more copies, or roughly 10 GB in all. That is the laptop's limit.
- **Java is slow for its first requests.** The first search took 3 to 6 s and later ones 0.1 to 0.2 s. A new pod isn't at full speed when it says it is ready.
- **Bookings add up.** Listing orders gets slower as orders are added, so every run needs a fresh database.
- **Costs measured on pods that aren't full can be too low.** On the shop that made one competitor's target unreachable. Check them with full pods.

## Next
**2 January 2027:** the plan for its judged test is in [OWN_PART.md](OWN_PART.md), test B.
1. Done on 31 December 2026: it stays up with 600 passengers and both mixes fit, the one with more searches with about 1 GB to spare
   ([check](../pilot/results/train-ticket-check/README.md)). At most three services scaled, so it needs smaller copies or heavier use before it can compare autoscalers.
2. Check the costs with full pods, then tune every autoscaler equally.
3. Only then fix the mix, the rule and the traffic patterns for judged runs.
