"""Раздельное хранение вычисленных сценариев. Ни одна строка здесь не является визитом."""
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq
from pathlib import Path
from collections import Counter

def write_csv(d,p):
    d.to_csv(p,index=False,sep=';',encoding='utf-8-sig',float_format='%.10g')

def features(p,cols,h):
    return p[cols].le(h).astype(int).to_numpy()

def weights(x,ids,mat,gamma):
    # Точная целочисленная сумма, удвоенная для коэффициентов с шагом 0,5.
    u=2*(mat@x.sum(0))
    for a,b in ['PT','PF','CL','FB']:
        j,k=ids.index(a),ids.index(b)
        u+=int(gamma*2)*np.dot(x[:,j],x[:,k])*mat[:,j]*mat[:,k]
    return u

def run(root):
    out=root/'results'
    def get(name,where=out):return pd.read_csv(where/(name+'.csv'),sep=';')
    mod=get('modules',root/'inputs')
    ids=mod.code.tolist()
    p=get('positions',root/'inputs')
    cand=get('portfolios').sort_values('choice').reset_index(drop=True)
    codes=cand.choice.to_numpy()
    mat=np.array([[int(j in c) for j in ids] for c in codes],dtype='int32')
    grid=get('cost_grid')
    costs=grid[ids].to_numpy('int32')
    grid.insert(0,'cost_id',np.arange(1,len(grid)+1))
    write_csv(grid,out/'cost_grid.csv')
    summary=[]; held=[]; choices=[]; baseline=[]
    budget=8
    for seg,title in [('studio','Студия'),('club','Клуб')]:
        mask=(p.segment==title).to_numpy()
        for h in (1500,3000,6000):
            x=features(p,mod.feature,h)
            for g in [0.,.5,1.,1.5]:
                score=weights(x[mask],ids,mat,g)
                den=2*int(mask.sum())
                # Разделы Hive позволяют убрать ненужные файлы до чтения колонок.
                folder=out/'scenarios'/('segment='+seg)/('h='+str(h))/('g2='+str(int(g*2)))
                folder.mkdir(parents=True,exist_ok=True)
                winners=[]; n_ok=0
                writer=None
                try:
                    for a in range(0,len(costs),512):
                        cc=costs[a:a+512]
                        spend=cc@mat.T
                        ok=spend<=budget
                        n_ok+=int(ok.sum())
                        # При равенстве оценки выигрывает меньшая стоимость, затем код.
                        rank=np.where(ok,score[None,:]*(budget+1)-spend,-1)
                        idx=rank.argmax(axis=1)
                        win=np.zeros_like(ok)
                        win[np.arange(len(cc)),idx]=True
                        winners.extend(codes[idx])
                        if seg=='studio' and h==3000 and g==1:
                            assert np.array_equal(codes[idx],grid.choice.to_numpy()[a:a+len(cc)])
                        tab=pa.table({
                            'cost_id':np.repeat(np.arange(a+1,a+1+len(cc),dtype='int32'),len(codes)),
                            'choice':np.tile(codes,len(cc)),
                            'cost':spend.ravel().astype('int16'),
                            'value':np.tile(score/den,len(cc)),
                            'feasible':ok.ravel(),
                            'selected':win.ravel()
                        })
                        if writer is None:writer=pq.ParquetWriter(folder/'part.parquet',tab.schema,compression='zstd')
                        writer.write_table(tab)
                finally:
                    if writer is not None:writer.close()
                for label,count in Counter(winners).most_common():
                    summary.append([seg,h,g,label,count,len(costs),n_ok,count/len(costs)])
                for ix,name in enumerate(ids):
                    choices.append([seg,h,g,name,sum(name in w for w in winners),len(winners)])
        x=features(p,mod.feature,3000)
        fixed=mat@mod.cost.to_numpy()
        def best(train):
            # Единая функция оценки для раздельной и объединённой выборки.
            s=weights(x[train],ids,mat,1.)
            return int(np.argmax(np.where(fixed<=budget,s*(budget+1)-fixed,-1)))
        folds=get('oof').set_index('site_id').loc[p.site_id,'fold'].to_numpy()
        for fold in range(1,6):
            test=(folds==fold)&mask
            train=folds!=fold
            assert test.any() and not set(p.city[train])&set(p.city[test])
            i,j=best(train),best(train&mask)
            v=weights(x[test],ids,mat,1.)/(2*test.sum())
            held.append([seg,fold,int(test.sum()),codes[i],codes[j],v[i],v[j],v[j]-v[i]])
        for kind in ('pooled','segment'):
            i=best(mask if kind=='segment' else np.ones(len(p),bool))
            v=weights(x[mask],ids,mat,1.)/(2*mask.sum())
            baseline.append([seg,kind,codes[i],fixed[i],v[i]])
    for name,rows,cols in [
        ('scenario_summary',summary,'segment h gamma choice wins scenarios feasible_rows share'),
        ('module_stability',choices,'segment h gamma module included scenarios'),
        ('held_out',held,'segment fold n pooled segment_choice value_pool value_segment delta'),
        ('benchmark',baseline,'segment rule choice spent value')]:
        write_csv(pd.DataFrame(rows,columns=cols.split()),out/(name+'.csv'))
    verify(out)

def verify(out):
    d=ds.dataset(out/'scenarios',format='parquet',partitioning='hive')
    assert d.count_rows()==2*3*4*4374*80
    f=(ds.field('segment')=='studio')&(ds.field('h')==3000)&(ds.field('g2')==2)
    assert len(list(d.get_fragments(filter=f)))==1
    assert d.count_rows(filter=f)==349920
    counts=Counter()
    for b in d.to_batches(columns=['choice'],filter=f&ds.field('selected'),batch_size=32768):
        counts.update(b.column(0).to_pylist())
    assert sum(counts.values())==4374 and counts['PTCL']==1845
    print('Расчётные строки:',d.count_rows(),'Студии, h=3000, вес 1:',counts.most_common(4))
if __name__=='__main__': run(Path(__file__).resolve().parent)
