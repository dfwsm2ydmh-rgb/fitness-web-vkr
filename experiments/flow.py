"""Проверка качества витрины. Все идентификаторы, события и метки времени искусственные."""
import sqlite3
import tempfile
from pathlib import Path
from time import perf_counter

T0=1700000000
END=T0+604800
N=50000


def rows():
    for arm in "AB":
        for i in range(N):
            who=arm+str(i)
            for j in range(10):
                yield f"{who}-{j}","qa",who,"seen",T0+j,T0+j,None
            if i%25==1:
                yield who+"L","qa",who,"lead",T0+15,T0+15,None
            if i%25:
                continue
            late=arm=="B" and i%500==25
            yield who+"C","qa",who,"confirmed",T0+20,END+1 if late else T0+20,who
            if i%100==0:
                if arm=="B":
                    yield who+"R","qa",who,"confirmed",T0+20,T0+21,who
                yield who+"X","qa",who,"cancelled",T0+30,T0+30,who
            else:
                yield who+"V","qa",who,"attended",T0+90,T0+90,who


def test(db):
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript((Path(__file__).resolve().parents[1]/"research"/"trial.sql").read_text("utf8"))
    with db:
        db.executemany("INSERT INTO exposure VALUES(?,?,?,?,?,?,?)",
          (("qa",arm+str(i),arm,T0,"lab","test",1) for arm in "AB" for i in range(N)))
        db.executemany("INSERT INTO event_log VALUES(?,?,?,?,?,?,?)",rows())
    count=db.execute("SELECT COUNT(*) FROM event_log").fetchone()[0]
    assert count==1012500
    print("Событий",count)
    for t in (END, END+1):
        db.execute("INSERT OR REPLACE INTO cutoff VALUES(1,?)",(t,))
        raw=db.execute("""SELECT variant,count(*) FROM exposure x JOIN event_log e
         USING(visitor,experiment) WHERE kind='confirmed' AND received_at<=?
         AND e.event_at>=x.t0 AND e.event_at<x.t0+604800 GROUP BY variant ORDER BY 1""",(t,)).fetchall()
        start=perf_counter()
        final=db.execute("SELECT * FROM conversion_7d ORDER BY variant").fetchall()
        print("Срез",t-END,"по строкам",raw,"по участникам",final,
              "секунд на витрину",round(perf_counter()-start,3))
        assert raw==[('A',2000),('B',2400 if t==END else 2500)]
        assert [(r[2],r[3],r[5],r[6],r[7]) for r in final]==[
            (N,2000,2000,1500,500),(N,1900 if t==END else 2000,2000,1500,500)]
    diff=db.execute("""SELECT COUNT(*) FROM visit_7d WHERE attended=1 AND confirmed=0""").fetchone()[0]
    assert diff==0


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        db=sqlite3.connect(Path(tmp)/"events.sqlite3")
        try:
            test(db)
        finally:
            db.close()
