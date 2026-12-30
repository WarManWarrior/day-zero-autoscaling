"""Print Train Ticket's Kubernetes set-up: the 28 services a passenger needs, what they run on, and HAProxy at the front door.

  python3 manifests.py | kubectl apply -f -
  python3 manifests.py --registry | kubectl apply -f -      callers find pods as published, through Nacos (see docs/SECOND_APP.md)

ACTIONS is the one list of what passengers do; HAProxy's rules, the load script and the costs all use its names (r_door_<action>).
"""
import argparse
import json

# service: port. The images are the project's own, unchanged.
SERVICES = {
    "station": 12345, "train": 14567, "price": 16579, "config": 15679, "order": 12031, "order-other": 12032, "route": 11178, "basic": 15680,
    "seat": 18898, "travel": 12346, "travel2": 16346, "gateway": 18888, "auth": 12340, "user": 12342, "verification-code": 15678, "contacts": 12347,
    "assurance": 18888, "security": 11188, "station-food": 18855, "train-food": 19999, "food": 18856, "consign-price": 16110, "consign": 16111,
    "payment": 19001, "inside-payment": 18673, "notification": 17853, "cancel": 18885, "preserve": 14568}
# action: how its path begins at the front door. The longest match wins.
ACTIONS = {
    "login": "/api/v1/users/login", "stations": "/api/v1/stationservice/stations", "search": "/api/v1/travelservice/trips/left",
    "search_other": "/api/v1/travel2service/trips/left", "contacts": "/api/v1/contactservice/contacts", "insurance": "/api/v1/assuranceservice",
    "food": "/api/v1/foodservice/foods", "orders": "/api/v1/orderservice/order/refresh", "book": "/api/v1/preserveservice/preserve",
    "pay": "/api/v1/inside_pay_service/inside_payment", "cancel": "/api/v1/cancelservice/cancel"}
NAMESPACE, MAX_PODS, CORES, MEMORY = "tickets", 24, 0.5, 400
# Without these a service rests at about 320 MB instead of 250.
JAVA = "-Xss256k -XX:+UseSerialGC -XX:TieredStopAtLevel=1 -XX:MinHeapFreeRatio=10 -XX:MaxHeapFreeRatio=20"


def haproxy_config():
    rules = [f"  use_backend r_door_{a} if {{ path_beg {p} }}" for a, p in sorted(ACTIONS.items(), key=lambda x: -len(x[1]))]
    pods = f"  server-template s {MAX_PODS} ts-gateway-service.{NAMESPACE}.svc.cluster.local:{SERVICES['gateway']} maxconn 100"
    backends = [f"backend r_door_{a}\n{pods}" for a in ACTIONS]
    return "\n".join(["""global
  maxconn 8192
resolvers kube
  parse-resolv-conf
  accepted_payload_size 8192
  timeout resolve 1s
  timeout retry 1s
  hold valid 1s
  hold obsolete 0s
  hold nx 1s
defaults
  mode http
  balance leastconn
  timeout connect 2s
  timeout client 30s
  timeout server 25s
  timeout queue 5s
  default-server resolvers kube init-addr none
frontend passengers
  bind :8080
  http-request return status 200 if { path /health }""", *rules, *backends,
        "frontend metrics\n  bind :8404\n  http-request use-service prometheus-exporter if { path /metrics }", ""])


def deployment(name, container, **pod):
    return {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": name, "namespace": NAMESPACE}, "spec": {
        "replicas": 1, "selector": {"matchLabels": {"app": name}},
        "strategy": {"type": "RollingUpdate", "rollingUpdate": {"maxSurge": "100%", "maxUnavailable": 0}},
        "template": {"metadata": {"labels": {"app": name}}, "spec": {"containers": [{"name": name, **container}], **pod}}}}


def service(name, ports, **spec):
    return {"apiVersion": "v1", "kind": "Service", "metadata": {"name": name, "namespace": NAMESPACE}, "spec": {"selector": {"app": name}, "ports": ports, **spec}}


def env(**values):
    return [{"name": k, "value": str(v)} for k, v in values.items()]


def settings(name, registry):
    p = name.upper().replace("-", "_") + "_MYSQL_"
    out = {"JAVA_TOOL_OPTIONS": JAVA, "NACOS_ADDRS": "nacos:8848", "rabbitmq_host": "rabbitmq",
           p + "HOST": "mysql", p + "PORT": 3306, p + "DATABASE": "ts", p + "USER": "root", p + "PASSWORD": "root"}
    if not registry:
        # Plain names, answered by Kubernetes: a pod gets traffic as soon as it is ready, and none once it is told to stop.
        out |= {"SPRING_CLOUD_NACOS_DISCOVERY_ENABLED": "false", "SPRING_CLOUD_DISCOVERY_ENABLED": "false"}
        if name != "gateway":                           # its own load balancer (Ribbon) would look for the pods in the registry
            out["SPRING_AUTOCONFIGURE_EXCLUDE"] = "org.springframework.cloud.netflix.ribbon.RibbonAutoConfiguration"
    return out


