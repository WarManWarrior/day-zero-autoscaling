# First launch of the shop with real traffic patterns
The design, scoring and success rule are in [docs/REAL_TRAFFIC.md](../../docs/REAL_TRAFFIC.md). Results go to
`pilot/results/real-traffic-shop/`.

- `shop_study.py`: deploys the shop, starts one autoscaler per service, sends the load, records, judges and draws
- `scaler.py`: runs the pilot's autoscaler, or the Prophet one, for all 12 services in one container
- `tune.py`: trial runs that choose every autoscaler's setting ([plan and rule](../../docs/TRIALS.md)). `patterns/`: the traffic they use
- `tune.py run --beside-prophet`: the practice runs in [docs/PRACTICE_PROPHET.md](../../docs/PRACTICE_PROPHET.md)
- `judged.py`: the judged runs of the newest method ([docs/JUDGED_SHOP.md](../../docs/JUDGED_SHOP.md))
- `capacity.py`: measures how much less work a pod does when more of the shop runs ([plan](../../docs/PRACTICE_RUNS.md))
- `costs.json`, `order.json`: measured costs and run order, committed before the first judged run
- `runs/`: raw data of the judged runs. `discarded/`: attempts with a missing record. `trials/`: trial runs, never judged

## Run it
Needs the pilot's cluster with KEDA, and the images `shop:1`, `redis:7.4-alpine`, `haproxy:2.8` and Prometheus in it. Any `pilot-controllers`
image will do, because the code is mounted from this repository. Don't use the machine for anything else during a run.
```bash
python3 -c "import shop_study; shop_study.deploy()" && (cd .. && python3 measure.py)     # on an idle machine
python3 shop_study.py costs && python3 shop_study.py loaded
python3 shop_study.py trial fixed 4              # then one trial of each autoscaler
nohup python3 shop_study.py run >> log.txt 2>&1 &
python3 shop_study.py judge && python3 shop_study.py graphs
```
`LOAD_CPUS` and `SCALER_CPUS` say which processors the load generator and our containers use (10-11 and 12-13 by default). Give the cluster's
node the others.
