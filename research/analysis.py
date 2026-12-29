"""Построение основной витрины и пересчёт статистик. Запуск через python run.py."""
from pathlib import Path
import json,itertools
import pandas as pd
import numpy as np
from scipy.special import expit
from scipy.stats import rankdata
root=Path(__file__).resolve().parent
src,dst=root/'inputs',root/'results'
dst.mkdir(exist_ok=True)
def read(k):
    return pd.read_csv(src/(k+'.csv'),sep=';',dtype={'inn':str})
def write(d,k):
    d.to_csv(dst/(k+'.csv'),index=False,sep=';',encoding='utf-8-sig',float_format='%.10g')
def key(t,*fields):
    assert t[list(fields)].notna().all().all() and not t.duplicated(list(fields)).any()
p,f,l,t,e=map(read,['positions','reports','legal','crux','evidence'])
F=list(json.loads((src/'patterns.json').read_text('utf-8')))
key(p,'site_id'); key(p,'domain'); key(f,'inn','year'); key(l,'site_id');key(l,'inn')
key(t,'site_id','device');key(e,'site_id','code')
assert set(l.site_id)<=set(p.site_id) and set(f.inn)==set(l.inn)
assert set(t.site_id)<=set(p.site_id)
assert (f.revenue-f.cost-f.gross).dropna().eq(0).all()
assert set(f.year)==set(range(2021,2026)) and f.inn.str.fullmatch('[0-9]{10}').all()
assert len(e)==p[F].count().sum()
for j in F:
    assert p.set_index('site_id')[j].dropna().to_dict()==e[e.code==j].set_index('site_id').end.to_dict()
    assert (p[j].le(p.text_n)|p[j].isna()).all()


# Позиции первых совпадений позволяют пересчитать все три длины на одном срезе.
def binary(h):
    b=p[F].le(h).astype(int)
    b['n_core']=b[F[:4]].sum(axis=1)
    b['score']=b.n_core/4
    b['all4']=b.n_core.eq(4).astype(int)
    b['sr']=b.schedule*b.signup
    b['pt']=b.price*b.trial
    b['alternative']=b[['signup','buy','callback']].max(axis=1)
    return b
a=pd.concat([p.drop(columns=F),binary(3000)],axis=1)
w=[]
for h in (1500,3000,6000):
    b=binary(h)
    for name,mask in [('Все',a.site_id.notna()),('Студия',a.segment.eq('Студия')),('Клуб',a.segment.eq('Клуб')),('Корень',a.page.eq('Корень')),('От 3000',p.text_n>=3000)]:
        z=b[mask]
        w.append(dict(h=h,group=name,n=len(z),**z.drop(columns=['score']).sum().to_dict(),score=z.score.mean()))
write(pd.DataFrame(w),'windows')
f=f.sort_values(['inn','year'])
prev=f.groupby('inn').shift()
adj=prev.year.eq(f.year-1)
def div(x,y):return x/y.where(y>0)
f['growth']=div(f.revenue,prev.revenue.where(adj))-1
f['profit_delta']=(f.net_income-prev.net_income).where(adj)
f['profit_growth']=div(f.net_income,prev.net_income.where(adj))-1
f['margin']=div(f.net_income,f.revenue)
f['ros']=div(f.operating,f.revenue)
f['comm_share']=div(f.selling,f.revenue)
f['roa']=div(f.net_income,(f.assets+prev.assets.where(adj))/2)
write(f,'panel')
balanced=f[f.groupby('inn').year.transform('count')==5]
stats=[]
for yr,z in f.groupby('year'):
    stats.append([yr,len(z),z.revenue.median(),z.revenue.mean(),z.net_income.median(),z.margin.median(),sum(z.net_income<0),z.growth.count(),z.growth.dropna().median() if z.growth.count() else np.nan,balanced[balanced.year==yr].revenue.median()])
write(pd.DataFrame(stats,columns=['year','n','rev_med','rev_mean','profit_med','margin_med','losses','adjacent','growth_med','balanced_med']),'annual')
t['good']=((t.lcp_s<=2.5)&(t.inp_ms<=200)&(t.cls<=.1)).astype(int)
write(t,'technical')
x=a.merge(f[f.year==2025].drop(columns=['year','source']),on='site_id',how='left',validate='1:1')
for tag,dev in [('mob_','Mobile'),('pc_','Desktop')]:
    b=t[t.device==dev].set_index('site_id')[['lcp_s','inp_ms','cls','good']].add_prefix(tag)
    x=x.join(b,on='site_id',validate='1:1')
for col,v in [('fin','inn'),('mobile','mob_lcp_s'),('desktop','pc_lcp_s')]:
    x[col+'_available']=x[v].notna().astype(int)
assert x.shape==(270,60)
write(x,'target')
corr=[]
def ranks(s):
    u=rankdata(s);u-=u.mean()
    return u/np.linalg.norm(u)
for col in ['revenue','margin','growth']:
    for name,b in [('Все',x),('Клуб',x[x.segment=='Клуб']),('Без двух крупнейших',x[~x.site_id.isin(x.nlargest(2,'revenue').site_id)])]:
        d=b[['score',col]].dropna()
        u,v=map(ranks,[d.score,d[col]])
        rho=u@v
        rng=np.random.default_rng(20261227)
        null=rng.permuted(np.broadcast_to(v,(9999,len(v))),axis=1)@u
        corr.append([name,col,len(v),rho,(1+(abs(null)>=abs(rho)-1e-12).sum())/10000])
write(pd.DataFrame(corr,columns=['group','var','n','rho','p']),'correlations')

