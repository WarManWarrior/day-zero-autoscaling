"""python -m pytest tests   (needs kubernetes, prophet and pytest)"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "controllers"))
from measure_costs import summarise
from prophet_scaler import ProphetPolicy, cores, forecast, read_cpu


def test_cpu_quantities():
    assert [cores(q) for q in ("250m", "500000000n", "100u", "2")] == pytest.approx([0.25, 0.5, 1e-4, 2])


def test_read_cpu_sums_pods():
    pod = lambda t, c: {"timestamp": t, "containers": [{"usage": {"cpu": c}}]}
    api = SimpleNamespace(list_namespaced_custom_object=lambda *a, **k: {"items": [pod("10:00:05Z", "300m"), pod("10:00:09Z", "200m")]})
    assert read_cpu(api) == ("10:00:09Z", pytest.approx(0.5))


def test_follows_hpa_rule_until_four_readings():
    p = ProphetPolicy(25)
    for i in range(3):
        p.add(i * 15.0, 0.5)
    assert p.expected is None
    assert p.decide(30.0, current=1) == 2          # 0.5 / 0.35 = 1.43
    assert p.decide(35.0, current=2) == 2          # the same stale reading must not add more


def test_forecast_follows_a_steady_rise():
    rise = [(i * 15.0, 0.1 * i) for i in range(12)]                 # 1.1 cores now, +0.1 per 15 s
    assert forecast(rise, 30) == pytest.approx(1.3, abs=0.1)


def test_history_from_v1_is_used_at_once_but_does_not_block_reacting():
    p = ProphetPolicy(25, history=[(i * 15.0, 1.6) for i in range(240)])
    p.add(0.0, 1.6)
    assert p.expected == pytest.approx(1.6, abs=0.1)
    p.add(15.0, 2.4)                                                # v2: five pods now nearly full
    assert p.decide(15.0, current=5) >= 7


def test_costs_are_medians_and_capped_at_the_pod_size():
    r = [SimpleNamespace(w_cpu_cal={"fastapi:GET:/matrix": c}, c_max_cpu_cores=0.8, delta_t_boot_seconds=15) for c in (1, 2, 4)]
    s = summarise(r)
    assert s["cpu_seconds"] == {"r_matrix": 2} and s["pod_cores"] == 0.5 and s["spread"]["r_matrix"] == 1.5
