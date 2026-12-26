"""Measure each route's CPU cost with CloudForge's sandbox, 5 times, and keep the medians.

usage, from the kit folder:  python controllers/measure_costs.py v1   (then v2)
Needs CloudForge at the pinned commit 36a3c8f installed (pip install ../CloudForge). Its code is not changed.
Writes costs/<version>.json for the autoscalers and costs/<version>-raw.json with every repeat.
Never compare these with the load tests before the autoscalers are tuned and frozen.
"""
import json
import shutil
import statistics as st
import sys
import tempfile
from pathlib import Path

REPEATS, POD_CORES = 5, 0.5


def summarise(results):
    """Median of each number, plus each route's spread: (highest - lowest) / median."""
    routes = results[0].w_cpu_cal
    cost = {r: [x.w_cpu_cal[r] for x in results] for r in routes}
    name = lambda r: "r_" + r.rsplit("/", 1)[1]           # fastapi:GET:/matrix -> r_matrix
    return {
        "cpu_seconds": {name(r): st.median(v) for r, v in cost.items()},
        "pod_cores": min(POD_CORES, st.median(x.c_max_cpu_cores for x in results)),
        "startup_seconds": st.median(x.delta_t_boot_seconds for x in results),
        "spread": {name(r): (max(v) - min(v)) / st.median(v) for r, v in cost.items()},
    }


def main(version):
    from cloudforge.ast_intel.scorer import analyze_repository_full
    from cloudforge.calibration.calibrator import calibrate_from_sandbox, choose_priors
    from cloudforge.sandbox.resources import k6
    from cloudforge.sandbox.runner import run_sandbox_profiling

    kit, results = Path(__file__).resolve().parents[1], []
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(kit / "app" / f"app_{version}.py", Path(tmp) / "app.py")
        shutil.copy(kit / "app" / "requirements.txt", tmp)
        routes = analyze_repository_full(Path(tmp), framework_hint="fastapi").routes
    if len(routes) != 4:
        raise SystemExit(f"expected 4 routes, found {[r.route_id for r in routes]}")
    for i in range(REPEATS):
        data = run_sandbox_profiling(
            image_tag=f"pilot-app:{version}", app_name="pilot", framework="fastapi", routes=routes,
            probe_path="/health", k6_script=Path(k6.__file__).parent / "orthogonal_probe.js",
            window_duration_seconds=10.0, cpus=2.0, capacity_cfs_quota_cores=POD_CORES)
        errors = sum(w.http_error_count for w in data.windows)
        if errors:
            raise SystemExit(f"repeat {i + 1}: {errors} failed requests; fix this before measuring again")
        results.append(calibrate_from_sandbox(data, routes, fallback=choose_priors(data, routes)))
        print(f"repeat {i + 1} of {REPEATS} done", flush=True)
    out = kit / "costs"
    out.mkdir(exist_ok=True)
    (out / f"{version}-raw.json").write_text(json.dumps([r.model_dump(mode="json") for r in results], indent=1))
    (out / f"{version}.json").write_text(json.dumps(summarise(results), indent=2))
    print((out / f"{version}.json").read_text())


if __name__ == "__main__":
    if sys.argv[1:] not in (["v1"], ["v2"]):
        raise SystemExit(__doc__)
    main(sys.argv[1])
