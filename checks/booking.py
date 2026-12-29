"""Интеграционные проверки с изолированной файловой БД."""
import os
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from collections import Counter
from unittest.mock import patch

from research.check_trial import test as sql_test


def main():
    with tempfile.TemporaryDirectory() as folder:
        os.environ["STUDIO_DB"]=str(Path(folder)/"qa.sqlite3")
        from studio import app as svc
        from django.test import Client
        svc.prepare()
        lesson,second,evening=svc.query(svc.LESSON+" ORDER BY l.id LIMIT 3")
        lid=lesson["id"]
        c=Client(enforce_csrf_checks=True)
        x=c.get("/")
        assert x.status_code==200
        v=svc.one("SELECT * FROM exposure")
        token=c.cookies["csrftoken"].value
        request=dict(lesson=lid,version=1,op="book",request_id=uuid.uuid4().hex)
        assert c.post("/action/",request).status_code==403
        request["csrfmiddlewaretoken"]=token
        for _ in range(3):
            c.get("/?utm_source=social")
        assert svc.query("SELECT * FROM exposure")==[v]
        assert c.post("/action/",dict(request,op="lead")).status_code==302
        assert not svc.query("SELECT * FROM booking")
        print("OK: CSRF, устойчивость назначения, обращение без записи")
        assert c.post("/action/",request).status_code==302
        c.post("/action/",request)
        other=dict(request,request_id=uuid.uuid4().hex)
        c.post("/action/",other)
        assert len(svc.query("SELECT * FROM booking"))==1
        assert len(svc.query("SELECT * FROM event_log WHERE kind='confirmed'"))==1
        assert 'conflict' in c.post("/action/",dict(request,lesson=second['id'])).url
        assert not svc.transition(1,"cancelled","another")
        assert svc.transition(1,"cancelled",v["visitor"])
        assert "replay" in c.post("/action/",request).url
        assert not svc.query("SELECT * FROM booking WHERE state='confirmed'")
        print("OK: повтор ключа, второй ключ, конфликт, чужая отмена и повтор после отмены")
        svc.update_price(lid, 900)
        req2=dict(request,request_id=uuid.uuid4().hex)
        assert "stale" in c.post("/action/",req2).url
        c.post("/action/",dict(req2,version=2))
        assert [row["price"] for row in svc.query("""SELECT o.price FROM booking b JOIN offer o
              ON o.lesson_id=b.lesson_id AND o.version=b.version ORDER BY b.id""")]==[700,900]
        assert svc.transition(2,"attended") and not svc.transition(2,"cancelled")
        print("OK: обновление цены, сохранность версий, отметка посещения")
        original=svc.log
        def failure(*args,**kwargs):
            original(*args,**kwargs)
            raise RuntimeError("инъекция отказа после регистрации события")
        with patch.object(svc, "log", failure):
            try:
                svc.reserve(v["visitor"],second["id"],1,uuid.uuid4().hex)
            except RuntimeError:
                pass
            else:
                raise AssertionError("Не вызван контрольный отказ")
        assert not svc.query("SELECT * FROM booking WHERE lesson_id=%s",second["id"])
        assert not svc.query("SELECT * FROM receipt WHERE lesson_id=%s",second["id"])
        assert len(svc.query("SELECT * FROM event_log WHERE kind='confirmed'"))==2
        print("OK: при ошибке не осталось частичного результата")
        sql_test()
        # Независимые соединения и барьер перед входом в транзакцию.
        k=evening["id"]
        n=12
        summary=Counter()
        for batch in range(30):
            clients=[f"qa-{batch}-{j}" for j in range(n)]
            for visitor in clients:
                svc.assign(visitor,"test",1)
            barrier=threading.Barrier(n,timeout=20)
            def submit(visitor):
                try:
                    svc.connection.ensure_connection()
                    barrier.wait()
                    return svc.reserve(visitor,k,1,uuid.uuid4().hex)
                finally:
                    svc.connection.close()
            with ThreadPoolExecutor(max_workers=n) as pool:
                result=list(pool.map(submit,clients))
            counts=Counter(code for code,_ in result)
            assert counts=={"created":1,"full":n-1}
            assert svc.one(svc.LESSON+"WHERE l.id=%s",k)["free"]==0
            summary.update(counts)
            assert svc.transition(next(b for code,b in result if b),"cancelled")
        assert svc.one(svc.LESSON+"WHERE l.id=%s",k)["free"]==1
        print("OK: 30 серий по 12 запросов",dict(summary))
        svc.connection.close()


if __name__=="__main__":
    main()
