"""Воспроизведение плана испытания и сценариев окупаемости. Все суммы условны."""
from math import ceil, sqrt, hypot
from statistics import NormalDist

Z=NormalDist().inv_cdf(.975)
POWER=NormalDist().inv_cdf(.8)


def wilson(k,n):
    p=k/n
    f=1+Z*Z/n
    center=(p+Z*Z/(2*n))/f
    half=Z*sqrt(p*(1-p)/n+Z*Z/(4*n*n))/f
    return center-half, center+half


def interval(k1,n1,k0,n0):
    """Интервал Ньюкомба без поправки на непрерывность. Сначала опытная группа."""
    p1,p0=k1/n1,k0/n0
    l1,u1=wilson(k1,n1)
    l0,u0=wilson(k0,n0)
    return (p1-p0-hypot(p1-l1,u0-p0),p1-p0+hypot(u1-p1,p0-l0))


def trials(p0,p1):
    mean=(p0+p1)/2
    return ceil(((Z*sqrt(2*mean*(1-mean))+POWER*sqrt(p0*(1-p0)+p1*(1-p1)))/(p1-p0))**2)


def pv(periods=12,rate=.01):
    return sum((1+rate)**(-t) for t in range(1,periods+1))


def economics(lift=1,free=36,traffic=3000,come=.75,upsell=.25,run=6000,
              investment=120000,months=12,rate=.01,delay=0):
    """lift в процентных пунктах. Сопоставление с базой при одинаковой явке."""
    orders=min(free,traffic*lift/100)
    visits=orders*come
    unit=400+upsell*2400
    cash=unit*visits-run
    factor=pv(months,rate)/(1+rate)**delay
    return orders,visits,visits*upsell,cash,cash*factor-investment


def main():
    for q in (.045,.05,.055,.06):
        n=trials(.04,q)
        print("План",q,n,2*n,ceil(2*n/100)+7)
    for args in [(2000,50000,2000,50000),(1900,50000,2000,50000),
                 (250,5000,200,5000),(300,5000,200,5000)]:
        print("Интервал",args,[round(100*t,4) for t in interval(*args)])
    for lift in (-.5,0,.5,.75,1,1.2,1.5,2):
        print("Сценарий",lift,[round(t,4) for t in economics(lift)])
    for params in (dict(free=16),dict(traffic=1800),dict(upsell=.15),
                   dict(come=.6),dict(rate=.02),dict(investment=150000),
                   dict(months=9,delay=3),dict(months=7,delay=5)):
        print("Изменение",params,economics(**params))
    value=6000+120000/pv()
    print("Коэффициент дисконтирования",pv(),"Граница",value,value/750,value/750/30)
    visit_min=value/(30*.75)
    share_min=(visit_min-400)/2400
    print("Вклад на визит и минимальная доля покупателей, %",visit_min,100*share_min)
    print("Ошибка NPV при ложном приросте на 1 п. п.",economics(1)[4]-economics(0)[4])
    assert abs(economics(1,upsell=share_min)[4])<1e-6
    assert sum((10,18,24,16,12))*1500==120000
    print("Простой срок",120000/16500,"Дисконтированный",next(t for t in range(1,13) if pv(t)*16500>=120000))
    print("Снижение явки", (150*.60-120*.75)*1000-6000)
    assert economics(1.2)==economics(2)
    assert economics(.75)[4]>0>economics(.5)[4]
    assert trials(.04,.05)==trials(.05,.04)
    lo,hi=interval(2000,50000,2000,50000)
    assert lo<0<hi and abs(hi+lo)<1e-10


if __name__=="__main__":
    main()
