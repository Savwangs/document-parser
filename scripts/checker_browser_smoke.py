"""Exercise the served demo with Chromium. Start docparse serve first."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

url=os.environ.get('CHECKER_TEST_URL','http://127.0.0.1:8000')
with sync_playwright() as playwright:
    browser=playwright.chromium.launch()
    page=browser.new_page(viewport={'width':1440,'height':1050},accept_downloads=True)
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.goto(url)
    expect(page.locator('#document option')).to_have_count(60)
    page.locator('#document').select_option('statement-001')
    expect(page.locator('#run')).to_be_enabled()
    page.locator('#document').select_option('invoice-001')
    expect(page.locator('#run')).to_be_enabled()
    page.locator('#scenario').select_option('balanced_change')
    page.get_by_role('button',name='Run check').click()
    expect(page.locator('#verdict')).to_have_text('Failure',timeout=45000)
    expect(page.locator('#equations')).to_contain_text('Submitted operands reconcile.')
    expect(page.locator('#equations')).to_contain_text('7525.00 − 21.00 + 1.00 = 7505.00')
    page.locator('#filter').select_option('fail')
    expect(page.locator('#findings button')).to_have_count(2)
    page.locator('#findings button').first.click()
    expect(page.locator('#evidence-detail')).to_contain_text('Claimed')
    expect(page.locator('.mark.selected')).to_have_count(1)
    expect(page.locator('#evidence-detail img')).to_be_visible()
    page.locator('.mark.selected').click()
    expect(page.locator('#evidence-detail')).to_be_visible()
    for kind in ('JSON','HTML'):
        with page.expect_download() as pending:
            page.get_by_role('link',name=kind+' report').click()
        download=pending.value
        assert download.suggested_filename==f'report.{kind.lower()}'
        assert Path(download.path()).stat().st_size>100
    screenshot=Path('work/checker-browser.png')
    screenshot.parent.mkdir(exist_ok=True)
    page.screenshot(path=screenshot)
    page.locator('#uploads summary').click()
    page.locator('input[name=pdf]').set_input_files('outputs/dataset/invoice-001.pdf')
    page.locator('input[name=claims]').set_input_files(
        {'name':'bad.json','mimeType':'application/json','buffer':b'{invalid'})
    page.get_by_role('button',name='Check upload').click()
    expect(page.locator('#progress')).to_contain_text('malformed',timeout=45000)
    expect(page.locator('#completeness')).to_contain_text('malformed')
    assert not errors, errors
    browser.close()
print('Chromium smoke passed: samples, scenarios, highlights, arithmetic, both downloads, failed upload.')
