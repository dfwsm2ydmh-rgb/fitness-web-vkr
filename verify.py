"""Воспроизведение проверок §§ 3.1 и 3.3. Запуск из корня репозитория."""
import csv
import io
import itertools
import os
from pathlib import Path
import tempfile
import zipfile
import uuid

def selection():
    codes="PTCLFBAV"
    columns="price trial coach contacts tariff buy account review".split()
    pairs=("PT","PF","CL","FB")
    with zipfile.ZipFile(Path(__file__).with_name("Fitness_VKR_2026.zip")) as z:
        raw=z.read("Fitness_VKR/results/model_input.csv").decode("utf-8-sig")
    rows=list(csv.DictReader(io.StringIO(raw),delimiter=";"))
    assert len(rows)==270 and len(rows[0])==73 and len({x['site_id'] for x in rows})==270
    base=(2,2,2,1,3,5,4,2)
    opts=[]
    for mask in itertools.product((False,True),repeat=8):
        o="".join(c for c,b in zip(codes,mask) if b)
        if "T" in o and "P" not in o or "B" in o and not set("PF")<=set(o) or "A" in o and "B" not in o:continue
        opts.append(o)
    grid=list(itertools.product(*(range(max(1,i-1),i+2) for i in base)))
    assert len(grid)==4374
    for group in ("Студия","Клуб"):
        sample=[{c for c,k in zip(codes,columns) if r[k]=="1"} for r in rows if r["segment"]==group]
        n={k:sum(set(k)<=x for x in sample) for k in (*codes,*pairs)}
        for fixed in (False,True):
            choices=[o for o in opts if not fixed or 'P' in o]
            pos={o:tuple(codes.index(c) for c in o) for o in choices}
            score=[{o:sum(n[k] for k in o)+g*sum(n[k] for k in pairs if set(k)<=set(o)) for o in choices} for g in (0,1)]
            changes=absent=count=0
            for costs in grid:
                price={o:sum(costs[i] for i in pos[o]) for o in choices}
                feasible=[o for o in choices if price[o]<=8]
                a,b=[min(feasible,key=lambda o:(-q[o],price[o],o)) for q in score]
                changes+=int(a!=b)
                absent+=int('P' not in b)
                count+=int(set("PTCL")<=set(b))
                if costs==base:
                    assert b==a==("PTCL" if group=="Студия" else "PCLF")
                    print(group,"P обязательна",fixed,len(choices),len(feasible),b,round(score[1][b]/len(sample),4))
            print("Различий",changes,"без цены",absent,"содержащих PTCL",count)
            assert changes=={("Студия",False):333,("Студия",True):369,("Клуб",False):558,("Клуб",True):72}[group,fixed]

def exchange():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["STUDIO_DB"]=str(Path(tmp)/"control.sqlite")
        from studio import app as s
        from django.test import Client
        s.prepare()
        sample=s.query(s.LESSON+" ORDER BY l.day,l.start LIMIT 7")
        full=next(x for x in sample if x['start']=="19:00")
        for i in range(2):
            u=Client()
            resp=u.get("/?lesson="+str(full["id"]))
            assert "без доплаты" in resp.content.decode()
            chosen=s.one("SELECT * FROM alternative WHERE destination=%s ORDER BY rowid DESC",next(x["id"] for x in sample if x["start"]==("19:15","20:15")[i]))
            assert chosen
            lid=chosen['destination']
            u.get("/?lesson="+str(lid)+"&via="+chosen['visit_id'])
            req=dict(lesson=lid,via=chosen['visit_id'],version=1,op="book",request_id=uuid.uuid4().hex)
            assert "ok" in u.post("/action/",req).url
            assert "replay" in u.post("/action/",req).url
        file=Path(tmp)/"crm.csv"
        file.write_text("event_id;booking_id;state\na;1;attended\na;1;attended\nb;1;attended\nc;2;cancelled\nd;2;attended\ne;999;attended\n", encoding="utf-8")
        first=s.import_status(file)
        assert first==dict(applied=2,repeat=1,same=1,conflict=1,unknown=1)
        second=s.import_status(file)
        assert second==dict(repeat=5,unknown=1)
        net=s.network_report()
        assert net==dict(offered=2,selected=2,confirmed=2,arrived=1,cancellations=1,transfers=1)
        assert s.one("SELECT COUNT(*) AS n FROM event_log WHERE kind='attended'")["n"]==1
        print(first,second,net)
        s.connection.close()

if __name__=="__main__":
    selection()
    exchange()
