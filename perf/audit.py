"""Exercise the release's ranking methods in their own ES module. Never update golden files in compare mode."""
from bench import OUT,server,record,BASE
from playwright.sync_api import sync_playwright
from pathlib import Path
import gzip,json,sys,collections,itertools,hashlib
root=Path(sys.argv[1])
label=sys.argv[2]
if label=='golden':record(root)
proc,url=server([root])
errors=[]
def compact(rows):
    return json.dumps(rows,separators=(',',':'),ensure_ascii=False)
def compare(key,old,new):
    if old==new:return
    def flatten(row):
        if isinstance(row,list):
            for r in row:yield from flatten(r)
        else:yield compact(row)
    a,b=list(flatten(old)),list(flatten(new))
    lhs,rhs=collections.Counter(a),collections.Counter(b)
    n=next((i for i,(x,y) in enumerate(itertools.zip_longest(a,b)) if x!=y),-1)
    errors.append(dict(query=key,first=n+1,expected=a[n:n+1],actual=b[n:n+1],missing=list((lhs-rhs).items())[:20],added=list((rhs-lhs).items())[:20]))
try:
 with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome')
    p=b.new_page()
    p.on('pageerror',lambda e:errors.append(str(e)))
    doc=(root/'docs/results.html').read_text('utf8')
    inject=Path('perf/batch.js').read_text('utf8')
    html=doc.replace('followLink();\n\n','followLink();\n'+inject+'\n')
    assert html!=doc
    p.route('**/results.html*',lambda r:r.fulfill(body=html,content_type='text/html; charset=utf-8'))
    for on in [0,1]:
        p.goto('about:blank')
        p.goto(url+'0/results.html#diseaseGroup=TSUGIITO%3Adiabetes&untested='+str(on))
        p.locator('tr.card-row').first.wait_for()
        count=p.evaluate('batch()')
        print(label,on,count,flush=True)
        dest=OUT/f'{label}-{on}.jsonl.gz'
        with gzip.open(dest,'xt',encoding='utf8',compresslevel=2) as out:
            for i in range(0,count,2000):
                out.write(p.evaluate("i=>lines.slice(i,i+2000).join('\\n')",i)+'\n')
        stats=collections.Counter()
        with gzip.open(OUT/f'golden-{on}.jsonl.gz','rt',encoding='utf8') as gold,gzip.open(dest,'rt',encoding='utf8') as actual:
            for x,y in itertools.zip_longest(gold,actual):
                key,row=json.loads(x)
                kind='compound' if '&op=' in key else key.split('=')[0]
                stats[kind]+=1
                if kind=='gene':
                    if row[0]+row[1]==0:stats['zero']+=1
                    if row[0]+row[1]==1:stats['one']+=1
                    if row[5]:stats['other']+=1
                if x!=y:
                    k,v=json.loads(y)
                    if key=='fields' and not on and len(v)<len(row):
                        row=[c for c in row if c.get('known_rule')!='any']
                    compare([key,on],[key,row],[k,v])
        print(stats,flush=True)
    b.close()
finally:
    proc.stdin.close()
    proc.wait()
    (OUT/(label+'-diff.json')).write_text(json.dumps(errors,indent=2))
    print('diffs',len(errors),str(errors[:1])[:200])
assert not errors
