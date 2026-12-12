"""Open the browser build headless, walk and fly, take screenshots: play.py <url> <outdir>"""
import sys, time, asyncio
from pathlib import Path
from playwright.async_api import async_playwright
url, out = sys.argv[1], sys.argv[2]
async def main():
    Path(out).mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        pg = await b.new_page(viewport={'width': 1280, 'height': 720})
        logs = []
        pg.on('console', lambda m: logs.append(m.text))
        pg.on('pageerror', lambda e: logs.append('PAGEERROR ' + str(e)))
        t0 = time.time(); await pg.goto(url)
        while time.time() - t0 < 120 and not any('joins game' in l for l in logs): await asyncio.sleep(2)
        if not any('joins game' in line for line in logs):
            raise RuntimeError("No player join recorded within 120s: " + "\n".join(logs[-12:]))
        print('joined after', round(time.time() - t0), 's'); await asyncio.sleep(20)
        got = pg.get_by_text('Got it')
        if await got.count(): await got.click()
        await pg.mouse.click(640, 360); await asyncio.sleep(1)
        await pg.screenshot(path=f'{out}/play-1.png')
        async def key(k, s): await pg.keyboard.down(k); await asyncio.sleep(s); await pg.keyboard.up(k)
        await key('w', 5); await asyncio.sleep(2); await pg.screenshot(path=f'{out}/play-2.png')
        async def chat(cmd):
            await pg.keyboard.press('t'); await asyncio.sleep(2); await pg.keyboard.type(cmd, delay=120); await pg.keyboard.press('Enter'); await asyncio.sleep(1)
        await chat('/grantme all'); await chat('/time 9:00')
        await pg.keyboard.press('k'); await asyncio.sleep(1)
        await chat('/teleport tester -40 30 -720'); await asyncio.sleep(4)
        await pg.mouse.move(640, 360); await pg.mouse.move(640, 420, steps=10); await asyncio.sleep(4)
        await pg.screenshot(path=f'{out}/play-3.png')
        for l in logs:
            if any(w in l for w in ('ERROR', 'PAGEERROR', 'CHAT', 'WARNING')): print(l[:200])
        await b.close()
asyncio.run(main())
