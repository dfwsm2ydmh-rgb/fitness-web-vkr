"""Автономный отчёт для быстрой проверки расчётов. Собирается из файлов results."""
import json
from pathlib import Path
import pandas as pd

def build(root):
    def data(name):
        return pd.read_csv(root/'results'/(name+'.csv'),sep=';')
    p=data('portfolios')
    s=data('sites_414')
    fields=['site_id','cohort','host','city_search','segment','schedule','price','trial','signup','first_intent','url']
    mod=pd.read_csv(root/'inputs/modules.csv',sep=';')
    def rows(df):return json.loads(df.to_json(orient='records',force_ascii=False))
    d={'p':rows(p),'s':rows(s[fields]),'m':rows(mod)}
    page=(Path(__file__).parent/'resources/report_template.html').read_text('utf-8')
    (root/'START.html').write_text(page.replace('/*PAYLOAD*/',json.dumps(d,ensure_ascii=False).replace('<',r'\u003c')),encoding='utf-8')
if __name__=='__main__':build(Path(__file__).parent)
