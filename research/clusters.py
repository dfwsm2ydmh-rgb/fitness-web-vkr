"""Анализ двоичных профилей. Разбиение не использует формат и выручку."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy.spatial.distance import pdist, squareform
from sklearn.metrics import adjusted_rand_score, silhouette_score

def pam(d, k):
    # BUILD. Каждый раз добавляем объект с наибольшим снижением суммарного расстояния.
    n=len(d)
    med=[int(np.round(d.sum(axis=0),10).argmin())]
    while len(med)<k:
        now=d[:,med].min(axis=1)
        total=np.minimum(d,now[:,None]).sum(axis=0)
        total[med]=np.inf
        med.append(int(np.round(total,10).argmin()))
    # SWAP. Среди всех одиночных замен принимаем лучшее строгое улучшение.
    while True:
        value=round(d[:,med].min(axis=1).sum(),10)
        variants=[]
        for j in range(k):
            reduced=med[:j]+med[j+1:]
            total=np.minimum(d,d[:,reduced].min(axis=1)[:,None]).sum(axis=0)
            total[med]=np.inf
            idx=int(np.round(total,10).argmin())
            variants.append((round(total[idx],10),j,idx))
        candidate,j,idx=min(variants)
        if candidate>=value:break
        med[j]=idx
    # Нумерация по коду медоида. При равных расстояниях выбирается первый.
    med=sorted(med)
    return med,d[:,med].argmin(axis=1),value

def run(base):
    f=list(json.loads((base/'inputs/patterns.json').read_text('utf-8')))
    p=pd.read_csv(base/'inputs/positions.csv',sep=';').sort_values('site_id').reset_index(drop=True)
    out=base/'results'
    rows=[]; assigned={}; profiles=[]
    for h in [3000,1500,6000]:
        x=p[f].le(h).astype(int)
        d=squareform(pdist(x.to_numpy(bool),metric='jaccard'))
        for k in range(2,7):
            med,c,v=pam(d,k)
            assigned[h,k]=c
            sil=silhouette_score(d,c,metric='precomputed')
            rows.append([h,k,v,sil,min(np.bincount(c)),adjusted_rand_score(assigned[3000,k],c)])
    m=pd.DataFrame(rows,columns=['h','k','distance_sum','silhouette','smallest','ari_vs_3000'])
    best=int(m.loc[m[m.h==3000].silhouette.idxmax(),'k'])
    x=p[f].le(3000).astype(int);d=squareform(pdist(x.to_numpy(bool),metric='jaccard'))
    med,c,v=pam(d,best)
    detail=p[['site_id','segment']].assign(cluster=c+1,medoid=p.site_id.to_numpy()[np.array(med)[c]],distance=d[:,med].min(axis=1),
                                         cluster_1500=assigned[1500,best]+1,cluster_6000=assigned[6000,best]+1)
    for i,j in enumerate(med):
        z=x[c==i]
        profiles.append(dict(cluster=i+1,medoid=p.site_id[j],sites=len(z),studios=int((p.loc[c==i,'segment']=='Студия').sum()),**z.sum().to_dict()))
    for name,t in [('cluster_scores',m),('clusters',detail),('profiles',pd.DataFrame(profiles))]:
        t.to_csv(out/(name+'.csv'),sep=';',index=False,encoding='utf-8-sig',float_format='%.10g')
if __name__=='__main__':run(Path(__file__).resolve().parent)
