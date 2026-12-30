# Train Ticket, the second application
Why it was chosen, whether it fits on the laptop and what could go wrong: [`docs/SECOND_APP.md`](../docs/SECOND_APP.md). Its images are the project's own,
unchanged. **No autoscaler has been compared on it.**

| File | What it does |
| --- | --- |
| `manifests.py` | Kubernetes set-up: 28 services with half a processor and 400 MB each, MySQL, RabbitMQ, and HAProxy counting each action at the front door |
| `load.js` | Passengers for k6, with fixed numbers or a real app's traffic pattern. The mix of actions is a draft |
| `measure.py` | CPU of each action in every service. Writes `costs.json` |
| `costs.json` | Measured in the cloud on 30 December 2026. Measure again on the machine the tests run on |
| `fit.py` | Check with 600 passengers: does it stay up, and which mix of actions fits in memory? |
| `train_ticket.py` | The same services with Docker alone, for a quick look |

```bash
cd second-app
python3 manifests.py | kubectl apply -f -       # node ports 30080 (front door) and 30404 (HAProxy's counts); ready in 3-4 minutes
python3 measure.py                              # about 15 minutes
docker run --rm --network host -v "$PWD/load.js:/load.js:ro" grafana/k6:2.4.0 run --no-usage-report -e USERS=100 -e OUT=/tmp /load.js
```
Our autoscaler, for all 28 services, from the repository's root with `PYTHONPATH=pilot/controllers`:
```bash
python shop/study/scaler.py steady --costs second-app/costs.json --max-pods 4 --namespace tickets --front-door r_door_ --metrics-url http://localhost:30404/metrics
```
It uses the same ports as the pilot and the shop, so run only one of them at a time.
