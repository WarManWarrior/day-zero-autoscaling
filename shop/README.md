# Test shop
An online shop made of 12 small services, for the main study. It has the same shape as Online Boutique, the base paper's app,
and adds requests that are heavy on CPU and on memory. It is not part of the pilot, and no autoscaler has been compared on it.

```mermaid
flowchart LR
  U[Shoppers<br/>load.js] --> H[HAProxy<br/>counts every call, by route]
  H --> S[storefront<br/>web pages]
  S -- through HAProxy --> C[catalog<br/>products, search]
  S --> X[currency]
  S --> K[cart] --> R[(Redis)]
  S --> N[recommendations]
  S --> A[accounts<br/>sign-in]
  S --> P[photos]
  S --> E[reports]
  S --> O[checkout]
  O --> K & C & Q[shipping] & Y[payment] & T[receipts]
```
Calls between services are drawn as direct arrows, but all of them go through HAProxy.

## Why not Online Boutique itself
Its services talk to each other over gRPC, which our method can't read, and as far as we know it has no sign-in, photo or
report requests, so its work is light throughout. This shop uses plain HTTP and FastAPI, like the pilot app. It doesn't replace
Online Boutique in a direct comparison with the base paper: results from a different app can't be set beside that paper's
numbers. Keep Online Boutique, unchanged, as a second app if that comparison is wanted.

## What each request costs
Measured with `measure.py` in a cloud container on 27 December 2026, one request at a time. CPU ms is the total over all
services. **Measure again on the machine used for the study**; these figures only show the spread.

| Shopper's action | Route | CPU ms | Kind |
| --- | --- | --- | --- |
| Change currency | `/currency` | 1.1 | cheap |
| Add to cart | `/cart/add` | 2.6 | cheap |
| Browse a shelf | `/` | 4.2 | cheap |
| Search | `/search` | 4.7 | cheap |
| See the cart | `/cart` | 4.8 | cheap |
| See a product, with suggestions | `/product` | 10.9 | medium |
| Check out, with a PDF receipt | `/checkout` | 13.8 | medium |
| Sign in | `/login` | 92 | heavy on CPU |
| Add a 12-megapixel review photo | `/photo` | 431 | heavy on CPU and memory: 133 MB extra |
| Download a quarter's sales | `/report` | 840 | heavy on CPU and memory: 88 MB extra |

The heavy work is ordinary shop work, and none of it is padding. Sign-in uses the 600,000 hashing rounds that
[OWASP recommends](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). Photos are turned
upright and saved in three sizes. A report covers about 150,000 order lines. Data is made up, from fixed seeds.

`measurements/cloud-2026-12-27/` has the full tables, by service.

### Second releases
Two services have a second release (`MODULE=app_v2`), so the study can include a change in cost:
- **catalog, costlier:** search forgives typing mistakes. 1.4 ms became 2.6 ms.
- **recommendations, cheaper:** suggestions are worked out at start-up and looked up. 5.1 ms became 0.6 ms.

## Files
- `services/`: one folder per service, one image for all. `SERVICE` picks which one a pod runs
- `manifests.py`: the list of services, routes and pod sizes. Prints the Kubernetes set-up, including HAProxy's rules
- `load.js`: the shoppers, as 600 waiting users, as users who follow a real app's traffic, or as a fixed arrival rate, with a mixed, cheap or heavy set of actions
- `measure.py`: CPU and memory per request. Writes costs in the format `pilot/controllers/day_zero.py` reads
- [`study/`](study/README.md): five autoscalers compared on this shop at first launch, with real traffic patterns

## Run it
Needs a cluster whose node has at least 6 free processors, and Docker. It uses the pilot's ports, so **don't start it while the
pilot is running**.
```bash
cd shop
docker build -t shop:1 services
k3d image import shop:1 -c <cluster>
python3 manifests.py | kubectl apply -f -
python3 measure.py                                     # writes to out/
docker run --rm --network host -v "$PWD/load.js:/load.js:ro" grafana/k6:2.4.0 \
  run --no-usage-report -e USERS=600 -e OUT=/tmp /load.js
```
The commands assume the node's ports 30080 (shop), 30081 (between services) and 30404 (HAProxy's counts) are reachable on
`localhost`. To release a second version: `kubectl -n shop set env deploy/catalog MODULE=app_v2`.

Tests need no cluster: `pip install pytest -r shop/services/requirements.txt && python -m pytest shop/tests`

The shop is for a lab only. Reports need no sign-in, every account has the same password, and card payments are pretend.

## Does it need scaling?
Yes. In the cloud container (4 processors, k3s, pods held to their CPU limits, about a minute per run):

| Load | Pods | Product page, p95 | Failed product pages | Failed photos |
| --- | --- | --- | --- | --- |
| 600 users | 1 of each | 8.9 s | 56% | 28% |
| 400 users | 1 of each | 6.7 s | 15% | 8% |
| 400 users | 4 photos; 2 storefront, recommendations, accounts, reports | 0.10 s | 0% | 0% |

The photo service also ran out of memory once in the first two runs, at 384 MB. Its limit is now 512 MB. A repeat with 600
users on one pod each finished without that, with 3.6% of photos failing. These are set-up checks, not results.

From the measured costs, 200 requests/s of the mixed actions needs about 3.2 busy processors, spread like this: photos 0.9,
storefront 0.7, reports 0.5, recommendations 0.4, accounts 0.35, the rest under 0.4 together. Sign-ins, photos and reports are 3% of actions
and 55% of the CPU. 600 users on a cluster with enough room to scale has **not been run**: the container is too small.

## What our autoscaler can do with it
`day_zero.py` was tried on the shop, unchanged:

| | |
| --- | --- |
| Reading traffic between services | Works, because those calls pass HAProxy too |
| As it stands | Not usable. It reads every route HAProxy reports and stops deciding when it meets one without a cost |
| Showing each copy of it one service's routes | Works. With one copy each for storefront, photos, recommendations, accounts and reports, all five scaled during a 400-user run |

That filter was a throwaway wrapper. What the main study needs, in order. [`study/`](study/README.md) now has first versions of 1 to 3:
1. **A route filter**, so that one autoscaler runs per service. A few lines.
2. **Smoother counting of rare, heavy requests.** Photos arrive about once a second, so counts over 5 s jump around. The method took
   that for growth and went to 7 photo pods, when 4 had been enough at that load.
3. **Demand from the front door.** A service only sees calls that reach it. While the storefront is short of capacity, it holds
   back calls to everything behind it, so services scale one after another. `measure.py` already records what each shopper
   action costs in every service, which is the input for scaling them all at once.
4. **Memory.** The method counts CPU only. Here HAProxy limits photos and reports to 2 at once per pod, which protects their memory. Since 30 December the method can count memory too ([how](../docs/CPU_FIX.md#memory)); this shop has no memory costs file yet.

These are changes to the method. Settle them, and tune every competitor as carefully, before any judged run.

## Limits to state in the paper
- We wrote the shop and chose how often each action happens. The shares come from no real shop's records. Fix them before any autoscaler runs,
  and report the cheap and heavy sets as well as the mixed one.
- 600 users making 300 requests each in 15 minutes is the base paper's load. One simulated user stands for a stream of visitors.
- Real shops often do photo and report work in a background queue. Here the shopper waits for it.
- Redis and HAProxy aren't scaled.
- CloudForge's sandbox hasn't been tried on these services. They need each other and use POST requests, which the pilot app
  didn't. `measure.py` measures costs without it.
