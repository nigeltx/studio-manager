from playwright.sync_api import sync_playwright
from pathlib import Path
import os
p=(Path(__file__).resolve().parents[1] / 'dist/index.html').as_uri()
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'), args=['--no-sandbox','--disable-dev-shm-usage'])
 page=b.new_page(viewport={'width':1440,'height':900},device_scale_factor=1)
 errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(p)
 page.get_by_role('heading',name='Songs',exact=True).wait_for(timeout=8000)
 assert page.get_by_role('row').count()==7
 page.get_by_role('textbox',name='Search Songs').fill('glass')
 assert page.get_by_role('row').count()==2
 page.get_by_role('button',name='Clear filters').click()
 page.get_by_role('button',name='Velvet Circuit Presets · TM07-PR01').click()
 page.get_by_role('heading',name='Presets',exact=True).wait_for()
 assert page.get_by_role('heading',name='Velvet Circuit',exact=True).is_visible()
 page.get_by_role('combobox',name='Instrument filter').select_option('Iridium MKII')
 assert page.get_by_role('row').count()==2
 assert page.get_by_role('heading',name='Northern Light').is_visible()
 page.get_by_role('button',name='Card view').click()
 assert page.locator('.entry-card').count()==1
 page.get_by_role('button',name='Hide inspector').click()
 assert not page.get_by_role('complementary',name='Selected item details').is_visible()
 page.get_by_role('button',name='Show inspector').click()
 assert page.get_by_role('complementary',name='Selected item details').is_visible()
 page.get_by_role('button',name='Songs 6').click()
 assert page.get_by_role('heading',name='Songs',exact=True).is_visible()
 page.get_by_role('textbox',name='Search Songs').fill('zzzz')
 assert page.get_by_text('No matching songs').is_visible()
 page.get_by_role('button',name='Clear filters').first.click()
 page.get_by_role('button',name='Table view').click()
 page.set_viewport_size({'width':1280,'height':720})
 print('Page errors:',errors)
 assert not errors
 print('Browser interaction smoke test passed')
 b.close()
