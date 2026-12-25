"""Exercise the packaged interface in Edge using live counters and inert action stubs."""
from pathlib import Path
import time
from playwright.sync_api import sync_playwright
from whyslow import Monitor

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel='msedge')
    page = browser.new_page(viewport={'width':1140, 'height':800})
    page.set_default_timeout(12000)
    errors = []
    page.on('pageerror', lambda err: errors.append(str(err)))
    monitor = Monitor()
    monitor.sample()
    time.sleep(0.4)
    sample = monitor.sample()
    page.goto(Path('index.html').resolve().as_uri())
    page.evaluate("""sample => {
      window.pywebview={api:{sample:async()=>sample,
        tools_info:async()=>({drives:[{name:'C',free:70,total:100,percent:30}],battery:{percent:75,plugged:true}}),
        check_updates:async()=>({available:true,number:5,current:4,revision:'test',sha:'abc',message:'Ready'}),
        install_update:async sha=>{window.installed=sha;return 'Done'},
        end_task:async pid=>{window.ended=pid;return 'Sent'}}}
      window.dispatchEvent(new Event('pywebviewready'))
    }""", sample)
    page.wait_for_selector('tbody tr')
    page.wait_for_timeout(800)
    page.screenshot(path='overview.png')
    for i in range(4):
        page.locator('.grid button').nth(i).click()
        assert page.locator('#explain').inner_text()
    page.click('#toolsBtn')
    page.wait_for_selector('#drives progress')
    assert '75%' in page.locator('#power').inner_text()
    page.click('#reset')
    page.click('#refresh')
    page.click('#done')
    page.click('#advanced')
    assert page.locator('.core').count() == len(sample['cores'])
    page.click('#more')
    page.click('#pause')
    page.select_option('select', 'ram')
    page.fill('input', 'unknown-00000')
    assert page.locator('#empty').is_visible()
    page.fill('input', '')
    page.locator('.end').first.click()
    page.click('#confirm button:first-child')
    assert not page.evaluate('window.ended')
    page.locator('.end').first.click()
    page.click('#confirm .primary')
    page.wait_for_function('window.ended > 0')
    page.click('#updates')
    page.click('#install')
    page.wait_for_function("window.installed==='abc'")
    page.click('#close')
    page.set_viewport_size({'width':740, 'height':560})
    assert page.evaluate('document.body.scrollWidth <= innerWidth')
    page.click('nav button:first-child')
    assert page.locator('#details').is_visible()
    assert page.evaluate('document.body.scrollWidth <= innerWidth')
    assert not errors, errors
    browser.close()
