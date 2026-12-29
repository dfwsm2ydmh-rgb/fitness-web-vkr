"""Автотест собственного Django-приложения с JavaScript и без него."""
import os
import statistics
import sys
import tempfile
import shutil
from threading import Thread
from pathlib import Path
from wsgiref.simple_server import make_server, WSGIRequestHandler
from time import perf_counter_ns
from unittest.mock import patch
from playwright.sync_api import sync_playwright


class Quiet(WSGIRequestHandler):
    def log_message(self,*args):
        pass


def check_views(root, url, snapshots):
    chromium=os.environ.get("CHROME_PATH") or shutil.which("chromium")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=chromium,headless=True)
        for variant in ("A","B","T","F"):
            root.EXPERIMENT="layout" if variant in ("A","B") else "content"
            with patch.object(root,"pick",return_value=variant):
                for width,js in ((1200,True),(390,True),(1200,False)):
                    context=browser.new_context(viewport={"width":width,"height":850},java_script_enabled=js)
                    pg=context.new_page()
                    pg.goto(url+"?utm_source=search",wait_until="networkidle")
                    assert pg.locator(".rate strong").is_visible()==(variant!="A")
                    if variant=="A":
                        pg.locator("#details details").first.locator("summary").click()
                    assert pg.locator('.rate strong').inner_text()=="700 ₽"
                    assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    if snapshots and js and variant=="B":
                        pg.screenshot(path=snapshots / f"studio_{width}.png",full_page=True)
                    pg.locator(".days a").nth(1).click()
                    pg.wait_for_selector(".days a:nth-child(2)[aria-current]")
                    pg.locator(".lesson").nth(2).click()
                    pg.wait_for_selector('.lesson:nth-child(3)[aria-current]')
                    if variant=="A":
                        pg.locator("#details details").first.locator("summary").click()
                    assert pg.locator(".rate strong").inner_text() in ("1 100 ₽","1100 ₽","1\xa0100 ₽")
                    assert "Лесная" in pg.locator("dd").nth(1).inner_text()
                    pg.locator(".primary").click()
                    pg.wait_for_selector(".ticket",timeout=5000)
                    assert "18:00" in pg.locator(".ticket").inner_text()
                    assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    if snapshots and js and variant=="B" and width==1200:
                        pg.screenshot(path=snapshots / "ticket.png",full_page=True)
                    pg.locator(".ticket button").click()
                    pg.wait_for_selector(".lesson:nth-child(3)[aria-current]")
                    assert not pg.locator(".ticket").count()
                    assert "отменена" in pg.locator(".notice").inner_text()
                    context.close()
                    print("OK",variant,width,js)
        browser.close()


def benchmark(root):
    from django.test import Client
    c=Client()
    root.EXPERIMENT="layout"
    with patch.object(root,"pick",return_value="B"):
        c.get("/")
    days=[r["day"] for r in root.query("SELECT DISTINCT day FROM lesson ORDER BY day LIMIT 7")]
    samples=[[],[]]
    for i in range(220):
        for mode in (i%2,1-i%2):
            start=perf_counter_ns()
            out=c.get("/?day="+days[i%7],HTTP_X_SCHEDULE=str(mode))
            elapsed=(perf_counter_ns()-start)/1e6
            assert out.status_code==200 and days[i%7].encode() in out.content
            if i>=20:
                samples[mode].append((elapsed,len(out.content)))
    for name,s in zip(("full","partial"),samples):
        times,sizes=zip(*s)
        print(name,len(times),statistics.median(sizes),round(statistics.median(times),3),
              round(sorted(times)[189],3))


def main():
    output=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else None
    if output:
        output.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["STUDIO_DB"]=str(Path(tmp)/"web.sqlite3")
        from studio import app as root
        from django.core.wsgi import get_wsgi_application
        root.prepare()
        with make_server("127.0.0.1",0,get_wsgi_application(),handler_class=Quiet) as server:
            t=Thread(target=server.serve_forever,daemon=True)
            t.start()
            try:
                check_views(root,"http://127.0.0.1:"+str(server.server_port)+"/",output)
            finally:
                server.shutdown()
                t.join()
        benchmark(root)
        root.connection.close()


if __name__=="__main__":
    main()
