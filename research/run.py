"""Повторное получение среза от 28.12.2026. Не делает запросов в интернет."""
from pathlib import Path
import hashlib
import json
import runpy
import sqlite3
import sys
import os
import tempfile
import shutil

ROOT=Path(__file__).resolve().parent
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import pandas as pd
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pyarrow.dataset as ds
import clusters,scenarios,check_trial,report

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read_csv(path):
    return pd.read_csv(path,sep=';',dtype={'inn':str})

def snapshot(root):
    return {p.name:digest(p) for p in sorted((root/'inputs').iterdir()) if p.is_file() and not p.name.startswith('.') and 'Zone.Identifier' not in p.name}

def table_check(root):
    src=root/'inputs'
    out=root/'results'
    get=lambda n:read_csv(out/(n+'.csv'))
    t=get('target'); s=get('sites_414')
    m=pd.read_parquet(src/'matches.parquet')
    reg=pd.read_parquet(src/'registry.parquet')
    a=read_csv(src/'audit.csv')
    f=list(json.loads((src/'patterns.json').read_text('utf8')))
    evidence=read_csv(src/'evidence.csv')
    d=read_csv(root/'dictionary.csv')
    checks=[]
    def check(k,actual,expected):
        if actual!=expected:raise ValueError((k,actual,expected))
        checks.append([k,str(actual),str(expected),'OK'])
    check('Строки журнала',len(reg),484)
    check('Различные хосты двух групп',s.host.nunique(),414)
    check('Объём витрины',t.shape,(270,60))
    check('Резерв с присвоенным форматом',int(s.loc[s.cohort=='Резерв','segment'].notna().sum()),0)
    check('Несогласованные хосты',int((t.domain!=t.site_id.map(s.set_index('site_id').host)).sum()),0)
    check('Повторы ключа совпадения',int(m.duplicated(['site_id','feature','seq']).sum()),0)
    check('Строк в журнале совпадений',len(m),13945)
    check('Колонки словаря',list(t.columns)==d.field.tolist(),True)
    check('Расхождения по пропускам',int((t.isna().sum().to_numpy()!=d.missing.to_numpy()).sum()),0)
    check('Несовпадения двоичных признаков',int((s.set_index('site_id').loc[t.site_id,f].to_numpy()!=t[f].to_numpy()).sum()),0)
    joined=evidence.merge(m[(m.seq==1)&m.site_id.isin(t.site_id)],left_on=['site_id','code'],right_on=['site_id','feature'],how='outer',validate='1:1')
    check('Сверка первых совпадений',len(joined),2073)
    check('Ошибки позиций',int(joined.end.ne(joined.char_end).sum()),0)
    check('Годовые записи',len(get('panel')),218)
    check('Число ИНН',get('panel').inn.nunique(),54)
    check('Технические профили',len(get('technical')),29)
    check('Расхождения с альтернативным источником, сохранены',int((a.same==0).sum()),13)
    check('Допустимые наборы',len(get('portfolios')),80)
    check('Наборы в лимите 8',len(get('regret')),39)
    check('Оценка Брайера M2',round(float(get('scores').query("model=='M2' and penalty==1").iloc[0].brier),4),0.188)
    check('Число тестовых групп для каждого города',int(get('oof').groupby('city').fold.nunique().max()),1)
    check('Кластеризация, сумма наблюдений',int(get('profiles').sites.sum()),270)
    check('Число сценариев затрат',len(get('cost_grid')),4374)
    check('Число выбранных наборов по всем условиям',int(get('scenario_summary').wins.sum()),104976)
    par=ds.dataset(out/'scenarios',format='parquet',partitioning='hive')
    check('Число разделов',len(list(par.get_fragments())),24)
    check('Число расчётных строк',par.count_rows(),8398080)
    # Контроль каждого раздела независимо от построителя, включая единственность победителя.
    count=0
    for frag in par.get_fragments():
        used=np.zeros(4375,dtype=int)
        for b in frag.to_batches(columns=['cost_id','selected','cost','feasible'],batch_size=32768):
            q=b.to_pandas()
            assert (q.feasible==(q.cost<=8)).all() and (q.feasible|~q.selected).all()
            used+=np.bincount(q.cost_id[q.selected],minlength=4375)
        count+=int((used[1:]!=1).sum())
    check('Сценарии без единственного выбора',count,0)
    scenarios.write_csv(pd.DataFrame(checks,columns=['rule','observed','expected','status']),out/'quality.csv')
    return len(checks)

