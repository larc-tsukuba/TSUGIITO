from bench import *
from playwright.sync_api import sync_playwright
proc,url=server([Path('.')])
try:
 with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome')
    for w in (390,768,900,901,1900):
        p=b.new_page(viewport=dict(width=w,height=1040),has_touch=w<=900,is_mobile=w<=900)
        p.goto(url+'0/index.html')
        p.locator('#organs a').first.wait_for()
        p.locator('#disease-categories button, #disease-categories a').first.wait_for()
        if w in (390,1900):p.screenshot(path=OUT/('home-'+str(w)+'.png'),full_page=True)
        forms=p.locator('.home-grid form').evaluate_all("""fs=>fs.map(f=>{
            const r=f.getBoundingClientRect();
            return [f.dataset.kind,r.x,r.y];
        })""")
        assert [f[0] for f in forms]==['phenotype','disease','gene']
        assert sorted(forms,key=lambda t:(t[2],t[1]))==forms
        assert (forms[0][2]==forms[1][2])==(w>900)
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        p.locator('#home-phenotype').focus()
        seen=['home-phenotype']
        for i in range(150):
            p.keyboard.press('Tab')
            k=p.evaluate('document.activeElement.id')
            if k in ('home-disease','home-gene'):seen.append(k)
            if k=='home-gene':break
        assert seen==['home-phenotype','home-disease','home-gene'],seen
        print(w,forms,seen)
        p.close()
    p=b.new_page(viewport=dict(width=768,height=1024),is_mobile=True,has_touch=True)
    for query in ('diseaseGroup=MONDO%3A0004335','gene=Maf'):
        p.goto('about:blank')
        p.goto(url+'0/results.html#'+query)
        table=p.locator('.hypothesis-table:visible').filter(has=p.locator('tr.card-row')).first
        table.wait_for()
        p.evaluate('document.fonts.ready')
        # Rotate the same view between stacked cards and the full table.
        for w in (761,768,390,320,760,1024,1199,1200):
            p.set_viewport_size(dict(width=w,height=1024 if w<1000 else 768))
            table.locator('td.impc-band' if w<=760 else 'thead .source-groups').first.wait_for()
            assert table.evaluate("""box=>{
                const t=box.querySelector('.comparison'), row=t.tBodies[0].rows[0];
                const cols=[...t.tHead.lastElementChild.cells];
                if (box.scrollWidth>box.clientWidth+1 || box.getBoundingClientRect().right>innerWidth
                    || document.documentElement.scrollWidth>innerWidth) return false;
                if (innerWidth<=760) {
                    return cols.length===6 && row.cells.length===6
                        && row.cells[0].dataset.heading==='IMPC gene'
                        && row.cells[3].classList.contains('join-band')
                        && row.cells[4].dataset.heading==='Linked MGI gene'
                        && row.querySelectorAll('.assoc-label').length===2;
                }
                const groups=[...t.tHead.rows[0].cells];
                return groups.map(c=>c.colSpan).join(',')==='4,1,3'
                    && cols.length===8 && cols.every(th=>th.offsetWidth>0)
                    && cols[4].textContent==='Linking evidence'
                    && Math.abs(groups[1].offsetLeft-cols[4].offsetLeft)<=1
                    && Math.abs(groups[2].offsetLeft-cols[5].offsetLeft)<=1;
            }"""),(query,w)
    b.close()
finally:
    proc.stdin.close()
    proc.wait()
