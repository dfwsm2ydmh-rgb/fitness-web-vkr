"""Минимальные тесты граничных случаев на искусственных данных в памяти."""
from pathlib import Path
import sqlite3

def test():
    db=sqlite3.connect(':memory:')
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript((Path(__file__).parent/'trial.sql').read_text('utf8'))
    db.execute('INSERT INTO cutoff VALUES(1,604800)')
    db.executemany('INSERT INTO exposure VALUES("test",?, "A",?,NULL,NULL,1)',[(str(i),int(i==6)) for i in range(1,8)])
    # Клиент 1 повторяет подтверждение и отменяет. 2 оставляет заявку. 3 приходит на границу.
    # 4 без событий. Для 5 запись опоздала. У 6 не закрыто окно. У 7 нет нового подтверждения.
    for ix,(visitor,kind,t,arrive) in enumerate([
        (1,'confirmed',10,10),(1,'confirmed',12,12),(1,'cancelled',25,25),
        (2,'lead',15,15),(3,'confirmed',604800,604800),(5,'confirmed',604799,604801),
        (6,'confirmed',500,500),(7,'confirmed',-1,50)]):
        db.execute('INSERT INTO event_log VALUES(?,?,?,?,?,?,?)',(str(ix),'test',str(visitor),kind,t,arrive,'b'+str(visitor)))
    assert db.execute('SELECT participants,converted,with_cancel,with_lead FROM conversion_7d').fetchone()==(6,1,1,1)
    assert db.execute("SELECT confirmed FROM visit_7d WHERE visitor='4'").fetchone()==(0,)
    db.execute('UPDATE cutoff SET as_of=604801')
    assert db.execute('SELECT participants,converted FROM conversion_7d').fetchone()==(7,3)
    db.close()
    print('Тест витрины на искусственных событиях пройден.')
if __name__=='__main__':test()
