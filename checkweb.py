import os, shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright
with TemporaryDirectory() as shots, sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.environ.get('CHROME_PATH') or shutil.which('chromium'),headless=True)
 for w in (1220,390,340):
  page=b.new_page(viewport={'width':w,'height':910})
  page.set_default_timeout(4000)
  page.on("pageerror",lambda e:print("ERROR",e))
  page.goto((Path(__file__).resolve().parent/'docs/index.html').resolve().as_uri())
  assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
  page.locator('#full').focus()
  page.keyboard.press('Enter')
  print(w,page.locator('[data-alt]').all_inner_texts())
  assert page.locator('[data-alt]').count()==3
  page.screenshot(path=f'{shots}/demo{w}.png')
  page.locator('[data-alt="5"]').focus();page.keyboard.press('Enter')
  page.select_option('#variant','A')
  assert '100' in page.inner_text('#book')
  page.locator('#book').focus();page.keyboard.press('Enter')
  page.click('#analyt')
  page.click('[data-visit]')
  assert 'сеансе — 1' in page.inner_text('#activity')
  page.screenshot(path=f'{shots}/data{w}.png')
  page.click('[data-page=control]')
  assert '4' in page.frame_locator('#control').locator('body').inner_text()
  page.click('[data-page=method]')
  f=page.frame_locator('#method')
  assert f.locator('#chosen').inner_text()=='PTCL'
  f.locator('#clubs').click()
  assert f.locator('#chosen').inner_text()=='PCLF'
  f.locator('#fix').click()
  assert '23' in f.locator('#stats').inner_text()
  assert f.locator('body').evaluate('b=>b.scrollWidth<=innerWidth')
  f.locator('#tab2').click()
  assert '65709' in ''.join(f.locator('#npv').inner_text().split())
  f.locator('#b16').click()
  assert '52470' in ''.join(f.locator('#npv').inner_text().split())
  page.click("#report .close")
  page.locator('[data-slot="0"]').click();page.click('#book');page.click('#cancel')
  assert 'отменена' in page.inner_text('#note')
  page.close()
 b.close()
