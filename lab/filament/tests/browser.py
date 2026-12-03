"""Exercise the visible viewer with a real browser. Requires Playwright and Chromium."""
from argparse import ArgumentParser
from pathlib import Path
from playwright.sync_api import sync_playwright
import json
p=ArgumentParser();p.add_argument('--chrome',required=True);p.add_argument('--url',required=True);a=p.parse_args()
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=a.chrome,args=['--no-sandbox','--enable-unsafe-swiftshader','--use-angle=swiftshader','--disable-dev-shm-usage'])
    page=b.new_page(viewport={'width':960,'height':540});page.goto(a.url)
    page.wait_for_function("window.twin?.progress.sections.length>1 && window.twin.progress.first_frame_ms")
    page.mouse.click(475,326);page.wait_for_function("typeof window.twin.lastPick==='string'",timeout=15000)
    picked=page.evaluate('window.twin.lastPick')
    before=page.screenshot()
    page.mouse.move(480,350);page.mouse.down();page.mouse.move(600,365,steps=5);page.mouse.up();page.mouse.wheel(0,-160);page.wait_for_timeout(1000)
    after=page.screenshot()
    assert before!=after
    print(json.dumps({'picked':picked,'orbit_and_zoom_changed_image':True,'errors':page.evaluate('window.twin.progress.errors')},ensure_ascii=False));b.close()
