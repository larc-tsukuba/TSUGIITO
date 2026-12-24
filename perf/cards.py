"""Browser regression checks for the 2026-12-20 card examples. Run python perf/cards.py."""

from pathlib import Path
import re

from playwright.sync_api import sync_playwright

from bench import server


def check_reports(page, url):
    # Make late strain lookups deterministic without timing assumptions.
    page.add_init_script("""{
        const fetchData = window.fetch;
        const gate = new Promise(resolve => window.releaseParts = resolve);
        window.fetch = async (...args) => {
            if (String(args[0]).includes('/card_parts/')) await gate;
            return fetchData(...args);
        };
    }""")
    page.goto(url + "#card=M021754", wait_until="domcontentloaded")
    card = page.locator(".card-float")
    reports = card.locator(".report-entry")
    reports.first.wait_for()
    assert reports.count() == 91 and not card.locator(".resource-fold").count()
    assert card.get_attribute("aria-busy") == "true"
    page.evaluate("releaseParts()")
    card.locator(".strain-section").wait_for()
    assert not card.get_attribute("aria-busy")
    counts = [int(m[1]) if (m := re.search(r"(\d+) PMIDs", t)) else 1
              for t in card.locator(".report-meta").all_text_contents()]
    assert counts == sorted(counts, reverse=True) and counts[0] == 5
    search = card.locator(".report-fold input")
    for query in ["CD4", "2053595", "nonexistent", ""]:
        search.fill(query)
        n = card.locator(".report-entry:not([hidden])").count()
        if query == "CD4":
            assert 0 < n < 91
        elif query == "2053595":
            assert n == 24  # A single paper can report multiple phenotypes.
        else:
            assert n == (0 if query else 91)
    title = reports.first.locator("summary").first
    title.click()
    reports.first.locator(".report-body").wait_for()
    title.click()
    assert not reports.first.evaluate("r => r.open")
    card.locator(".card-nav").get_by_text("Cre lines").click()
    rows = card.locator(".cre-table tbody tr")
    assert rows.count() == 5
    assert "317" in card.locator(".cre-bar output").inner_text()
    card.get_by_label("Next Cre lines").last.click()
    assert card.locator(".cre-bar output").inner_text().startswith("6–10")
    assert card.locator(".cre-bar").evaluate(
        "bar => bar.getBoundingClientRect().top >= document.querySelector('.card-float .card-controls').getBoundingClientRect().bottom")
    cre = card.locator(".cre-bar input")
    cre.fill("Cgn Mx1")
    assert rows.count() == 1
    rows.locator(".cre-stocks summary").click()
    cre.fill("APB:7928")
    assert "APB:7928" in rows.first.inner_text()
    card.locator(".card-nav").get_by_text("Cre lines").click()
    assert card.locator(".card-nav [aria-current]").inner_text() == "Cre lines"
    assert card.evaluate("c => c.scrollWidth === c.clientWidth")


def check_selection(page, url):
    page.goto(url + "#phenotype=MP%3A0005387", wait_until="domcontentloaded")
    page.wait_for_selector('#cards button[data-card-id="M021754"]')
    page.evaluate("""() => {
        const fetchData = window.fetch;
        const gate = new Promise(resolve => window.resumeNotes = resolve);
        window.fetch = async (...args) => {
            if (String(args[0]).includes('/notes/1891436.json')) await gate;
            return fetchData(...args);
        };
    }""")
    fox = page.locator('#cards button[data-card-id="M021754"]').first
    tert = page.locator('#cards button[data-card-id="M027877"]').first
    fox.evaluate("b => b.click()")
    assert fox.get_attribute("aria-current") == "true"
    tert.evaluate("b => b.click()")
    page.wait_for_selector('#card[data-card-id="M027877"] .resource-fold')
    page.evaluate("resumeNotes()")
    page.wait_for_load_state("networkidle")
    assert page.locator("#cards .selected button.gene[aria-current]").get_attribute("data-card-id") == "M027877"
    assert page.locator("#card").get_attribute("data-card-id") == "M027877"
    fox.evaluate("b => { b.click(); b.click(); }")
    assert not page.locator("#card").is_visible()
    assert not page.locator("#cards .selected").count()


def main():
    proc, host = server([Path.cwd()])
    errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome")
            for test, width in [(check_reports, 1260), (check_reports, 390), (check_selection, 1260)]:
                page = browser.new_page(viewport={"width": width, "height": 850})
                page.set_default_timeout(12000)
                page.on("pageerror", lambda e: errors.append(str(e)))
                test(page, host + "0/results.html")
                assert not errors, errors
                page.close()
                print(test.__name__, width, "OK")
            browser.close()
    finally:
        proc.stdin.close()
        proc.wait(timeout=5)


if __name__ == "__main__":
    main()
