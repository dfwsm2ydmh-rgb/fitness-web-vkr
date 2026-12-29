"""Восстановление витрины из сохранённых позиций без сетевых запросов."""
from pathlib import Path

import pandas as pd
from mark import RULES

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'inputs';OUT=ROOT/'results';OUT.mkdir(exist_ok=True)
def source(k):return pd.read_parquet(SOURCE/(k+'.parquet'))
reg,occ,check,repeat=map(source,['registry','matches','recheck','recheck_matches'])
sites=reg[reg.cohort.isin(['Основа','Резерв'])].set_index('site_id')
assert reg.site_id.is_unique and reg.host.is_unique and reg.candidate.is_unique
assert len(reg)==484 and len(sites)==414
assert set(occ.site_id)<=set(sites.index)
assert not occ.duplicated(['site_id','feature','seq']).any()
assert (occ.char_start>=1).all() and (occ.char_start<=occ.char_end).all()
assert (occ.char_end<=occ.site_id.map(sites.text_n)).all()
assert occ.feature.isin(RULES).all() and set(repeat.site_id)<=set(check.site_id)
def wide(events,h,idx):
    e=events.loc[events.char_end<=h]
    stats=e.groupby(['site_id','feature']).size().unstack().reindex(index=idx,columns=list(RULES)).fillna(0)
    ans=stats.gt(0).astype('int8')
    core=ans[['schedule','price','trial','signup']]
    ans['score']=core.sum(axis=1)/4
    ans['all4']=core.min(axis=1)
    ans['hits']=stats.sum(axis=1).astype('int32')
    ans['signup_count']=stats.signup.astype('int32')
    r=e[e.feature=='signup'].copy()
    known=r.intent_end.fillna(h+1)<=h
    r.loc[~known,'intent']='Не уточнено'
    r.loc[~known,'first_phrase']=None
    first=r.loc[r.seq==1].set_index('site_id')
    ans['first_intent']=first.intent.reindex(idx).fillna('Нет совпадения')
    ans['first_phrase']=first.first_phrase.reindex(idx)
    for k,title in [('any_class','Занятие или тренировка'),('any_card','Карта или абонемент')]:
        ans[k]=idx.isin(r.loc[r.intent.eq(title),'site_id']).astype('int8')
    return ans
main=wide(occ,3000,sites.index)
diff=wide(repeat,3000,pd.Index(check.site_id))[list(RULES)].ne(main.loc[check.site_id,list(RULES)])
assert (diff.sum(axis=1).values==check.n_changed.values).all()
features=sites.join(main)
features['check_suffix']=sites.host_suffix.duplicated(keep=False).astype('int8')
features=features.reset_index()
features.to_parquet(OUT/'sites_414.parquet',index=False)
features.to_csv(OUT/'sites_414.csv',sep=';',encoding='utf-8-sig',index=False)
sums=[]
for limit in (1500,3000,6000):
    rows=wide(occ,limit,sites.index)
    for label,fr in rows.groupby(sites.cohort):
        sums.append(dict(cohort=label,limit_chars=limit,sites=len(fr),matched=int(fr.hits.sum()),signup=int(fr.signup.sum()),all4=int(fr.all4.sum()),any_class=int(fr.any_class.sum()),any_card=int(fr.any_card.sum()),first_card=int(fr.first_intent.eq('Карта или абонемент').sum())))
summary=pd.DataFrame(sums)
summary.to_parquet(OUT/'coverage.parquet',index=False)
