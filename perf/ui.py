"""Browser parity. Snapshots freeze displayed values, IDs, links, filters and expanded detail."""
from bench import *
from playwright.sync_api import sync_playwright
import gzip
root=Path(sys.argv[1])
label=sys.argv[2]
# Keep historical snapshots separate from the live rank and help link checks.
legacy=git(root,'rev-parse','HEAD')==BASE
# Keep the original raw snapshots. For the new order, use the baseline's own
# grouping function on its surviving cards, in memory only, before pagination.
reference = 'baseui-filtered' if '--filtered' in sys.argv else 'baseui-ordered'
if legacy or label==reference:record(root)
proc,url=server([root])
base=url+'0/results.html'
out={}
def grab(k,sel='body'):
    p.wait_for_timeout(450)
    if legacy:
        p.add_style_tag(content='#results th:has([href="notes.html#rank"]), #results td.rank {display:none}')
    else:
        for table in p.locator('table.comparison:visible').all():
            if not table.locator('tr.card-row').count():
                continue
            help_links = table.locator('a[href="notes.html#rank"]')
            assert help_links.count() and help_links.first.inner_text() == "?"
            if table.locator('.rank-heading').count():
                sizes = table.evaluate("""t => ['.rank-heading','thead tr:last-child th:nth-child(2)','td.rank','td.phenotype-cell']
                    .map(s => getComputedStyle(t.querySelector(s)).fontSize)""")
                assert len(set(sizes)) == 1, sizes
            ranks = table.locator('td.rank').all_text_contents()
            assert ranks == [str(i + 1) for i in range(len(ranks))]
    out[k]=p.locator(sel).first.evaluate("""e=>[e.innerText,[...e.querySelectorAll('a,button.gene')].filter(a=>!a.matches('#results th [href="notes.html#rank"]')).map(a=>[a.dataset.cardId,a.textContent,a.getAttribute('href')]),[...e.querySelectorAll('select')].map(s=>s.value)]""")
def visit(q):
    p.goto('about:blank')
    p.goto(base+'#'+q)
    p.locator('tr.card-row').first.wait_for()
def click(sel):p.locator(sel).first.click()
try:
 with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome')
    p=b.new_page(viewport={'width':1900,'height':1040})
    p.set_default_timeout(14000)
    if legacy and reference=='baseui-filtered':
        html=(root/'docs/results.html').read_text('utf8')
        marker='const listKey = viewHash();'
        assert html.count(marker)==1
        html=html.replace(marker, '''const expected=phenotypeGroups(all.flatMap(g=>g.cards));
        all.splice(0,all.length,...expected);
        '''+marker)
        p.route('**/results.html*',lambda r:r.fulfill(body=html,content_type='text/html; charset=utf-8'))
    p.on('pageerror',lambda e:print('ERROR',str(e)))
    for key,q in cases.items():
        if key in ['link','home']:continue
        visit(q)
        if legacy and key in ('mp','dm','large'):
            p.locator('#results .more-cards:visible').first.wait_for()
        grab(key)
        if key=='Maf':
            click('#open-disease')
            p.locator('#filter-disease-options label').first.wait_for()
            grab('diseases','#filter-disease-options')
            p.keyboard.press('Escape')
            click('#gene-entries [data-tab=mgi]')
            grab('mgi')
            p.locator('#mgi-order').select_option('papers')
            grab('papers')
            p.go_back()
            p.wait_for_function("document.querySelector('#mgi-order').value==='mesh'")
            grab('back')
            p.go_forward()
            p.wait_for_function("document.querySelector('#mgi-order').value==='papers'")
            grab('forward')
        if legacy and key in ('mp','dm'):
            while p.locator('#results .more-cards:visible').count():
                p.locator('#results .more-cards:visible').first.evaluate('e=>e.click()')
            grab(key+'-full','#results')
    for card in ['N008581','P001828']:
        p.goto('about:blank')
        p.goto(base+'#card='+card)
        p.locator('article.card-float').first.wait_for()
        grab(card,'article.card-float')
    for q in ['diseaseGroup=MONDO%3A0004995&filter-mp=top%3AMP%3A0005385',
              'phenotype=MP:0005385&level=top&filter-disease=group%3AMONDO%3A0004995']:
        visit(q)
        grab(q)
        click('#refine-tags button')
        grab(q+'clear')
    p.goto(base+'?advanced')
    p.locator('button[type=submit]:enabled').first.wait_for()
    p.locator('#gene-symbol').fill('Maf')
    p.locator('#gene-suggestions [role=option]').first.wait_for()
    grab('suggest','#gene-suggestions')
    click('#add-term')
    p.locator('#gene-symbol').fill('Gsk3b')
    click('#add-term')
    p.locator('#gene-tags button').nth(1).wait_for(state='attached')
    grab('advanced','#edit-panel')
    click('button[type=submit]')
    p.locator('tr.card-row').first.wait_for()
    grab('submitted')

    if reference=='baseui-filtered':
        # Fixed regression case for this data release. An excluded partner of
        # Strn3 used to put Tnik (one paper) ahead of Abca1 (1,087 papers).
        visit('diseaseGroup=TSUGIITO%3Ametabolic&filter-mp=top%3AMP%3A0005376')
        def leaders():
            return p.locator('#cards tr[data-key]').evaluate_all("""rows=>rows.slice(0,5).map(row=>
                ['.unknown-symbol','.unknown-papers .topic-total .topic-papers',
                 '.known-gene button.gene','.known-papers .topic-total .topic-papers']
                .map(sel=>row.querySelector(sel).textContent))""")
        expected=[['Abcg2','0','Abca1','1,087'],['Elapor1','0','Insr','994'],['Fgf14','0','Fgf23','791'],
                  ['Atp13a3','0','Atp7b','679'],['Ywhab','0','Pparg','600']]
        assert leaders()==expected
        for side,count,gene in [('impc','304','Wscd2'),('mgi','733','Elapor1'),('both','168','Abcg2'),('all','1,205','Abcg2')]:
            click('#match-side [data-side='+side+']')
            assert p.locator('#result-total').inner_text().startswith(count+' of ')
            assert leaders()[0][0]==gene
        click('#refine-tags button')
        assert p.locator('#result-total').inner_text()=='7,204 cards'
        assert leaders()[0][:3]==['Dcaf5','0','App']
        p.go_back()
        p.wait_for_function("document.querySelector('#result-total').textContent==='1,205 of 7,204 cards'")
        assert leaders()==expected
    b.close()
finally:
    proc.stdin.close()
    proc.wait()
    print(label,list(out))
    with gzip.open(OUT/(label+'-ui.json.gz'),'xt',encoding='utf8') as f:json.dump(out,f)
with gzip.open(OUT/f'{reference}-ui.json.gz','rt',encoding='utf8') as f:gold=json.load(f)
diff=[k for k in set(out)|set(gold) if out.get(k)!=gold.get(k)]
(OUT/(label+'-ui-diff.json')).write_text(json.dumps(diff))
assert not diff,diff