def consolidate(root):
    src=root/'inputs';out=root/'results'
    target=read_csv(out/'target.csv')
    oof=read_csv(out/'oof.csv')
    c=read_csv(out/'clusters.csv')
    extended=read_csv(out/'sites_414.csv')
    final=target.merge(extended[['site_id','hits','signup_count','first_intent','any_class','any_card','check_suffix']],on='site_id',validate='1:1')
    final=final.merge(c[['site_id','cluster','medoid','distance']],on='site_id',validate='1:1')
    final=final.merge(oof[['site_id','fold','M0','M1','M2']],on='site_id',validate='1:1')
    assert final.shape==(270,73)
    scenarios.write_csv(final,out/'model_input.csv')
    final.to_parquet(out/'model_input.parquet',index=False,compression='zstd')
    d=read_csv(root/'dictionary.csv')
    extra=[
      ('hits','Число всех совпадений с повторами','Первые 3 000 знаков'),
      ('signup_count','Число приглашений с повторами','Первые 3 000 знаков'),
      ('first_intent','Объект первого приглашения по словарю','Категория'),
      ('any_class','Есть явное приглашение на занятие','0 или 1'),
      ('any_card','Есть предложение карты или абонемента после приглашения','0 или 1'),
      ('check_suffix','Повтор двух последних частей хоста в 414 строках','Флаг, требует проверки'),
      ('cluster','Группа PAM при h=3000','Номер'),
      ('medoid','Представитель группы','Код сайта'),
      ('distance','Расстояние Жаккара до представителя','0–1'),
      ('fold','Номер отложенного блока','1–5'),
      *[(k,'Вневыборочная оценка наличия маркера signup по модели '+k,'Вероятность 0–1') for k in ['M0','M1','M2']]]
    for key,desc,unit in extra:d.loc[len(d)]=[key,desc,unit,final[key].count(),final[key].isna().sum()]
    d['dtype']=final.dtypes.astype(str).to_list()
    d['source']=['target']*60+['sites_414']*6+['clusters']*3+['oof']*4
    d['role_M2']='excluded'
    d.loc[d.field.isin(['segment','page','schedule','price','trial','tariff','coach','buy','account','callback','contacts']),'role_M2']='predictor'
    d.loc[d.field=='signup','role_M2']='target'
    scenarios.write_csv(d,out/'dictionary_73.csv')
    assert d.field.tolist()==list(final.columns)
    table_check(root)
    # Единый файл для SQL. Крупная расчётная таблица остаётся в Parquet.
    dbname=out/'study.sqlite'
    if dbname.exists():dbname.unlink()
    catalog=[]
    with sqlite3.connect(dbname) as db:
        for place in (src,out):
            for file in sorted(place.iterdir()):
                if file.suffix not in ('.csv','.parquet'):continue
                if file.suffix=='.parquet' and file.with_suffix('.csv').exists():continue
                frame=read_csv(file) if file.suffix=='.csv' else pd.read_parquet(file)
                frame.to_sql(file.stem,db,index=False)
                catalog.append([file.stem,file.relative_to(root).as_posix(),len(frame),frame.shape[1],digest(file)])
        db.executescript((root/'views.sql').read_text('utf8'))
        db.executescript((root/'trial.sql').read_text('utf8'))
        db.executescript("""
        CREATE UNIQUE INDEX ix_reg ON registry(site_id);
        CREATE UNIQUE INDEX ix_extended ON sites_414(site_id);
        CREATE UNIQUE INDEX ix_m ON matches(site_id,feature,seq);
        CREATE UNIQUE INDEX ix_f ON target(site_id);
        CREATE UNIQUE INDEX ix_model ON model_input(site_id);
        CREATE UNIQUE INDEX ix_cost ON cost_grid(cost_id);
        CREATE INDEX ix_features ON matches(feature,char_end);
        CREATE INDEX ix_summary ON scenario_summary(segment,h,gamma);
        """)
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert db.execute('SELECT count(*) FROM site_review').fetchone()==(270,)
        db.executescript((root/'queries.sql').read_text('utf8'))
        catalog=pd.DataFrame(catalog,columns=['relation','source_file','rows','columns','sha256'])
        catalog.to_sql('catalog',db,index=False)
        scenarios.write_csv(catalog,out/'catalog.csv')
    db.close()
    check_trial.test()
    print('Финальная витрина:',final.shape,'Проверок:',len(read_csv(out/'quality.csv')))

def main():
    if not __debug__:raise RuntimeError('Выполните python run.py без отключения assert.')
    assert snapshot(ROOT)==json.loads((ROOT/'inputs_manifest.json').read_text('utf8')),'Изменены входные файлы. Для новой версии обновите паспорт и контрольные величины.'
    if '--verify' in sys.argv:
        with sqlite3.connect((ROOT/'results/study.sqlite').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
            assert db.execute('SELECT count(*) FROM model_input').fetchone()==(270,)
            for name,sha in db.execute('SELECT source_file,sha256 FROM catalog'):
                assert digest(ROOT/name)==sha,name
        check_trial.test()
        scenarios.verify(ROOT/'results')
        print('Контроль исходных и итоговых файлов пройден.')
        return
    # Не заменяем проверенную выдачу, если какой-либо этап завершился ошибкой.
    with tempfile.TemporaryDirectory(dir=ROOT,prefix='build_') as tmp:
        temp=Path(tmp)
        shutil.copytree(ROOT/'inputs',temp/'inputs')
        for file in ['analysis.py','rebuild.py','dictionary.csv','trial.sql','queries.sql','views.sql']:
            shutil.copy2(ROOT/file,temp/file)
        for stage in ['rebuild.py','analysis.py']:
            runpy.run_path(str(temp/stage))
        clusters.run(temp)
        scenarios.run(temp)
        consolidate(temp)
        target=ROOT/'results'
        if target.exists():target.rename(temp/'previous')
        try:(temp/'results').rename(target)
        except Exception:
            if (temp/'previous').exists():(temp/'previous').rename(target)
            raise
    report.build(ROOT)
    print('Обновлён каталог results.')
if __name__=='__main__':main()
