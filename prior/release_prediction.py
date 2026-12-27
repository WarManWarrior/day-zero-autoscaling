"""Arithmetic on measured costs and load tests; not a run. Policy code unmodified; pods ready 14 s after asked for."""
import sys; from pathlib import Path; K=Path(__file__).resolve().parents[1]/'pilot'; sys.path[:0]=[str(K),str(K/'controllers')]
import day_zero as d, judge, ctypes
def imul(a,b): return ctypes.c_int32((a*b)&0xffffffff).value
def u(x): return x&0xffffffff
def rand(a):
    a=ctypes.c_int32(int(a)+0x6d2b79f5).value
    t=imul(a^(u(a)>>15),1|a); t=ctypes.c_int32((t+imul(t^(u(t)>>7),61|t))^t).value
    return u(t^(u(t)>>14))/4294967296
cap={'v1':[[1,388],[2,804],[4,1448],[8,2268]],'v2':[[1,248],[2,496],[4,925],[8,1400],[12,1889]]}
C={'v1':d.RouteCosts(dict(h=.000475,p=.002377,m=.000668,b=.000676),.449,12.99),'v2':d.RouteCosts(dict(h=.000475,p=.002374,m=.00268,b=.000655),.456,13.04)}
mix=dict(h=.1,p=.25,m=.35,b=.3)
def run(sit,seed,fill,fc=True):
    hist=300 if sit=='release' else 0; ramp=45+30*rand(seed*7919); k=[]
    for s in range(0,hist+601,5):
        w=.95+.1*rand(seed*104729+s//10); up=min(1,s/ramp) if sit=='launch' else 1
        k.append([s-hist,round(1339*up*w)])
    pol=d.DayZeroPolicy(C['v1'],fill=fill,forecast=fc); want=1; ready=1; pend=[]; short=0; core=0; hi={}
    for t in range(-hist,600):
        if t==0 and sit=='release': pol.costs=C['v2']
        for a,n in [x for x in pend if x[0]<=t]: ready=min(max(ready,n),want); pend.remove((a,n))
        if t%5==0:
            r=judge.line(k,t-2.5); w=pol.decide(t,{q:r*x for q,x in mix.items()},want)['pods']
            if w>want: pend.append((t+14,w))
            elif w<want: ready=min(ready,w)
            want=w
        if t>=0:
            v='v2' if sit=='release' else 'v1'; hi[want]=hi.get(want,0)+1
            short+= (judge.line(k,t)>judge.line([[0,0]]+cap[v],ready)); core+=want*.5
    return short,core,hi
for sit in('launch','release'):
  for f in(.65,.75,.85):
    for fc in(True,False):
      R=[run(sit,s,f,fc) for s in range(1,6)]; print(sit,f,'ours' if fc else 'reactive','short',[r[0] for r in R],'core-s',round(sum(r[1] for r in R)/5), R[0][2])
for sit,v in(('launch','v1'),('release','v2')):
  print(sit,'least pods at 1339:',next(n for n in range(1,13) if judge.line([[0,0]]+cap[v],n)>=1339))
