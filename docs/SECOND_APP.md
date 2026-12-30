# The second application (30 December 2026)

**Choice: Train Ticket, without its administration pages. Checked on one cloud machine; not yet run on the laptop or with an autoscaler.**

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

That leaves about 3 GB, or roughly 8 to 10 extra pods, before Kubernetes takes its share. **It is tight.** If a short trial shows it is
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

## What could spoil a test
- **New pods may get no traffic at first.** Services find each other through a registry (Nacos) and balance the load themselves, so a pod can be
  ready before its callers know it. Measure this delay; if it is long, send calls through Kubernetes services instead.
- **Java is slow for its first requests.** The first search took 5 s and later ones 0.2 s. A new pod isn't at full speed when it says it is ready.
- **Bookings add up.** Listing orders gets slower as orders are added, so every run needs a fresh database.
- **Memory grows under load.** The figures above are at rest.

## Next
1. Kubernetes set-up with HAProxy counting requests at the front door, CPU limits, and a load script with a written mix.
2. Measure costs in every service, as for the shop.
3. A short trial on the laptop, when the owner says so: does it stay up with 600 users, and do added pods get traffic?
4. Only then fix the rule and patterns for judged runs.
