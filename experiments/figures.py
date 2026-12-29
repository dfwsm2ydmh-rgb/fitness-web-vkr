"""Рисунки с результатами в главе 3. Архив по желанию для пересчёта рисунка 12."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from experiments.decision import economics,interval
from Raschet_3_1 import rows, STUDIO, CLUB, page_flags

BLUE="#174A64"
RUST="#A44420"
GREEN="#207066"
DARK="#18323E"
plt.rcParams.update({"font.size":11.5,"text.color":DARK,"axes.labelcolor":DARK,
                     "xtick.color":DARK,"ytick.color":DARK,"axes.spines.top":False,
                     "axes.spines.right":False,"axes.spines.left":False,"axes.spines.bottom":False})


def nice(v,_=None):
    return f"{v:g}".replace(".",",").replace("-","−")


def chart(w,h):
    fig,ax=plt.subplots(figsize=(w,h),layout="constrained")
    ax.xaxis.set_major_formatter(FuncFormatter(nice))
    ax.set_axisbelow(True)
    ax.grid(axis="x",color="#d9e2e3",linewidth=.8)
    ax.tick_params(length=0,pad=6)
    return fig,ax


def save(fig,path):
    fig.savefig(path,dpi=250,pad_inches=.04)
    plt.close(fig)


def draw(out,archive=None):
    out.mkdir(exist_ok=True,parents=True)
    if archive:
        fig,ax=chart(8,2.85)
        data=rows(archive,"inputs/positions.csv")
        for y,h in enumerate((6000,3000,1500)):
            def mean(group):
                x=[page_flags(v,{"P":"price","T":"trial","F":"tariff"},h)
                   for v in data if v["segment"]==group]
                return sum((v["T"]-v["F"])*(1+v["P"]) for v in x)/len(x)
            s,c=mean(STUDIO),mean(CLUB)
            threshold=-100*c/(s-c)
            ax.barh(y,threshold,color=BLUE,height=.41,label="PCLF   Тарифы" if y==0 else None)
            ax.barh(y,100-threshold,left=threshold,color=RUST,height=.41,
                    label="PTCL   Первый визит" if y==0 else None)
            ax.text(threshold,y+.27,f"{threshold:.2f} %".replace(".",","),ha="center",weight="bold")
        ax.set(yticks=[0,1,2],yticklabels=["6 000 зн.","3 000 зн.","1 500 зн."],ylim=(-.4,2.73),
               xlim=(0,100),xlabel="Вес наблюдений по студиям в критерии, %")
        ax.legend(ncol=2,frameon=False,bbox_to_anchor=(.5,1.2),loc="upper center")
        save(fig,out/"fig12.png")
    fig,ax=chart(8.2,2.7)
    for y,a,b in [(1,4,4.8),(0,4,5)]:
        ax.plot([a,b],[y+.16]*2,color=RUST,linewidth=2)
        ax.scatter([a,b],[y+.16]*2,color=RUST,s=45)
        ax.scatter([3.8 if y else 4],[y-.16],color=GREEN,s=55)
        ax.text(b+.06,y+.16,nice(b)+" %",va="center",color=RUST,weight="bold")
        ax.text((3.8 if y else 4)+.06,y-.16,nice(3.8 if y else 4)+" %",va="center",color=GREEN,weight="bold")
    ax.axvline(4,color=BLUE,linestyle="--",linewidth=1.3)
    ax.set(xlim=(3.4,5.42),ylim=(-.55,1.57),yticks=[0,1],yticklabels=["Через секунду","Первый срез"],
           xlabel="Доля в группе Б, %. В группе А на обоих срезах 4 %")
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([],[],color=RUST,marker="o",label="По строкам журнала"),
                       Line2D([],[],color=GREEN,marker="o",ls="",label="По участникам")],
              ncol=2,frameon=False,loc="lower center",bbox_to_anchor=(.45,1.0))
    save(fig,out/"fig14.png")
    fig,ax=chart(8,2.6)
    for y,k,c in [(1,250,BLUE),(0,300,GREEN)]:
        low,high=[i*100 for i in interval(k,5000,200,5000)]
        center=(k-200)/50
        ax.errorbar(center,y,xerr=[[center-low],[high-center]],fmt="o",capsize=6,color=c,
                    markersize=8,linewidth=2.5)
        for v in (low,high):
            ax.text(v,y+.21,f"{v:.2f}".replace(".",","),ha="center",weight="bold",color=c)
    ax.axvline(.75,color=RUST,linestyle="--",lw=1.6)
    ax.text(.75,-.44,"0,75",color=RUST,ha="center",weight="bold")
    ax.set(xticks=[0,1,1.5,2,2.5,3],xlim=(-.1,3.2),ylim=(-.55,1.65),
           yticks=[0,1],yticklabels=["300 и 200","250 и 200"],
           xlabel="Разность конверсий и 95%-й доверительный интервал, п. п.")
    save(fig,out/"fig15.png")
    fig,ax=chart(8.3,3.55)
    for cap,c,label in [(36,BLUE,"36 дополнительных мест"),(16,RUST,"16 дополнительных мест")]:
        x=[i/100 for i in range(201)]
        ax.plot(x,[economics(v,free=cap)[4]/1000 for v in x],color=c,lw=2.7,label=label)
    ax.axhline(0,color=DARK,lw=1)
    ax.scatter([.740526873,1.2],[0,economics(1.2)[4]/1000],color=BLUE)
    ax.text(.73,-38,"0,74",color=BLUE,weight="bold",ha="center")
    ax.text(1.24,78,"Предел 1,2 п. п.",color=BLUE,weight="bold")
    ax.set(xlim=(0,2.02),ylim=(-210,150),ylabel="NPV, тыс. руб.",xlabel="Прирост спроса на запись, п. п.")
    ax.set_xticks([0,.25,.5,.75,1,1.25,1.5,1.75,2])
    ax.legend(frameon=False,ncol=2,loc="lower center",bbox_to_anchor=(.5,.98))
    save(fig,out/"fig16.png")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--archive",type=Path)
    args=p.parse_args()
    draw(args.output,args.archive)
