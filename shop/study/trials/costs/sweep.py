"""One pod of a service, plenty of the others, rising steady users: how busy it is, CPU per answered request, failures. Never judged; writes only sweep.csv."""
import json,re,subprocess,sys,time,urllib.request
sys.path[:0]=['.','..']
import shop_study as s, measure, manifests
costs=json.load(open('../out/costs-alone.json')); alone={n:json.load(open(f'../out/costs/{n}.json'))['cpu_seconds'] for n in costs}
need={n:200*sum(sh*c['cpu_seconds'][manifests.backend('storefront',p)] for p,sh in s.path_shares().items())/c['pod_cores'] for n,c in costs.items()}
busy=[n for n in costs if need[n]>.25]
def bad():
    page=urllib.request.urlopen('http://localhost:30404/metrics',timeout=5).read().decode(); o={}
    for n,v in re.findall(r'haproxy_backend_http_responses_total\{proxy="(r_[^"]+)",code="[45]xx"\} (\S+)',page): o[n]=o.get(n,0)+float(v)
    return o
s.deploy(); f=open('sweep.csv','w'); print('service,users,busy,answered_per_s,failed_per_s,ms_per_answered,factor',file=f,flush=True)
for svc,levels in (('storefront',(290,320,350,400)),('photos',(330,420,500)),('reports',(500,650,800)),('recommendations',(540,600,680))):
    for n in busy: s.kubectl('-n','shop','scale',f'deploy/{n}',f"--replicas={1 if n==svc else int(need[n]*1.4/.4)+1}")
    for n in busy: s.kubectl('-n','shop','rollout','status',f'deploy/{n}','--timeout=300s')
    time.sleep(20)
    for u in levels:
        k=subprocess.Popen(['docker','run','--rm','--name','pilot-k6','--network',s.NETWORK,'--cpuset-cpus',s.LOAD_CPUS,'-v',f'{s.HERE.parent}/load.js:/load.js:ro','grafana/k6:2.4.0','run','--quiet','--no-usage-report','-e',f'URL=http://{s.NODE}:30080','-e',f'USERS={u}','-e','RAMP=10s','-e','HOLD=75s','-e','OUT=/tmp','/load.js'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        time.sleep(20); a,b,c=s.answered(),bad(),measure.read_all([svc]); time.sleep(60); a2,b2,c2=s.answered(),bad(),measure.read_all([svc]); k.wait()
        t=c2[svc][1]-c[svc][1]; cpu=c2[svc][0]-c[svc][0]; own=[r for r in a2 if r.startswith(f'r_{svc}_')]
        ans=sum(a2[r]-a.get(r,0) for r in own); fail=sum(b2.get(r,0)-b.get(r,0) for r in own); exp=sum((a2[r]-a.get(r,0))*alone[svc].get(r,0) for r in own)
        print(f"{svc},{u},{cpu/t/costs[svc]['pod_cores']:.2f},{ans/t:.2f},{fail/t:.2f},{1000*cpu/max(ans,1):.2f},{cpu/exp if exp else 0:.2f}",file=f,flush=True)
        time.sleep(5)