def items(registry=False):
    yield {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NAMESPACE}}
    # The passwords are the public defaults of the benchmark. The database starts empty and fills itself, so every run begins the same.
    yield deployment("mysql", {"image": "mysql:5.7", "imagePullPolicy": "IfNotPresent", "args": ["--max-connections=1000"],
                               "env": env(MYSQL_ROOT_PASSWORD="root", MYSQL_DATABASE="ts"),
                               "readinessProbe": {"exec": {"command": ["mysql", "-h127.0.0.1", "-uroot", "-proot", "-e", "select 1", "ts"]}, "periodSeconds": 2, "timeoutSeconds": 5}})
    yield service("mysql", [{"port": 3306}])
    yield deployment("rabbitmq", {"image": "rabbitmq:3", "imagePullPolicy": "IfNotPresent"})
    yield service("rabbitmq", [{"port": 5672}])
    if registry:
        yield deployment("nacos", {"image": "nacos/nacos-server:2.0.1", "imagePullPolicy": "IfNotPresent",
                                   "env": env(MODE="standalone", JVM_XMS="256m", JVM_XMX="256m", JVM_XMN="128m")})
        yield service("nacos", [{"name": "http", "port": 8848}, {"name": "rpc", "port": 9848}])
    for name, port in SERVICES.items():
        full = f"ts-{name}-service"
        extra = env(**settings(name, registry))
        if name == "gateway" and not registry:
            extra += gateway_routes()
        yield deployment(full, {
            "image": f"codewisdom/{full}:1.0.0", "imagePullPolicy": "IfNotPresent", "ports": [{"containerPort": port}], "env": extra,
            "resources": {"requests": {"cpu": "50m", "memory": "200Mi"}, "limits": {"cpu": f"{round(1000 * CORES)}m", "memory": f"{MEMORY}Mi"}},
            "readinessProbe": {"tcpSocket": {"port": port}, "periodSeconds": 1, "failureThreshold": 300},
            "lifecycle": {"preStop": {"exec": {"command": ["sleep", "5"]}}},
        }, enableServiceLinks=False, terminationGracePeriodSeconds=20,
            initContainers=[{"name": "wait", "image": "mysql:5.7", "imagePullPolicy": "IfNotPresent",
                             "command": ["sh", "-c", "until mysqladmin -hmysql -uroot -proot ping >/dev/null 2>&1; do sleep 1; done"]}])
        # Callers use the plain name, so port 80. The gateway's own address lists its pods, so that HAProxy sees each one.
        yield service(full, [{"port": port}], clusterIP="None") if name == "gateway" else service(full, [{"port": 80, "targetPort": port}])
    yield {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "haproxy", "namespace": NAMESPACE}, "data": {"haproxy.cfg": haproxy_config()}}
    yield deployment("haproxy", {
        "image": "haproxy:2.8", "imagePullPolicy": "IfNotPresent", "volumeMounts": [{"name": "cfg", "mountPath": "/usr/local/etc/haproxy"}],
        "readinessProbe": {"httpGet": {"path": "/health", "port": 8080}, "periodSeconds": 1}}, volumes=[{"name": "cfg", "configMap": {"name": "haproxy"}}])
    yield service("haproxy", [{"name": "passengers", "port": 8080, "nodePort": 30080}, {"name": "metrics", "port": 8404, "nodePort": 30404}], type="NodePort")


def gateway_routes():
    """The gateway's own routes ask the registry (lb://). Replace them with plain addresses for the services passengers reach."""
    door = {"auth": "auth", "users": "auth", "stationservice": "station", "travelservice": "travel", "travel2service": "travel2", "contactservice": "contacts",
            "assuranceservice": "assurance", "foodservice": "food", "orderservice": "order", "preserveservice": "preserve",
            "inside_pay_service": "inside-payment", "cancelservice": "cancel", "verifycode": "verification-code"}
    routes = [{"id": path, "uri": f"http://ts-{name}-service", "predicates": [f"Path=/api/v1/{path}/**"]} for path, name in door.items()]
    return [{"name": "SPRING_APPLICATION_JSON", "value": json.dumps({"spring": {"cloud": {"gateway": {"routes": routes}}}})}]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--registry", action="store_true")
    print(json.dumps({"apiVersion": "v1", "kind": "List", "items": list(items(parser.parse_args().registry))}, indent=1))
