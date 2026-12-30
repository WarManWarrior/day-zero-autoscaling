"""Try the second application, Train Ticket, on one Docker machine. No Kubernetes: that is manifests.py, load.js and measure.py.

  python3 train_ticket.py up         start the 28 services a passenger needs, with MySQL, Nacos and RabbitMQ (about 4 minutes, 8 GB)
  python3 train_ticket.py journey    log in, search, book, pay and cancel once
  python3 train_ticket.py costs      CPU milliseconds of each action in every service, one at a time
  python3 train_ticket.py down

The passwords are the public defaults of the benchmark's demo data.
"""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

NET, TAG = "train-ticket", "1.0.0"
SERVICES = ("station train price config order order-other route basic seat travel travel2 gateway auth user verification-code contacts assurance "
            "security station-food train-food food consign-price consign payment inside-payment notification cancel preserve").split()
SUPPORT = {"mysql": ["-e", "MYSQL_ROOT_PASSWORD=root", "-e", "MYSQL_DATABASE=ts", "mysql:5.7", "--max-connections=1000"],
           "nacos": ["-e", "MODE=standalone", "-e", "JVM_XMS=256m", "-e", "JVM_XMX=256m", "-e", "JVM_XMN=128m", "nacos/nacos-server:2.0.1"],
           "rabbitmq": ["rabbitmq:3"]}
# Without these a service rests at about 320 MB instead of 250 and took 29 s to start instead of about 13.
JAVA = "-Xss256k -XX:+UseSerialGC -XX:TieredStopAtLevel=1 -XX:MinHeapFreeRatio=10 -XX:MaxHeapFreeRatio=20"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def docker(*args, check=True):
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check).stdout.strip()


def up():
    docker("network", "create", NET, check=False)
    for name, args in SUPPORT.items():
        docker("run", "-d", "--name", name, "--network", NET, *args)
    time.sleep(30)
    for s in SERVICES:
        prefix = s.upper().replace("-", "_") + "_MYSQL_"
        env = {"NACOS_ADDRS": "nacos:8848", "JAVA_TOOL_OPTIONS": JAVA, prefix + "HOST": "mysql", prefix + "PORT": "3306",
               prefix + "DATABASE": "ts", prefix + "USER": "root", prefix + "PASSWORD": "root"}
        docker("run", "-d", "--name", f"ts-{s}-service", "--network", NET, "--cpus=1", "--memory=2g",
               *(x for k, v in env.items() for x in ("-e", f"{k}={v}")), f"codewisdom/ts-{s}-service:{TAG}")
        time.sleep(6)                                   # all at once on a few processors, they take four times as long
    print("started; give the last ones half a minute")


def down():
    docker("rm", "-f", *SUPPORT, *(f"ts-{s}-service" for s in SERVICES), check=False)
    docker("network", "rm", NET, check=False)


class Passenger:
    def __init__(self, door=None):
        door = door or "http://" + docker("inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", "ts-gateway-service") + ":18888"
        self.base = door + "/api/v1/"
        self.headers = {"Content-Type": "application/json"}
        user = self.call(*self.login())["data"]
        self.headers["Authorization"] = "Bearer " + user["token"]
        self.id = user["userId"]
        self.contact = self.call(*self.contacts())["data"][0]["id"]

    def call(self, method, path, body=None):
        request = urllib.request.Request(self.base + path, method=method, headers=self.headers, data=None if body is None else json.dumps(body).encode())
        with OPENER.open(request, timeout=90) as reply:
            return json.loads(reply.read())

    def login(self):
        return "POST", "users/login", {"username": "fdse_microservice", "password": "111111"}

    def contacts(self):
        return "GET", f"contactservice/contacts/account/{self.id}"

    def search(self, service="travelservice", start="shanghai", end="suzhou"):
        return "POST", f"{service}/trips/left", {"startPlace": start, "endPlace": end, "departureTime": "2027-01-10 00:00:00"}

    def orders(self):
        no = {k: False for k in ("enableStateQuery", "enableTravelDateQuery", "enableBoughtDateQuery")}
        return "POST", "orderservice/order/refresh", {"loginId": self.id, **no, **dict.fromkeys(("travelDateStart", "travelDateEnd", "boughtDateStart", "boughtDateEnd"))}

    def book(self):
        return "POST", "preserveservice/preserve", {
            "accountId": self.id, "contactsId": self.contact, "tripId": "D1345", "seatType": "2", "date": "2027-01-10", "from": "shanghai", "to": "suzhou",
            "assurance": "0", "foodType": 0}

    def actions(self):
        return {"log in": self.login(), "list stations": ("GET", "stationservice/stations"), "search fast trains": self.search(),
                "search other trains": self.search("travel2service", "nanjing", "shanghai"), "my contacts": self.contacts(),
                "insurance types": ("GET", "assuranceservice/assurances/types"), "food on the train": ("GET", "foodservice/foods/2027-01-10/shanghai/suzhou/D1345"),
                "my orders": self.orders(), "book": self.book()}


def journey():
    p, order = Passenger(), None
    for name, a in p.actions().items():
        began, reply = time.time(), p.call(*a)
        print(f"{name:20} {time.time() - began:5.2f} s  {reply['msg']}")
    order = next(o["id"] for o in p.call(*p.orders())["data"] if o["status"] == 0)
    print("pay:", p.call("POST", "inside_pay_service/inside_payment", {"orderId": order, "tripId": "D1345"})["msg"])
    print("cancel:", p.call("GET", f"cancelservice/cancel/{order}/{p.id}")["msg"])


def costs(count=100):
    ids = {n: docker("inspect", "-f", "{{.Id}}", n) for n in [*SUPPORT, *(f"ts-{s}-service" for s in SERVICES)]}

    def used():
        out = {}
        for n, i in ids.items():
            old, new = Path(f"/sys/fs/cgroup/cpuacct/docker/{i}/cpuacct.usage"), Path(f"/sys/fs/cgroup/system.slice/docker-{i}.scope/cpu.stat")
            out[n] = int(old.read_text()) / 1e6 if old.exists() else int(new.read_text().split()[1]) / 1e3
        return out

    p = Passenger()

    def repeat(action, n):
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: p.call(*action), range(n)))
    for a in p.actions().values():
        repeat(a, 60)                                   # Java gets faster as it warms up
    a, _, b = used(), time.sleep(10), used()
    idle = {n: (b[n] - a[n]) / 10 for n in ids}
    print(f"idle: {sum(idle.values()) / 1000:.2f} cores")
    for name, action in p.actions().items():
        n = count // 3 if name == "book" else count
        a, began = used(), time.time()
        repeat(action, n)
        took, b = time.time() - began, used()
        each = {s: (b[s] - a[s] - idle[s] * took) / n for s in ids}
        top = sorted(each.items(), key=lambda x: -x[1])[:5]
        print(f"{name:20} {sum(each.values()):4.0f} ms; {', '.join(f'{s} {v:.0f}' for s, v in top)}")


if __name__ == "__main__":
    {"up": up, "journey": journey, "costs": costs, "down": down}[sys.argv[1]]()
