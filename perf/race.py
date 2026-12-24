"""Network order, interrupted filters and retry tests. No application state hooks."""
from bench import *
import re
async def check(root,name):
    proc,host=server([root])
    link=host+"0/results.html#"
    out=[]
    try:
        async with async_playwright() as pw:
            b=await pw.chromium.launch(channel='chrome')
            packed=(root/'docs/data/packed-any.json').exists()
            for mode in ['retry','cancel','navigate','menu','mixed','reverse','load']:
                ctx,p=await setup(b,'pc')
                requests=[]
                errors=[]
                p.on('pageerror',lambda exc:errors.append(str(exc)))
                p.on('request',lambda req:requests.append(req.url.split('?')[0].split('/')[-1]))
                f='packed-any.json' if packed else 'cards_any_index.json'
                async def anyfile(route):
                    if mode=='retry' and requests.count(f)==1:
                        await route.abort()
                    else:
                        await asyncio.sleep(.45)
                        await route.continue_()
                async def delay(route):
                    await asyncio.sleep(.5)
                    await route.continue_()
                async def wrong(route):
                    data=json.loads((root/'docs/data'/('packed-main.json' if packed else 'quick-any.json')).read_bytes())
                    data['key']='previous'
                    await route.fulfill(json=data)
                if mode=='mixed':
                    await p.route('**/'+('packed-main' if packed else 'quick-any')+'.json*',wrong)
                if mode in ('retry','cancel','navigate'):
                    await p.route('**/'+f+'*',anyfile)
                if mode=='menu':await p.route('**/disease_classes.json*',delay)
                if mode=='reverse':await p.route('**/'+('packed-main.json' if packed else 'cards_mgi_index.json')+'*',delay)
                await p.goto(link+'gene=Maf')
                if mode=='mixed':
                    await p.wait_for_function("document.querySelector('#gene-status').textContent.includes('retry')")
                    assert not await p.locator('tr.card-row').count()
                    out.append([mode,'stale file rejected',errors])
                    await ctx.close()
                    continue
                await p.wait_for_function("document.querySelector('#result-total').textContent==='18 cards'")
                assert not set([f,'disease.json','disease_extension.json','disease_classes.json']).intersection(requests)
                before=await p.evaluate('stats().sig')
                assert sha(json.dumps(before).encode())==json.loads((OUT/'expected.json').read_text())['pc-Maf']
                def click(sel):return p.evaluate("x=>document.querySelector(x).click()",sel)
                if mode=='menu':
                    await click('#open-disease')
                    await click('#open-disease')
                    await p.locator('#filter-disease-options label').first.wait_for()
                    assert requests.count('disease_classes.json')==1
                elif mode=='reverse':
                    await p.wait_for_timeout(400)
                    assert before==await p.evaluate('stats().sig')
                else:
                    await click('#show-untested')
                    if mode=='retry':
                        await p.wait_for_function("!document.querySelector('#show-untested').checked")
                        assert 'retry' in await p.locator('#gene-status').text_content()
                        await click('#show-untested')
                    if mode=='navigate':
                        await p.evaluate("location.hash='gene=Cyp7a1'")
                        await p.wait_for_function("document.querySelector('#result-query').innerText.includes('Cyp7a1')")
                        await p.wait_for_timeout(1250)
                        assert sha(json.dumps(await p.evaluate('stats().sig')).encode())==json.loads((OUT/'expected.json').read_text())['pc-Cyp']
                    else:
                        if mode=='cancel':
                            await click('#show-untested')
                            await p.wait_for_timeout(1100)
                            assert before==await p.evaluate('stats().sig')
                            await click('#show-untested')
                        await p.wait_for_function("location.hash.includes('untested=1')")
                        assert sha(json.dumps(await p.evaluate('stats().sig')).encode())==json.loads((OUT/'expected.json').read_text())['pc-any']
                        await click('#show-untested')
                        await click('#show-untested')
                    assert requests.count(f)==1+(mode=='retry')
                assert not errors,errors
                out.append([mode,requests.count(f)])
                print(out[-1],flush=True)
                await ctx.close()
            await b.close()
    finally:
        proc.stdin.close()
        proc.wait()
        (OUT/(name+'-race.json')).write_text(json.dumps(out))
asyncio.run(check(Path(sys.argv[1]),sys.argv[2]))
