"""Candidate order, hidden counts, disease links and special gene cases."""
from bench import *
from playwright.sync_api import sync_playwright
import gzip,collections
root=Path(sys.argv[1])
name=sys.argv[2]
if name=='base':record(root)
proc,host=server([root])
link=host+'0/results.html'
snap={}
script="""
window.auditSummaries = ()=>{
    buildSymbols();
    const suggestions=Array.from(new Set(symbols.map(s=>s[0].toLowerCase()))).map(q=>geneSuggestions(q).map(o=>[o.dataset.symbol,o.textContent]));
    const options=symbols.map(g=>{
        const role=cardsByRole.get(symbolKey(g));
        let hidden=typeof deferredAny==="undefined" || anyReady?0:deferredAny.roleCounts[symbolKey(g)]??0;
        const counts=["unknown","known"].map(k=>{
            const usable=(role?.[k]||[]).filter(c=>!isUndecided(c));
            const n=usable.filter(isShown).length;
            hidden+=usable.length-n;
            return n;
        });
        const box=associations(g);
        return [g,...counts,hidden,box.textContent,[...box.querySelectorAll("a")].map(a=>a.getAttribute("href"))];
    });
    const models=[...variantPicker.options].map(o=>{
        variantPicker.value=o.value;
        updateUntestedLabel();
        return [o.value,untestedLabel.textContent];
    });
    variantPicker.value="";
    updateUntestedLabel();
    return {suggestions,options,models,grid:["top","mid","term"].map(l=>phenotypeOptions(index,LEVELDATA,l))};
};
"""
issues=[]
try:
 with sync_playwright() as pw:
    b=pw.chromium.launch(channel="chrome")
    p=b.new_page()
    p.on('pageerror',lambda e:issues.append(str(e)))
    src=(root/'docs/results.html').read_text('utf8')
    doc=src.replace('followLink();\n\n','followLink();\n'+script+'\n')
    assert doc!=src
    p.route('**/results.html*',lambda r:r.fulfill(body=doc,content_type='text/html; charset=utf-8'))
    for on in (0,1):
        p.goto('about:blank')
        p.goto(link+'#gene=Maf&untested='+str(on))
        p.locator('tr.card-row').first.wait_for()
        snap[str(on)]=p.evaluate("auditSummaries()")
    zero,one,only=([],[],[])
    for (g,a,c,d,*_),(_,i,j,*_) in zip(snap["0"]["options"],snap["1"]["options"]):
        if a+c==0 and i+j>0:only.append(g)
        if a+c==0 and not d:zero.append(g)
        if a+c==1:one.append(g)
    print('hidden-only',len(only),'zero',len(zero),'one',len(one))
    for g in [only[0],only[-1],zero[0],one[0],'NOT-A-SYMBOL']:
        p.goto('about:blank')
        p.goto(link+'#gene='+g)
        p.wait_for_function("!document.querySelector('#result-toolbar').hidden")
        p.wait_for_timeout(300)
        snap[g]=p.locator("body").inner_text()
    b.close()
finally:
    proc.stdin.close()
    proc.wait()
assert not issues,issues
with gzip.open(OUT/(name+'-options.json.gz'),'xt',encoding='utf8') as f:json.dump(snap,f)
with gzip.open(OUT/'base-options.json.gz','rt',encoding='utf8') as f:gold=json.load(f)
for key,v in gold.items():
    if snap[key]==v:continue
    if isinstance(v,str):issues.append([key,v[:500],snap[key][:500]])
    else:
        for group,rows in v.items():
            if rows==snap[key][group]:continue
            diff=[(i,x,y) for i,(x,y) in enumerate(zip(rows,snap[key][group])) if x!=y]
            issues.append([key,group,len(rows),len(snap[key][group]),len(diff),diff[:2]])
(OUT/(name+'-options-diff.json')).write_text(json.dumps(issues))
print(name,'differences',str(issues)[:500])
assert not issues
