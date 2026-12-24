from bench import *
from playwright.sync_api import sync_playwright
proc,url=server([Path('.')])
try:
 with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome')
    for width in (390,1900):
        p=browser.new_page(viewport={'width':width,'height':920},is_mobile=width==390,has_touch=width==390)
        p.goto(url+'0/index.html')
        heart=p.locator('#disease-categories a').filter(has_text='Cardiovascular diseases').first
        svg=heart.locator('svg').inner_html()
        heart.click()
        title=p.locator('#result-query')
        icon=title.locator('svg')
        icon.wait_for()
        assert 'cardiovascular disorder' in title.text_content() and '269 diseases' in title.text_content()
        assert icon.count()==1 and icon.inner_html()==svg and icon.get_attribute('aria-hidden')=='true'
        assert title.evaluate("""e=>e.scrollWidth<=e.clientWidth+1 && e.getBoundingClientRect().right<=innerWidth &&
            e.querySelector("svg").getBoundingClientRect().right<e.querySelector(".category-heading span").getBoundingClientRect().left""")
        p.locator('.result-toolbar').screenshot(path=OUT/('cardiovascular-'+str(width)+'.png'))
        print(width,title.text_content(),icon.bounding_box())
        p.locator('#refine-tags button').first.click()
        assert icon.count()==1
        p.evaluate("location.hash='gene=Maf'")
        p.wait_for_function("document.querySelector('#result-query').textContent==='Maf'")
        assert icon.count()==0
        p.go_back()
        icon.wait_for()
        assert icon.count()==1 and icon.inner_html()==svg
        p.goto(url+'0/index.html')
        source=p.locator('#organs a').filter(has_text='cardiovascular system').first
        assert source.locator('svg').inner_html()==svg
        source.click()
        icon.wait_for()
        assert icon.count()==1 and icon.inner_html()==svg
        assert 'cardiovascular system' in title.text_content()
        p.locator('.result-toolbar').screenshot(path=OUT/('phenotype-'+str(width)+'.png'))
        print(width,title.text_content(),icon.bounding_box())
        p.evaluate("location.hash='phenotype=MP:0001304'")
        p.wait_for_function("document.querySelector('#result-query').textContent.includes('cataract')")
        assert icon.count()==0
        p.close()
    browser.close()
finally:
    proc.stdin.close()
    proc.wait()
