from pathlib import Path
import shutil
import pytest


def test_portfolio_demo_filters_and_calculator():
    pw = pytest.importorskip('playwright.sync_api')
    chrome = shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome:
        pytest.skip('Chromium unavailable')
    path = Path(__file__).resolve().parents[1] / 'static/demo.html'
    with pw.sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome, headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        requests, errors = [], []
        page.on('request', lambda r: requests.append(r.url))
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.set_content(path.read_text())
        assert page.locator('#rows tr').count() == 2
        assert page.evaluate('React.version').startswith('16.')
        assert not page.locator('details').evaluate('(el) => el.open')
        page.locator('#league').select_option('Hockey')
        assert page.locator('#rows tr').count() == 1
        page.get_by_role('button', name='Calculator', exact=True).click()
        assert page.get_by_role('dialog').is_visible()
        assert page.locator('#odds-0').input_value() == '+108'
        assert page.locator('#odds-1').input_value() == '+104'
        assert page.locator('#profit').inner_text() == '$2.98'
        initial = page.locator('#calc-summary').inner_text()
        page.locator('#odds-0').fill('+109')
        assert page.locator('#calc-summary').inner_text() != initial
        page.locator('#odds-0').fill('0')
        assert 'Enter valid' in page.locator('#calc-summary').inner_text()
        page.get_by_role('button', name='Reset sample odds').click()
        assert page.locator('#calc-summary').inner_text() == initial
        page.locator('#amount').fill('200')
        assert '$200.00' in page.locator('#calc-summary').inner_text()
        page.locator('#stake-0').fill('50')
        assert page.locator('#stake-0').input_value() == '50'
        assert page.locator('#amount').input_value() == '100.98'
        page.locator('#round').check()
        assert page.locator('#stake-1').input_value() == '51'
        page.locator('#odds-1').fill('-200')
        assert 'No positive hypothetical return' in page.get_by_role('dialog').inner_text()
        page.keyboard.press('Escape')
        assert not page.get_by_role('dialog').count()
        assert page.get_by_role('button', name='Calculator', exact=True).evaluate('(el) => el === document.activeElement')
        page.get_by_role('button', name='Reset filters').click()
        page.get_by_role('button', name='Low hold', exact=True).click()
        assert page.locator('#rows tr').count() == 1
        page.get_by_role('button', name='Calculator', exact=True).click()
        assert float(page.locator('#roi').inner_text().rstrip('%')) < 0
        page.keyboard.press('Escape')
        page.get_by_role('button', name='All odds', exact=True).click()
        assert page.locator('#rows tr').count() == 18
        page.get_by_role('button', name='Market comparison', exact=True).click()
        assert page.locator('#rows tr').count() == 9
        page.get_by_role('button', name='Data validation', exact=True).click()
        page.locator('#state').select_option('excluded')
        assert page.locator('#rows tr').count() == 5
        page.get_by_role('button', name='Generate local snapshot').click()
        pw.expect(page.locator('#snapshot')).to_contain_text('snapshot 2')
        assert not errors
        assert not requests
        browser.close()
