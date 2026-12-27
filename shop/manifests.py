"""Print the shop's Kubernetes set-up: 12 services, Redis and HAProxy.  python3 manifests.py | kubectl apply -f -

SERVICES is the one list of services and routes; HAProxy's rules, measure.py and the tests all read it.
Every call, from shoppers and between services, passes HAProxy and is counted under r_<service>_<route>.
"""
import argparse
import json

# service: (CPU limit in millicores, memory limit in Mi, {path: requests one pod takes at once})
# Heavy routes take few at once, so waiting happens in HAProxy's queue, where autoscalers can see it.
SERVICES = {
    "storefront": (500, 256, {p: 64 for p in ("/", "/search", "/product", "/cart", "/cart/add", "/checkout", "/currency",
                                              "/account", "/login", "/photo", "/report")}),
    "catalog": (500, 192, {"/catalog/shelf": 32, "/catalog/products": 32, "/catalog/search": 8}),
    "currency": (200, 128, {"/currency/convert": 32}),
    "cart": (200, 128, {"/cart/view": 32, "/cart/add": 32, "/cart/empty": 32}),
    "recommendations": (500, 256, {"/recommendations/for": 8}),
    "accounts": (500, 128, {"/accounts/login": 4}),
    "photos": (500, 512, {"/photos/review": 2}),
    "checkout": (200, 128, {"/checkout/order": 32}),
    "payment": (200, 128, {"/payment/charge": 32}),
    "shipping": (200, 128, {"/shipping/quote": 32}),
    "receipts": (500, 192, {"/receipts/order": 8}),
    "reports": (500, 384, {"/reports/sales": 2}),
}
NAMESPACE, MAX_PODS = "shop", 24


def backend(service, path):
    """HAProxy's name for a route: r_catalog_search, r_storefront_cart_add, r_storefront_home."""
    route = path.strip("/").removeprefix(f"{service}/") if service != "storefront" else path.strip("/")
    return f"r_{service}_{route.replace('/', '_') or 'home'}"


def haproxy_config():
    shoppers, internal, backends = [], [], []
    for service, (_, _, routes) in SERVICES.items():
        for path, at_once in routes.items():
            name = backend(service, path)
            (shoppers if service == "storefront" else internal).append(f"  use_backend {name} if {{ path {path} }}")
            backends.append(f"backend {name}\n  server-template s {MAX_PODS} {service}.{NAMESPACE}.svc.cluster.local:8000"
                            f" maxconn {at_once}")
    return "\n".join([
        """global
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
  timeout server 15s
  timeout queue 2s
  default-server resolvers kube init-addr none
frontend shoppers
  bind :8080
  http-request return status 200 if { path /health }""", *shoppers,
        "frontend internal\n  bind :8081", *internal, *backends,
        "frontend metrics\n  bind :8404\n  http-request use-service prometheus-exporter if { path /metrics }", ""])


def deployment(name, container, replicas=1, **pod):
    return {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": name, "namespace": NAMESPACE}, "spec": {
        "replicas": replicas, "selector": {"matchLabels": {"app": name}},
        "strategy": {"type": "RollingUpdate", "rollingUpdate": {"maxSurge": "100%", "maxUnavailable": 0}},
        "template": {"metadata": {"labels": {"app": name}}, "spec": {"containers": [{"name": name, **container}], **pod}}}}


def service(name, ports, **spec):
    return {"apiVersion": "v1", "kind": "Service", "metadata": {"name": name, "namespace": NAMESPACE},
            "spec": {"selector": {"app": name}, "ports": ports, **spec}}


def items(image="shop:1", start_delay=12):
    yield {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": NAMESPACE}}
    for name, (cpu, memory, _) in SERVICES.items():
        size = {"cpu": f"{cpu}m", "memory": f"{memory}Mi"}
        env = {"SERVICE": name, "MODULE": "app", "START_DELAY": str(start_delay)}
        yield deployment(name, {
            "image": image, "imagePullPolicy": "Never", "ports": [{"containerPort": 8000}],
            "env": [{"name": k, "value": v} for k, v in env.items()],
            "resources": {"requests": size, "limits": size},
            "readinessProbe": {"httpGet": {"path": "/health", "port": 8000}, "periodSeconds": 1, "failureThreshold": 60,
                               "timeoutSeconds": 5},
            "lifecycle": {"preStop": {"exec": {"command": ["sleep", "5"]}}},
        }, terminationGracePeriodSeconds=20)
        yield service(name, [{"port": 8000}], clusterIP="None")  # no virtual IP: HAProxy sees each pod
    yield deployment("redis", {"image": "redis:7.4-alpine", "args": ["--save", "", "--appendonly", "no"],
                               "resources": {"requests": {"cpu": "100m", "memory": "64Mi"}, "limits": {"memory": "128Mi"}}})
    yield service("redis", [{"port": 6379}])
    yield {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "haproxy", "namespace": NAMESPACE},
           "data": {"haproxy.cfg": haproxy_config()}}
    yield deployment("haproxy", {
        "image": "haproxy:2.8", "volumeMounts": [{"name": "cfg", "mountPath": "/usr/local/etc/haproxy"}],
        "readinessProbe": {"httpGet": {"path": "/health", "port": 8080}, "periodSeconds": 1},
        "resources": {"requests": {"cpu": "500m", "memory": "256Mi"}, "limits": {"memory": "512Mi"}},
    }, volumes=[{"name": "cfg", "configMap": {"name": "haproxy"}}])
    yield service("haproxy", [
        {"name": "shoppers", "port": 8080, "nodePort": 30080}, {"name": "internal", "port": 8081, "nodePort": 30081},
        {"name": "metrics", "port": 8404, "nodePort": 30404}], type="NodePort")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image", default="shop:1")
    parser.add_argument("--start-delay", type=int, default=12, help="seconds added to every pod's start")
    args = parser.parse_args()
    print(json.dumps({"apiVersion": "v1", "kind": "List", "items": list(items(args.image, args.start_delay))}, indent=1))
