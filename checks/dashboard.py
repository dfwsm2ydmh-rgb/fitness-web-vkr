"""Проверка выбора среза в локальном отчёте на широком и узком экране."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import argparse
import shutil
import os


def check(page,expected):
    assert page.locator("section:visible").count()==1
    assert page.locator("section:visible .diff b").all_inner_texts()==expected
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("demo",type=Path,help="Результат python -m studio.dashboard report.html --demo")
    parser.add_argument("--screenshot",type=Path)
    args=parser.parse_args()
    with sync_playwright() as pw:
        chromium=os.environ.get("CHROME_PATH") or shutil.which("chromium")
        browser=pw.chromium.launch(executable_path=chromium,headless=True)
        for width in (1120,390):
            page=browser.new_page(viewport={"width":width,"height":590})
            page.goto(args.demo.resolve().as_uri())
            final=["+1,00 п. п.","0,00 п. п."]
            check(page,final)
            if args.screenshot and width==1120:
                page.screenshot(path=args.screenshot,full_page=True)
            page.get_by_text("Первый срез",exact=True).click()
            check(page,["+0,80 п. п.","-0,20 п. п."])
            assert page.locator("section:visible tr:nth-child(2) td:nth-child(5)").inner_text().replace("\xa0"," ")=="3,80 %"
            page.get_by_text("Через секунду",exact=True).click()
            check(page,final)
            page.close()
            print("OK",width)
        browser.close()


if __name__=="__main__":
    main()
