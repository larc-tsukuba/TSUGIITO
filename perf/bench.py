"""Run from repository root. Playwright Python and installed Chrome required."""
import argparse,asyncio,hashlib,json,platform,subprocess,time,sys,statistics,math
from pathlib import Path
from importlib.metadata import version
from playwright.async_api import async_playwright
OUT=Path('.cache/perf')
OUT.mkdir(parents=True,exist_ok=True)
BASE='503861f3cd11610072fd8220a4fafdfd98823b41'
cases={'Maf':'gene=Maf','home':'gene=Maf','Cyp':'gene=Cyp7a1','mp':'phenotype=MP:0001304','dm':'diseaseGroup=TSUGIITO%3Adiabetes',
       'mix':'gene=Maf&gene=Gsk3b&op=OR','large':'diseaseGroup=MONDO%3A0005071','any':'gene=Maf&untested=1','link':'card=N008581'}
devices={'pc':(1900,1040,100,40,1),'mobile':(390,844,20,80,3)}
def sha(data):return hashlib.sha256(data).hexdigest()
def git(root,*args):return subprocess.check_output(['git','-C',root,*args]).decode().strip()
def server(roots):
    proc=subprocess.Popen(['node','perf/serve.mjs',*roots],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    port=int(proc.stdout.readline())
    return proc,'http://127.0.0.1:'+str(port)+'/'
def record(root):
    assert git(root,'rev-parse','HEAD')==BASE and not git(root,'status','--porcelain','--','docs')
    docs=Path(root)/'docs'
    inputs={p.relative_to(docs).as_posix():sha(p.read_bytes()) for p in [*docs.glob('*.*'),*docs.glob('data/*.json')] if p.is_file()}
    return dict(sha=BASE,tree=git(root,'rev-parse','HEAD:docs'),inputs=inputs,manifest=json.loads((docs/'data/manifest.json').read_bytes()),
                cpu='AMD Ryzen 9 9950X3D',os=platform.platform(),python=sys.version,node=subprocess.check_output(['node','-v']).decode().strip(),
                playwright=version('playwright'),devices=devices,cases=cases)
INIT="""(()=>{
performance.setResourceTimingBufferSize(4000);
const calls=[],pending=new Set(),fetch0=window.fetch;
window.fetch=(...args)=>{
 const name=new URL(args[0],location.href).href;
 const c={name,t:performance.now()};calls.push(c);pending.add(c);
 return fetch0(...args).then(res=>{c.headers=performance.now();
 const read=res.json.bind(res);
 res.json=()=>read().finally(()=>{c.end=performance.now();pending.delete(c)});
 return res},e=>{pending.delete(c);throw e});
};
const sig=()=>[document.querySelector('#result-total')?.innerText,
 Array.from(document.querySelectorAll('tr.card-row button.gene'),e=>e.dataset.cardId),
 document.querySelector('article.card-float')?.dataset.cardId||''];
window.stats=()=>({sig:sig(),calls,heap:performance.memory?.usedJSHeapSize,done:performance.now(),pending:pending.size,
 resources:[...performance.getEntriesByType('navigation'),...performance.getEntriesByType('resource')].map(e=>
 [new URL(e.name).pathname.split('/').slice(2).join('/'),e.startTime,e.responseEnd,e.encodedBodySize,e.decodedBodySize,e.transferSize])});
if(!location.pathname.endsWith('/results.html'))return;
window.measured=new Promise(resolve=>{
 const card=location.hash.startsWith('#card=');
 const ready=()=>{
  const row=document.querySelector(card?'article.card-float':'tr.card-row');
  if(!row||!row.getBoundingClientRect().height||!document.querySelector('#result-total')?.innerText.match(/[0-9]/))return false;
  const a=JSON.stringify(sig());
  requestAnimationFrame(()=>requestAnimationFrame(()=>{
   if(a!==JSON.stringify(sig())||!row.isConnected||row.disabled){setTimeout(ready,5);return}
   resolve({at:performance.now(),sig:sig(),pending:[...pending].map(c=>c.name),heap:performance.memory?.usedJSHeapSize});
  }));
  return true;
 };
 const obs=new MutationObserver(()=>{if(ready())obs.disconnect()});
 obs.observe(document,{childList:true,subtree:true});
});
})()"""
async def setup(browser,dev):
    w,h,mb,lat,cpu=devices[dev]
    ctx=await browser.new_context(viewport=dict(width=w,height=h),is_mobile=dev=='mobile',has_touch=dev=='mobile',locale='en-US')
    page=await ctx.new_page()
    await page.add_init_script(script=INIT)
    cdp=await ctx.new_cdp_session(page)
    await cdp.send("Network.enable")
    await cdp.send("Network.emulateNetworkConditions",dict(offline=False,latency=lat,downloadThroughput=mb*125000,uploadThroughput=mb*125000))
    await cdp.send('Emulation.setCPUThrottlingRate',{'rate':cpu})
    page.set_default_timeout(20000)
    return ctx,page
def totals(resources,t):
    done=[r for r in resources if r[2]<=t]
    return [len(done),*[sum(r[i] for r in done) for i in [3,4,5]],sum(1 for r in done if not r[5] and r[4])]
async def visit(page,base,key):
    await page.goto('about:blank')
    if key=='home':
        await page.goto(base+'index.html')
        await page.locator('#home-gene').fill('Maf')
        await page.wait_for_function("document.querySelector('#home-gene').getAttribute('aria-expanded')==='true'")
        async with page.expect_navigation(wait_until='commit'):
            await page.evaluate("""()=>{sessionStorage.t0=performance.timeOrigin+performance.now();document.querySelector('#home-gene').form.requestSubmit()}""")
    else:
        await page.goto(base+'results.html#'+cases[key],wait_until='commit')
    await page.wait_for_function('!!window.measured')
    res=await page.evaluate('()=>window.measured')
    if not res: raise ValueError('No measurement')
    offset=await page.evaluate('performance.timeOrigin-Number(sessionStorage.t0)') if key=='home' else 0
    # Wait out the 250 ms detail debounce. Avoid using this time as the display metric.
    await page.wait_for_timeout(315)
    await page.wait_for_function("stats().pending===0",polling=40)
    end=await page.evaluate('stats()')
    if end['sig']!=res['sig']:raise ValueError('Unstable rows')
    t=res['at']
    done=max([t]+[r[2] for r in end['resources']]+[r.get('end',0) for r in end['calls']])
    return dict(ms=round(t+offset,2),all_ms=round(done+offset,2),visible=totals(end['resources'],t),full=totals(end['resources'],done),
        active=res['pending'],rows=sha(json.dumps(res['sig']).encode()),total=res['sig'][0],heap=res['heap'],end=end)
async def run(a):
    roots=[Path(x) for x in a.roots]
    config=record(roots[0])
    proc,host=server(roots)
    log=OUT/(a.name+'.jsonl')
    reference=OUT/'expected.json'
    expected=json.loads(reference.read_text()) if reference.exists() else {}
    q=asyncio.Queue()
    for dev in a.device.split(','):
        for key in a.cases.split(','):
            for i in range(a.n):q.put_nowait((dev,key,i))
    done=0
    async def worker(browser,output):
        nonlocal done
        while not q.empty():
            dev,key,i=q.get_nowait()
            for v in (list(range(len(roots)))[::(-1 if i%2 else 1)]):
                ctx,page=await setup(browser,dev)
                errors=[]
                page.on('pageerror',lambda exc:errors.append(str(exc)))
                try:
                    for warm in [False,True]:
                        row=dict(version=v,device=dev,key=key,i=i,warm=warm)
                        try:
                            row.update(await asyncio.wait_for(visit(page,host+str(v)+'/',key),25))
                            if errors:raise ValueError(errors)
                            k=dev+'-'+key
                            if k not in expected:
                                assert v==0
                                expected[k]=row['rows']
                            if row['rows']!=expected[k]:raise ValueError('Order or count changed')
                        except Exception as e:
                            row['error']=repr(e)[:380]
                            print('FAIL',dev,key,i,v,warm,row['error'],flush=True)
                        output.write(json.dumps(row,separators=(',',':'))+'\n')
                        output.flush()
                        done+=1
                        if done%40==0:print('visits',done,flush=True)
                finally:await ctx.close()
    try:
        async with async_playwright() as pw:
            browser=await pw.chromium.launch(channel='chrome',headless=True,args=['--enable-precise-memory-info','--disable-background-timer-throttling'])
            config.update(browser=browser.version,roots=list(map(str,roots)),jobs=a.jobs)
            (OUT/(a.name+'.config.json')).write_text(json.dumps(config,indent=2))
            with log.open('x') as f:
                await asyncio.gather(*(worker(browser,f) for _ in range(a.jobs)))
            await browser.close()
            if a.freeze:
                assert len(roots)==1 and not reference.exists() and not any('error' in json.loads(l) for l in log.open())
                reference.write_text(json.dumps(expected,indent=2))
    finally:
        proc.stdin.close()
        proc.wait()
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('roots',nargs='+')
    ap.add_argument('-n',type=int,default=20)
    ap.add_argument('--jobs',type=int,default=8)
    ap.add_argument('--device',default='pc,mobile')
    ap.add_argument('--cases',default=','.join(cases))
    ap.add_argument('--freeze',action='store_true')
    asyncio.run(run(ap.parse_args()))
