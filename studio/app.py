"""Локальный исследовательский прототип. Запуск из корня: python studio/app.py"""
import os
import secrets
from secrets import choice as pick
import sqlite3
import sys
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

import django
from django.conf import settings

DIR = Path(__file__).resolve().parent
DB = Path(os.environ.get("STUDIO_DB", DIR / "studio.sqlite3"))
EXPERIMENT = os.environ.get("STUDIO_TEST", "layout")
if EXPERIMENT not in ("layout", "content"):
    raise ValueError("STUDIO_TEST должен быть layout или content")
settings.configure(
    SECRET_KEY=os.environ.get("STUDIO_SECRET") or secrets.token_urlsafe(48),
    ROOT_URLCONF=__name__, ALLOWED_HOSTS=["localhost", "127.0.0.1", "testserver"],
    MIDDLEWARE=["django.middleware.csrf.CsrfViewMiddleware"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": DB,
                            "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 12}}},
    TEMPLATES=[{"BACKEND":"django.template.backends.django.DjangoTemplates","DIRS":[DIR]}],
    LANGUAGE_CODE="ru", USE_TZ=True, TIME_ZONE="Europe/Moscow",
)
django.setup()
from django import forms
from django.core.management import execute_from_command_line
from django.db import connection, transaction
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import path
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST


def prepare():
    """Новая база получает две недели условного расписания. Действующие записи не удаляются."""
    with sqlite3.connect(DB) as db:
        db.execute("PRAGMA foreign_keys=ON")
        for script in (DIR.parent/"research"/"trial.sql", DIR/"schema.sql"):
            db.executescript(script.read_text(encoding="utf8"))
        first = date.today() + timedelta(days=1)
        for i in range(14):
            day = (first + timedelta(days=i)).isoformat()
            for n, (start, title, coach, room, address, cap, price) in enumerate([
                ("09:00","Пилатес","Анна Левина","Зал 1","Садовая, 12", 4, 700),
                ("12:30","Мягкая растяжка","Мария Соколова","Зал 2","Садовая, 12", 2, 700),
                ("18:00","Пилатес","Вера Орлова","Зал 3","Лесная, 7", 1, 1100),
                ("20:00","Здоровая спина","Мария Соколова","Зал 2","Садовая, 12", 6, 1100),
                ("19:00","Пилатес","Вера Орлова","Зал 3","Лесная, 7",0,1100),
                ("19:15","Пилатес","Ирина Миронова","Зал 4","Мира, 9",3,1100),
                ("20:15","Пилатес","Вера Орлова","Зал 3","Лесная, 7",2,1100)
            ], 1):
                key = int(day.replace("-", "")) * 10 + n
                db.execute("INSERT OR IGNORE INTO lesson VALUES(?,?,?,?,?,?,?,?,1)",
                           (key,day,start,title,coach,room,address,cap))
                terms = ("Первое занятие до 14:00. Одно посещение." if price == 700
                         else "Вечернее занятие без скидки. Одно посещение.")
                db.execute("INSERT OR IGNORE INTO offer VALUES(?,1,?,?)", (key,price,terms))


def query(sql, *params):
    with connection.cursor() as c:
        c.execute(sql, params)
        if c.description:
            keys = [col[0] for col in c.description]
            return [dict(zip(keys, row)) for row in c.fetchall()]


def one(sql, *params):
    values = query(sql, *params)
    return values[0] if values else None


LESSON = """SELECT l.*,o.price,o.terms, l.capacity-(SELECT COUNT(*) FROM booking b
 WHERE b.lesson_id=l.id AND b.state!='cancelled') AS free
 FROM lesson l JOIN offer o ON o.lesson_id=l.id AND o.version=l.version """


def log(visitor, kind, booking=None, experiment=None, event_id=None):
    experiment=experiment or EXPERIMENT
    now = int(time.time())
    query("INSERT OR IGNORE INTO event_log VALUES(%s,%s,%s,%s,%s,%s,%s)",
          event_id or uuid.uuid4().hex,experiment,visitor,kind,now,now,booking)


@transaction.atomic
def assign(visitor, channel, free, branch="studio"):
    old = one("SELECT * FROM exposure WHERE visitor=%s AND experiment=%s", visitor, EXPERIMENT)
    if old:
        return old["variant"]
    variant = pick("AB" if EXPERIMENT == "layout" else "TF")
    query("INSERT INTO exposure VALUES(%s,%s,%s,%s,%s,%s,%s)",
          EXPERIMENT,visitor,variant,int(time.time()),channel,branch,free)
    return variant


@transaction.atomic
def reserve(visitor, lesson, version, request_id, via=None):
    # Сначала ищем результат запроса. Повтор после потери ответа не занимает новое место.
    prev = one("SELECT * FROM receipt WHERE visitor=%s AND request_id=%s",visitor,request_id)
    if prev:
        if prev["lesson_id"] != lesson or prev["version"] != version:
            return "conflict", None
        return "replay", prev["booking_id"]
    current = one(LESSON+"WHERE l.id=%s AND l.day>%s", lesson, date.today().isoformat())
    if not current or version != current["version"]:
        return "stale", None
    active = one("SELECT id FROM booking WHERE visitor=%s AND lesson_id=%s AND state!='cancelled'",
                 visitor,lesson)
    if active:
        bid = active["id"]
    elif current["free"] < 1:
        log(visitor, "full")
        return "full", None
    else:
        query("INSERT INTO booking(visitor,experiment,lesson_id,version,state) VALUES(%s,%s,%s,%s,'confirmed')",
              visitor,EXPERIMENT,lesson,version)
        bid = one("SELECT last_insert_rowid() AS id")["id"]
        log(visitor,"confirmed",bid)
        if via:
            query("""UPDATE alternative SET booking_id=%s WHERE visit_id=%s AND visitor=%s
                     AND destination=%s AND picked_at IS NOT NULL AND booking_id IS NULL""",
                     bid,via,visitor,lesson)
    query("INSERT INTO receipt VALUES(%s,%s,%s,%s,%s)",visitor,request_id,lesson,version,bid)
    return ("existing" if active else "created"),bid


@transaction.atomic
def transition(bid, state, owner=None):
    if state not in ("attended","cancelled"):
        return False
    row = one("SELECT * FROM booking WHERE id=%s",bid)
    if not row or (owner is not None and owner!=row["visitor"]) or row["state"]!="confirmed":
        return False
    query("UPDATE booking SET state=%s WHERE id=%s",state,bid)
    log(row["visitor"],state,bid,row["experiment"])
    return True


@transaction.atomic
def update_price(lesson, price):
    prev = one(LESSON+"WHERE l.id=%s",lesson)
    if not prev or price < 0:
        raise ValueError("Проверьте код сеанса и цену")
    version=prev['version']+1
    query("INSERT INTO offer VALUES(%s,%s,%s,%s)",lesson,version,price,prev["terms"])
    query("UPDATE lesson SET version=%s WHERE id=%s",version,lesson)


def visitor_id(request):
    return request.get_signed_cookie("studio", default="", salt="studio-v1")


def route(lesson):
    return "/?lesson="+str(lesson)


def date_label(day):
    d=date.fromisoformat(day)
    return ["Пн","Вт","Ср","Чт","Пт","Сб","Вс"][d.weekday()]+" "+d.strftime("%d.%m")


@never_cache
@require_GET
def schedule(request):
    visitor=visitor_id(request) or uuid.uuid4().hex
    days=query("SELECT DISTINCT day FROM lesson WHERE day>%s ORDER BY day LIMIT 14",date.today().isoformat())
    if not days:
        return HttpResponse("Обновите расписание запуском программы.",status=503)
    key=request.GET.get("lesson","")
    chosen=one("SELECT day FROM lesson WHERE id=%s",key) if key.isdigit() and len(key)<12 else None
    week=[r["day"] for r in days]
    day=chosen["day"] if chosen else request.GET.get("day")
    if day not in week:
        day=week[0]
    lessons=query(LESSON+"WHERE l.day=%s ORDER BY l.start",day)
    item=next((m for m in lessons if str(m['id'])==key),lessons[0])
    channel=request.GET.get("utm_source","direct")
    variant=assign(visitor,channel if channel in ("search","social","direct","partner") else "other",item["free"],item["address"])
    bookings=query("""SELECT b.id,b.lesson_id,b.version,b.state,l.title,l.day,l.start,o.price
      FROM booking b JOIN lesson l ON b.lesson_id=l.id
      JOIN offer o ON b.lesson_id=o.lesson_id AND b.version=o.version
      WHERE b.visitor=%s AND b.state='confirmed' ORDER BY b.id DESC""",visitor)
    notes={"full":"Место занято. Проверьте ближайшие занятия.",
           "stale":"Условия изменились. Проверьте цену и подтвердите выбор заново.",
           "conflict":"Запрос уже использован. Проверьте данные.",
           "cancelled":"Запись отменена. Место снова доступно.",
           "lead":"Интерес отмечен. Данные для связи не собираются, место свободно.",
           "ok":"Запись подтверждена.","replay":"Запрос уже обработан. Проверьте свои записи.",
           "existing":"Вы уже записаны на это занятие."}
    ctx=dict(item=item,lessons=lessons,day=day,days=[(d,date_label(d))for d in week[:7]],
             day_label=date_label(day),bookings=bookings,variant=variant,
             booked=any(b['lesson_id']==item['id'] for b in bookings),
             request_id=uuid.uuid4().hex, note=notes.get(request.GET.get("message")),
             experiment=EXPERIMENT)
    via=request.GET.get("via","")[:32]
    if via and one("SELECT visit_id FROM alternative WHERE visit_id=%s AND visitor=%s AND destination=%s",via,visitor,item["id"]):
        query("UPDATE alternative SET picked_at=coalesce(picked_at,%s) WHERE visit_id=%s AND visitor=%s",int(time.time()),via,visitor)
        ctx["via"]=via
    if not item["free"] and not ctx["booked"]:
        ctx["alternatives"]=alternatives(item,visitor)
    part=request.headers.get("X-Schedule")=="1"
    response=render(request,"panel.html" if part else "index.html",ctx)
    response.set_signed_cookie("studio",visitor,salt="studio-v1",httponly=True,samesite="Lax")
    return response


class Choice(forms.Form):
    lesson=forms.IntegerField(min_value=1,max_value=9999999999)
    version=forms.IntegerField(min_value=1,max_value=999999)
    request_id=forms.UUIDField()


@require_POST
def action(request):
    visitor=visitor_id(request)
    f=Choice(request.POST)
    if not visitor or not f.is_valid() or not one(
            "SELECT t0 FROM exposure WHERE visitor=%s AND experiment=%s",visitor,EXPERIMENT):
        return HttpResponse("Обновите расписание и повторите выбор.",status=400)
    values=f.cleaned_data
    lid=values["lesson"]
    key=values["request_id"].hex
    op=request.POST.get("op","")
    if op=="book":
        status,bid=reserve(visitor,lid,values["version"],key,request.POST.get("via","")[:32])
        msg="ok" if status=="created" else status
    elif op=="cancel":
        bid=request.POST.get("booking","")
        if not bid.isdigit() or len(bid)>12 or not transition(int(bid),"cancelled",visitor):
            return HttpResponse("Нет активной записи",status=409)
        msg="cancelled"
    elif op in ("seen","select","lead"):
        log(visitor,op,event_id=f"{EXPERIMENT}-{visitor}-{op}-{key}")
        if op!="lead":
            return HttpResponse(status=204)
        msg="lead"
    else:
        return HttpResponse(status=400)
    return HttpResponseRedirect(route(lid)+"&message="+msg)


urlpatterns=[path("",schedule),path("action/",action)]


@transaction.atomic
def alternatives(source,visitor):
    """Список предложений, выданных сервером. Наличие места проверяется вновь при записи."""
    rows=query(LESSON+""" WHERE l.day=%s AND l.title=%s AND l.id<>%s
       AND o.price<=%s AND o.terms=%s
       AND NOT EXISTS (SELECT 1 FROM booking b WHERE b.visitor=%s AND b.lesson_id=l.id AND b.state!='cancelled')""",
       source["day"],source["title"],source["id"],source["price"],source["terms"],visitor)
    def minute(x):
        h,m=map(int,x["start"].split(":"))
        return 60*h+m
    def rank(x):
        return (x["address"]!=source["address"],abs(minute(x)-minute(source)),x["price"],x["id"])
    shown=sorted((r for r in rows if r["free"]>0),key=rank)[:3]
    episode=uuid.uuid4().hex
    for r in shown:
        r["via"]=uuid.uuid4().hex
        query("""INSERT INTO alternative(visit_id,episode,visitor,origin,destination,available,offered_at)
              VALUES(%s,%s,%s,%s,%s,%s,%s)""",r["via"],episode,visitor,source["id"],r["id"],r["free"],int(time.time()))
    return shown


@transaction.atomic
def import_status(filename):
    """Учебная выгрузка. Повторный импорт не меняет состояние уже обработанной записи."""
    import csv
    from collections import Counter
    totals=Counter()
    with open(filename,encoding="utf-8-sig",newline="") as stream:
        for row in csv.DictReader(stream,delimiter=";"):
            key=row["event_id"].strip()
            bid=int(row["booking_id"])
            kind=row["state"]
            if not key or kind not in ("attended","cancelled"):
                raise ValueError("Нужны код события и допустимый статус")
            old=one("SELECT * FROM crm_receipt WHERE event_id=%s",key)
            if old:
                if (old["booking_id"],old["state"])!=(bid,kind):
                    raise ValueError("Разные данные для одного события")
                totals["repeat"]+=1
                continue
            booking=one("SELECT state FROM booking WHERE id=%s",bid)
            if not booking:
                totals["unknown"]+=1
                continue
            result=("applied" if transition(bid,kind) else
                    "same" if booking["state"]==kind else "conflict")
            totals[result]+=1
            query("INSERT INTO crm_receipt VALUES(%s,%s,%s,%s)",key,bid,kind,result)
    return dict(totals)


def network_report():
    return one("""SELECT count(DISTINCT a.visitor) AS offered,
        count(DISTINCT CASE WHEN a.picked_at IS NOT NULL THEN a.visitor END) AS selected,
        count(DISTINCT b.visitor) AS confirmed,
        count(DISTINCT CASE WHEN b.state='attended' THEN b.visitor END) AS arrived,
        count(DISTINCT CASE WHEN b.state='cancelled' THEN b.id END) AS cancellations,
        count(DISTINCT CASE WHEN f.address!=t.address THEN b.id END) AS transfers
        FROM alternative a JOIN lesson f ON f.id=a.origin JOIN lesson t ON t.id=a.destination
        LEFT JOIN booking b ON b.id=a.booking_id""")


def main():
    prepare()
    args=sys.argv[1:]
    if not args or args[0]=="serve":
        port=int(args[1]) if len(args)==2 else 8000
        execute_from_command_line([sys.argv[0],"runserver",f"127.0.0.1:{port}","--noreload"])
    elif args[0]=="import-crm":
        print(import_status(args[1]))
    elif args[0]=="network":
        print(network_report())
    elif args[0]=="report":
        with transaction.atomic():
            query("INSERT OR REPLACE INTO cutoff VALUES(1,%s)",int(time.time()))
            print("Назначения",query("SELECT experiment,variant,count(*) n FROM exposure GROUP BY 1,2"))
            print("За семь суток",query("SELECT * FROM conversion_7d"))
    elif args[0]=="list":
        for row in query("SELECT id,lesson_id,state FROM booking ORDER BY id DESC LIMIT 30"):
            print(row)
    elif args[0] in ("attend","cancel"):
        print(transition(int(args[1]),"attended" if args[0]=="attend" else "cancelled"))
    elif args[0]=="price":
        update_price(int(args[1]),int(args[2]))
    else:
        raise SystemExit("Команды: serve, report, list, price, attend, cancel, import-crm, network")


if __name__=="__main__":
    main()