# Групповая проверка по городам, без производных целевой переменной.
Z=a.assign(studio=a.segment.eq('Студия').astype(int),home=a.page.eq('Корень').astype(int))
Y=a.signup.to_numpy(float)
cnt=a.city.value_counts().to_dict()
fold=np.zeros(len(a),int);sizes=np.zeros(5,int)
for city in sorted(cnt,key=lambda g:(-cnt[g],g)):
    k=sizes.argmin();sizes[k]+=cnt[city];fold[a.city==city]=k+1
def fit(X,y,lam):
    beta=np.zeros(X.shape[1])
    R=np.diag([0.]+[lam]*(len(beta)-1))
    for _ in range(100):
        pr=expit(X@beta)
        H=X.T@((pr*(1-pr))[:,None]*X)+R
        step=np.linalg.solve(H,X.T@(pr-y)+R@beta)
        beta-=step
        if abs(step).max()<1e-9:return beta
    raise ValueError('Нет сходимости')
def auc(y,p):
    r=rankdata(p);n=y.sum()
    return (r[y==1].sum()-n*(n+1)/2)/(n*(len(y)-n))
features=['studio','home','schedule','price','trial','tariff','coach','buy','account','callback','contacts']
oof=a[['site_id','city','signup']].assign(fold=fold)
scores=[];coef=[]
for label,feats in [('M0',[]),('M1',features[:2]),('M2',features)]:
    X=np.column_stack((np.ones(len(a)),Z[feats].to_numpy(float)))
    for lam in ([.1,1.,10.] if label=='M2' else [1.]):
        pred=np.zeros(len(a));areas=[]
        for k in range(1,6):
            test=fold==k
            assert not set(a.loc[test,'city'])&set(a.loc[~test,'city'])
            pred[test]=expit(X[test]@fit(X[~test],Y[~test],lam))
            areas.append(auc(Y[test],pred[test]))
        if lam==1:
            oof[label]=pred
            for nm,b in zip(['intercept']+feats,fit(X,Y,lam)):
                coef.append([label,nm,b,np.exp(b)])
        scores.append([label,lam,((Y-pred)**2).mean(),np.mean(areas),min(areas),max(areas),*areas])
write(oof,'oof')
write(pd.DataFrame(coef,columns=['model','feature','beta','odds_ratio']),'coefficients')
write(pd.DataFrame(scores,columns='model penalty brier auc low high fold1 fold2 fold3 fold4 fold5'.split()),'scores')

# Перебор модулей с фильтрацией зависимостей и единым правилом разрешения ничьих.
m=read('modules');ids=m.code.tolist();cost=m.cost.to_numpy()
choices=[]
for flags in itertools.product((0,1),repeat=len(ids)):
    pick={name for name,on in zip(ids,flags) if on}
    if 'T' in pick and not 'P' in pick:continue
    if 'B' in pick and not {'P','F'}<=pick:continue
    if 'A' in pick and 'B' not in pick:continue
    choices.append(flags)
mat=np.array(choices)
codes=[''.join(j for j,v in zip(ids,row) if v) or '-' for row in mat]
def values(z,gamma=1):
    v=z[m.feature].to_numpy()
    w=mat@v.mean(axis=0)
    for pair in ('PT','PF','CL','FB'):
        j,k=map(ids.index,pair)
        w+=gamma*(v[:,j]*v[:,k]).mean()*mat[:,j]*mat[:,k]
    return w
def top(w,c,H):
    spend=mat@c
    return sorted(np.where(spend<=H)[0],key=lambda j:(-round(w[j],10),spend[j],codes[j]))
sets={'Студии':a[a.segment=='Студия'],'Клубы':a[a.segment=='Клуб'],'Все':a}
vals={k:values(v) for k,v in sets.items()}
for g in [0,.5,1.5]:vals['Вес '+str(g)]=values(sets['Студии'],g)
port=pd.DataFrame(dict(choice=codes,cost=mat@cost,**vals))
write(port,'portfolios')
opt=[]
for group,u in vals.items():
    for H in range(sum(cost)+1):
        pool=top(u,cost,H);j=pool[0]
        opt.append([group,H,len(pool),codes[j],mat[j]@cost,u[j]])
write(pd.DataFrame(opt,columns=['scenario','budget','feasible','choice','spent','value']),'optima')
rg=port.loc[port.cost<=8,['choice','cost','Студии','Клубы']].copy()
for group in ['Студии','Клубы']:rg['loss_'+group]=rg[group].max()-rg[group]
rg['max_loss']=rg[['loss_Студии','loss_Клубы']].max(axis=1)
write(rg.sort_values(['max_loss','cost','choice']),'regret')
s=[]
for h in (1500,3000,6000):
    for city in ['Все']+sorted(sets['Студии'].city.unique()):
        z=binary(h)[a.segment.eq('Студия')&a.city.ne(city)]
        u=values(z)
        j,k=top(u,cost,8)[:2]
        s.append([h,city,len(z),codes[j],u[j],codes[k],u[j]-u[k]])
write(pd.DataFrame(s,columns=['h','excluded','n','choice','value','next','gap']),'stability')
grid=[]
w=vals['Студии'];base=top(w,cost,8)[0]
for row in itertools.product(*[range(max(1,c-1),c+2) for c in cost]):
    c=np.array(row);j=top(w,c,8)[0]
    grid.append([*row,codes[j],mat[j]@c,w[j],int(mat[base]@c<=8)])
write(pd.DataFrame(grid,columns=ids+['choice','spent','value','base_feasible']),'cost_grid')
