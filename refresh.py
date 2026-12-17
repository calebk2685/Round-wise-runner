"""Private cloud refresh. Requires Python 3.10+ and the site service token on stdin."""
import json,sys,time,subprocess,datetime,concurrent.futures
site="https://roundwise-lab.cosmicbuddy4096.chatgpt.site"
token=sys.stdin.readline().strip()
assert token and '"' not in token
def http(path,payload=None):
    local=path.startswith('/')
    url=site+path if local else path
    args=['curl','-fsS','--max-time','35','--retry','2','--retry-delay','2','--config','-',url]
    config=''
    if local:
        config='header = "OAI-Sites-Authorization: Bearer '+token+'"\n'
    if payload is not None:
        assert local
        args+=['-H','Content-Type: application/json','-H','X-Roundwise: sync','--data-binary',json.dumps(payload)]
    return json.loads(subprocess.check_output(args,input=config,text=True))
def iso(t):return datetime.datetime.fromtimestamp(t,datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')
def read():return http('/data?after='+str(int(time.time())-23400))
data=read()
end=data['latest']
begin=max(1797447600,end-23*900)
rows={(r['t'],r['a']):r for r in data['rows']}
assets=['BTC','ETH','DOGE','XRP']
times=[t for t in range(begin,end+1,900) if any((t,a) not in rows or (rows[t,a]['net'] is None and rows[t,a].get('d')!='FLAT') for a in assets)]
def get(a):
    try:
        candles=http('https://api.exchange.coinbase.com/products/'+a+'-USD/candles?granularity=60&start='+iso(min(times))+'&end='+iso(end+360))
        return [c for c in candles if isinstance(c,list) and len(c)==6 and all(isinstance(v,(float,int)) for v in c)]
    except Exception:return []
if times:
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        candles=dict(zip(assets,pool.map(get,assets)))
    for t in reversed(times):
        body={a:[c for c in v if t<=c[0]<t+360] for a,v in candles.items() if v}
        result=http('/sync?t='+str(t),body)
        print(iso(t),[(r['a'],r['reason'] or 'scored') for r in result['rows']],flush=True)
after=read()['rows']
for t in set(times+[end]):
    saved=[r for r in after if r['t']==t]
    assert len(set(r['a'] for r in saved))==len(saved)==5,(t,len(saved))
    print(iso(t),'stored',len(saved),'scored',sum(r['net']!=None for r in saved))
