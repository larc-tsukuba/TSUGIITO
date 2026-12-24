"""Browser checks for pagination and the boundary between result rows and the toolbar."""
import os
import sys
from playwright.sync_api import sync_playwright

base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8702/results.html"
query = "diseaseGroup=MONDO%3A0004995&filter-mp=top%3AMP%3A0005385&filter-disease=ORPHA%3A154"


def cards(page):
    return page.locator("tr.card-row:visible").evaluate_all(
        'rows => rows.map(r => r.querySelector("button.gene").dataset.cardId)')


def collect(page, size):
    page.select_option(".pages-top select", str(size))
    result = []
    while True:
        batch = cards(page)
        assert 0 < len(batch) <= size
        assert page.input_value(".pages-bottom select") == str(size)
        result.extend(batch)
        next_page = page.locator(".pages-bottom [data-step=next]")
        if next_page.is_disabled():
            break
        assert len(batch) == size
        next_page.click()
    assert len(result) == len(set(result))
    return result


def check_scroll(page):
    # The outer page moves the entire list, without changing the row in view.
    region = page.locator(".hypothesis-table:visible:has(> .comparison)")
    region.evaluate("e => scrollBy(0, e.getBoundingClientRect().top - 215)")
    assert region.bounding_box()["y"] > 86

    def position():
        return region.evaluate("e => [scrollY, e.scrollTop]")

    def wheel(x, y, delta):
        page.mouse.move(x, y)
        page.mouse.wheel(0, delta)
        page.wait_for_timeout(300)
        return position()

    initial, top = position()
    assert top == 0 and initial > 0
    assert wheel(800, 660, -200) == [initial, 0]
    outer, inner = wheel(800, 660, 260)
    assert outer == initial and inner > 0
    up, saved = wheel(230, 86, -120)
    assert up < outer and saved == inner
    down, saved = wheel(8, 545, 100)
    assert down > up and saved == inner
    assert wheel(800, 660, -100)[1] < inner
    end = wheel(800, 660, 100000)
    assert end[0] == down and end[1] > inner
    assert wheel(800, 660, 500) == end
    assert wheel(800, 660, -100000) == [down, 0]
    assert wheel(800, 660, -500) == [down, 0]
    wheel(800, 660, 260)


def check_touch(page):
    page.evaluate("scrollTo(0, document.scrollingElement.scrollHeight - innerHeight - 300)")
    session = page.context.new_cdp_session(page)

    def position():
        return page.locator("#results").evaluate("e => [scrollY, e.scrollTop]")

    def swipe(x):
        for i in range(9):
            session.send("Input.dispatchTouchEvent", {
                "type": "touchMove" if i else "touchStart",
                "touchPoints": [{"x": x, "y": 610 - i * 21}],
            })
            page.wait_for_timeout(45)
        session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        page.wait_for_timeout(700)
        return position()

    initial, top = position()
    outer, inner = swipe(170)
    assert outer == initial and inner > top
    moved, saved = swipe(4)
    assert moved > outer and saved == inner
    session.detach()


with sync_playwright() as pw:
    path = os.getenv("CHROMIUM_PATH")
    browser = pw.chromium.launch(executable_path=path) if path else pw.chromium.launch(channel="chrome")
    p = browser.new_page(viewport={"width": 1700, "height": 1100})
    p.goto(base + "#" + query)
    p.wait_for_selector("tr.card-row:visible")
    assert p.input_value(".pages-top select") == "10"
    colors = "el => { const s = getComputedStyle(el); return [s.color, s.backgroundColor, s.borderColor]; }"
    selected = p.locator(".filter-button.applied").first.evaluate(colors)
    for button in p.locator(".page-links [aria-current]").all():
        assert button.evaluate(colors) == selected
    assert len(cards(p)) == 10
    check_scroll(p)
    first = cards(p)
    p.locator(".pages-top [data-step=next]").click()
    assert p.locator("#results").evaluate("e => e.scrollTop") == 0
    second = cards(p)
    assert first != second and "page=2" in p.url
    p.reload()
    p.wait_for_selector("tr.card-row:visible")
    assert cards(p) == second
    p.go_back()
    p.wait_for_selector(".pages-top [aria-label='Page 1'][aria-current]")
    assert cards(p) == first
    p.go_forward()
    p.wait_for_selector(".pages-top [aria-label='Page 2'][aria-current]")
    assert cards(p) == second
    ordered = collect(p, 10)
    assert collect(p, 50) == ordered
    assert len(ordered) == int(p.locator(".pages-top .page-count").inner_text().split()[-2].replace(",", ""))
    assert collect(p, 100) == ordered
    p.locator("#refine-tags button").first.click()
    assert "page=" not in p.url
    p.locator("#open-disease").click()
    options = p.locator("#filter-disease-options")
    options.hover()
    start = p.evaluate("scrollY")
    p.mouse.wheel(0, 300)
    p.wait_for_function('document.querySelector("#filter-disease-options").scrollTop > 0')
    assert p.evaluate("scrollY") == start
    mobile = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    mobile.goto(base + "#" + query)
    mobile.wait_for_selector("tr.card-row:visible")
    check_touch(mobile)
    assert collect(mobile, 30) == ordered
    for query_type in ("gene=Cyp7a1", "phenotype=MP:0001304"):
        p.goto("about:blank")
        p.goto(base + "#" + query_type)
        p.wait_for_selector("tr.card-row:visible")
        check_scroll(p)
    print(f"Verified scrolling, history, filters and {len(ordered)} cards on desktop and mobile.")
    browser.close()
