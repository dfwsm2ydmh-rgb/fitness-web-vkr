"""Локальный отчёт. В HTML попадают только агрегаты по вариантам эксперимента."""
import argparse
import os
import sqlite3
import tempfile
import time
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from string import Template
from collections import defaultdict

from experiments import flow

ROOT=Path(__file__).resolve().parent


def number(k):
    return f"{k:,}".replace(","," ")


def pct(k, n):
    return f"{100*k/n:.2f}".replace(".",",")+" %" if n else "—"


def difference(values):
    if len(values)!=2 or not all(row["n"] for row in values):
        return ""
    a,b=values
    def points(key):
        delta=100*(b[key]/b["n"]-a[key]/a["n"])
        return f"{delta:+.2f}".replace(".",",").replace("+0,00","0,00").replace("-0,00","0,00")
    return (f'<div class="diff"><strong>Разность {escape(b["variant"])} − {escape(a["variant"])}</strong>'
            f'<span>По сообщениям <b>{points("raw")} п. п.</b></span>'
            f'<span>По участникам <b>{points("converted")} п. п.</b></span></div>')


def calculate(db, as_of):
    """Выполняется в копии базы. Интервал наблюдения полуоткрытый."""
    db.row_factory=sqlite3.Row
    db.execute("INSERT OR REPLACE INTO cutoff VALUES(1,?)",(as_of,))
    query="""
    WITH allocated AS (
     SELECT experiment,variant,count(*) issued
     FROM exposure WHERE t0<=? GROUP BY experiment,variant
    ), raw AS (
     SELECT x.experiment,x.variant,count(*) hits,count(DISTINCT e.visitor) visitors
     FROM exposure x JOIN event_log e USING(experiment,visitor)
     WHERE x.t0+604800<=? AND e.kind='confirmed' AND e.received_at<=?
     AND e.event_at>=x.t0 AND e.event_at<x.t0+604800
     GROUP BY x.experiment,x.variant
    )
    SELECT experiment,variant,issued,coalesce(participants,0) n,
           coalesce(hits,0) raw,coalesce(converted,0) converted,coalesce(visitors,0) visitors,
           coalesce(with_cancel,0) cancelled,coalesce(with_visit,0) attended
    FROM allocated LEFT JOIN conversion_7d USING(experiment,variant)
                   LEFT JOIN raw USING(experiment,variant)
    ORDER BY experiment,CASE WHEN variant='F' THEN 0 ELSE 1 END,variant
    """
    groups=defaultdict(list)
    for row in db.execute(query,(as_of,as_of,as_of)):
        if row["visitors"]!=row["converted"]:
            raise ValueError("Различие между прямым подсчётом и витриной")
        groups[row["experiment"]].append(dict(row))
    return groups


def render_group(name, rows):
    label={"qa":"Контрольный поток", "layout":"Компоновка карточки", "content":"Содержание карточки"}.get(name,name)
    group=[f"<h2>{escape(label)}</h2>"]
    n=sum(r["n"] for r in rows)
    total=sum(r["issued"] for r in rows)
    raw=sum(r["raw"] for r in rows)
    people=sum(r["converted"] for r in rows)
    stats=[("Учтено участников",number(n)),("Подтвердили запись",number(people)),
           ("Общая конверсия",pct(people,n)),("Повторные сообщения",number(raw-people))]
    group.append('<div class="cards">'+''.join(f'<div>{label}<strong>{v}</strong></div>' for label,v in stats)+'</div>')
    group.append('<div class="wrap"><table><thead><tr><th>Вариант</th><th>Участники</th><th>Сообщения</th>'
                 '<th>Записались</th><th>Конверсия</th><th>Отменили</th><th>Пришли</th></tr></thead><tbody>')
    for r in rows:
        nums=[number(r[key]) for key in ("n","raw","converted")]+[pct(r["converted"],r["n"])]+[
                number(r[key]) for key in ("cancelled","attended")]
        group.append(f'<tr><th>{escape(r["variant"])}</th>'+''.join(f'<td>{v}</td>' for v in nums)+'</tr>')
    group.append('</tbody></table></div>'+difference(rows))
    if n!=total:
        group.append(f'<p>Участников с незавершённым периодом наблюдения — {number(total-n)}. Их данные пока исключены.</p>')
    return "".join(group)


def render_page(snapshots, demo):
    nav=[]
    elements=[]
    for i,(label,groups) in enumerate(snapshots):
        sections="".join(render_group(k,rows) for k,rows in groups.items())
        nav.append(f'<button data-id="{i}">{escape(label)}</button>')
        elements.append('<section>'+ (sections or '<p>Сначала откройте расписание в браузере.</p>')+'</section>')
    template=Template((ROOT/"dashboard.html").read_text("utf8"))
    return template.substitute(mode="УЧЕБНЫЙ ПРИМЕР" if demo else "ЛОКАЛЬНЫЙ ОТЧЁТ",
        nav=''.join(nav),body=''.join(elements),
        note=("В проверочном потоке у 500 подтверждений есть копии. Ещё 100 подтверждений группы B поступают после первого среза."
              if demo else "Повторным сигналом может быть как копия события, так и запись на другое занятие. Для уточнения причины нужен журнал бронирований."))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path,help="Новый файл .html")
    parser.add_argument("--demo",action="store_true",help="Обработать искусственный журнал раздела 3.3")
    args=parser.parse_args()
    if args.output.suffix.lower()!=".html" or args.output.exists():
        parser.error("Укажите новое имя файла с расширением .html")
    path=Path(os.environ.get("STUDIO_DB",ROOT/"studio.sqlite3"))
    with tempfile.TemporaryDirectory() as tmp:
        db=sqlite3.connect(Path(tmp)/"snapshot.db")
        try:
            if args.demo:
                flow.test(db)
                snapshots=[("Первый срез",calculate(db,flow.END)),
                           ("Через секунду",calculate(db,flow.END+1))]
                assert snapshots[0][1]["qa"][1]["converted"]==1900
                assert snapshots[1][1]["qa"][1]["converted"]==2000
            else:
                if not path.is_file():
                    parser.error("Сначала запустите локальный сайт или укажите STUDIO_DB")
                source=sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
                try:
                    source.backup(db)
                finally:
                    source.close()
                now=int(time.time())
                snapshots=[(datetime.fromtimestamp(now,timezone.utc).strftime("%d.%m.%Y %H:%M:%S UTC"),calculate(db,now))]
            html=render_page(snapshots,args.demo)
        finally:
            db.close()
    with args.output.open("x",encoding="utf8") as output:
        output.write(html)
    print("Отчёт",args.output)


if __name__=="__main__":
    main()
