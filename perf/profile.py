"""Separate profiling runs: instrument JSON.parse and synchronous index building, not primary timings."""
from bench import *
from playwright.sync_api import sync_playwright
root=Path(sys.argv[1])
name=sys.argv[2]
proc,url=server([root])
src=(root/'docs/results.html').read_text('utf8')
head="""window.phases={};
function tick(k,t){phases[k]=(phases[k]||0)+performance.now()-t}
function timed(k,fn){return (...args)=>{const t=performance.now();try{return fn(...args)}finally{tick(k,t)}}}
Response.prototype.json=async function(){const s=await this.text();return timed("parse",JSON.parse)(s)};
"""
src=src.replace('const loadJson =',head+'const loadJson =')
for fn in ['indexCard','mergeFindings','buildSymbols','indexCards','update','phenotypeGroups','decodeSet']:
    src=src.replace('function '+fn+'(',f'function {fn}(...a){{return timed("{fn}",raw_{fn})(...a)}}\nfunction raw_{fn}(')
for fn in ['indexDiseases','indexClasses']:
    src=src.replace('= '+fn+'(',f'= timed("{fn}",{fn})(')
src=src.replace('.then(decodeSet)', '.then(timed("decodeSet",decodeSet))')
out=[]
try:
 with sync_playwright() as pw:
    b=pw.chromium.launch(channel="chrome",args=['--enable-precise-memory-info'])
    for query in ['gene=Maf','diseaseGroup=TSUGIITO%3Adiabetes']:
        for i in range(3):
            p=b.new_page(viewport={'width':1900,'height':1040})
            p.route('**/results.html*',lambda r:r.fulfill(body=src,content_type='text/html; charset=utf-8'))
            p.on('pageerror',lambda e:print(str(e)))
            p.goto(url+'0/results.html#'+query)
            p.locator('tr.card-row').first.wait_for()
            out.append([query,p.evaluate("""()=>({phases,heap:performance.memory.usedJSHeapSize,net:performance.getEntriesByType("resource").filter(e=>e.name.includes(".json")).map(e=>[e.startTime,e.responseEnd])})""")])
            p.close()
    b.close()
finally:
    proc.stdin.close()
    proc.wait()
    (OUT/(name+'-profile.json')).write_text(json.dumps(out))
    for q,data in out:print(q,{k:round(v,2) for k,v in data['phases'].items()})
