import math,random,statistics as st
from pathlib import Path
from cloudforge.evaluation.calibration import load_calibrations
from cloudforge.ast_intel.scorer import analyze_repository
from cloudforge.autoscaler.holt import step_holt_from_demand
from cloudforge.contracts.models import *
C=load_calibrations(Path('artifacts/gate_c/calibration'))
CAP=0.9; TH=.75; NMAX=1000; HOR=600
def run(kind,app,rng,boot,load,w=None,tick=5,n0=1,pattern='step'):
    true=C[app].calibration.w_cpu_cal; ks=list(true)
    mix=[rng.random()**2+.02 for _ in ks]; s=sum(mix); mix=[m/s for m in mix]
    cost=sum(m*true[k] for m,k in zip(mix,ks)); est=sum(m*(w or true)[k] for m,k in zip(mix,ks))
    peak=load/cost            # rps chosen so that true demand = load cores
    n=n0; pend=[]; want=n0
    state=RuntimeAutoscalerState(delta_t_boot_seconds=boot,c_max_cpu_cores=CAP,c_max_mem_bytes=10**9,current_replicas=n0,last_scale_timestamp=0)
    cfg=AutoscalerConfig(tau_seconds=tick,n_min=1,n_max=NMAX)
    unmet=tot=over=0; ready=None
    for t in range(HOR):
        for r,k in list(pend):
            if t>=r: n=max(n,k); pend.remove((r,k))
        rps=peak*(min(1,(t+1)/120) if pattern=='ramp' else 1)
        d=rps*cost; served=min(d,n*CAP); unmet+=d-served; tot+=d; over+=max(0,n*CAP*TH-d)
        if t>0 and t%tick==0:
            util=served/(n*CAP)
            if kind=='hpa':
                x=math.ceil(n*util/.7) if util>.77 else n
                new=min(x,max(n+4,2*n),NMAX)
            elif kind=='rate':      # existing controller fed by request rate
                state=state.model_copy(update={'current_replicas':want}); state,dec=step_holt_from_demand(state,rps*est,0,cfg,t); new=dec.desired_replicas
            elif kind=='util':      # existing ECS path: demand read from CPU utilisation
                state=state.model_copy(update={'current_replicas':want}); state,dec=step_holt_from_demand(state,served,0,cfg,t); new=dec.desired_replicas
            elif kind=='first':     # same capacity rule, acts on the first reading
                new=math.ceil(rps*est/(CAP*TH))
            if new>want: want=new; pend.append((t+boot,new))
        if ready is None and n*CAP>=peak*cost: ready=t
    return unmet/tot*100,(ready if ready is not None else HOR),want/math.ceil(load/(CAP*TH))
def ast(app): return {r.route_id:r.w_cpu_static for r in analyze_repository(Path('benchmarks')/f'{app}_app',framework_hint=app)}
A={a:ast(a) for a in('fastapi','express')}; U={a:{k:.001 for k in C[a].calibration.w_cpu_cal} for a in A}
arms=[('Kubernetes HPA 70%, 15s',dict(kind='hpa',tick=15),None),('CloudForge on AWS today (CPU%,60s)',dict(kind='util',tick=60),None),
('CloudForge on K8s today (rate,5s)',dict(kind='rate'),None),('first reading, equal weights',dict(kind='first'),U),('first reading, code estimate',dict(kind='first'),A),('first reading, measured',dict(kind='first'),None)]
for pattern in('step','ramp'):
  for load in(20,200):
    print(f'\n{pattern}, true demand {load} cores, boot 45s, 60 random mixes: unmet% / s until enough / final size vs ideal (median, min-max)')
    for name,kw,w in arms:
        r=[run(app=a,rng=random.Random(i),boot=45,load=load,w=w and w[a],pattern=pattern,**kw) for a in A for i in range(30)]
        z=list(zip(*r)); print(f'{name:36s} {st.mean(z[0]):5.1f}%  {st.median(z[1]):5.0f}s   {st.median(z[2]):.2f} ({min(z[2]):.2f}-{max(z[2]):.2f})')
