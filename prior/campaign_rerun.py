"""Two checks: (1) stored harness with demand made arm-independent; (2) day-zero launch."""
import math, json, statistics as st
from pathlib import Path
from cloudforge.evaluation import harness as h
from cloudforge.evaluation.arms import EXPERIMENT_CONFIGS
from cloudforge.evaluation.calibration import load_calibrations
from cloudforge.ast_intel.scorer import analyze_repository
from cloudforge.autoscaler.holt import step_holt_controller
from cloudforge.contracts.models import *
C=load_calibrations(Path('artifacts/gate_c/calibration'))
runs=h.run_campaign(Path('artifacts/gate_c/calibration'),EXPERIMENT_CONFIGS)
print('REPLICA-SECONDS (mean over 40 runs) | alloc mem GBs | p99 | SLA')
for c in EXPERIMENT_CONFIGS:
    r=[x for x in runs if x.config_label==c.config_label]
    print(f"{c.config_label:26s} {st.mean(x.replica_seconds for x in r):7.1f} {st.mean(x.allocated_mem_byte_seconds for x in r)/1e9:7.1f} {st.mean(x.p99_latency_ms for x in r):7.1f} {st.mean(x.sla_violation_rate for x in r):.4f}")
print('memory request bytes per replica: default',h.ARM_A_RESOURCES['requests_memory_bytes'],'calibrated',[h._resource_profile(EXPERIMENT_CONFIGS[-1],C[a]).memory_request_bytes for a in('fastapi','express')])
print('replica-seconds actually differing G vs E:',sum(a.replica_seconds!=b.replica_seconds for a,b in zip([x for x in runs if x.config_label.startswith('Arm-G')],[x for x in runs if x.config_label.startswith('Arm-E')])),'of 40')
print('max replicas ever needed is small: demand cores by scenario')
for app in('fastapi','express'):
    w=C[app].calibration.w_cpu_cal
    for s in('S1','S2','S3','S4'):
        d=[sum(w[k]*v for k,v in x.route_rates_rps.items()) for x in h.generate_scenario_windows(app,s,101)]
        print(app,s,'min',round(min(d),2),'max',round(max(d),2))
print('\nPRIORS (CPU-s/request)')
for app in('fastapi','express'):
    ast={r.route_id:r.w_cpu_static for r in analyze_repository(Path('benchmarks')/f'{app}_app',framework_hint=app)}
    for k,v in C[app].calibration.w_cpu_cal.items(): print(f'{k:28s} measured {v:.5f} ast {ast.get(k,float("nan")):.5f} uniform 0.00100')
