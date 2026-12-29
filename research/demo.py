"""Чтение одного раздела расчётного набора. После распаковки выполните python demo.py."""
from pathlib import Path
from collections import Counter
import pyarrow.dataset as ds

def demo():
    d=ds.dataset(Path(__file__).resolve().parent/'results/scenarios',format='parquet',partitioning='hive')
    # g2 хранит удвоенный вес сочетаний, чтобы не сравнивать вещественные числа в пути.
    where=(ds.field('segment')=='studio') & (ds.field('h')==3000) & (ds.field('g2')==2)
    print('Разделов в наборе:',len(list(d.get_fragments())))
    print('Разделов после условия:',len(list(d.get_fragments(filter=where))))
    print('До и после отбора разделов:',d.count_rows(),d.count_rows(filter=where))
    counts=Counter()
    for batch in d.to_batches(columns=['choice'],filter=where & ds.field('selected'),batch_size=32768):
        counts.update(batch.column(0).to_pylist())
    print('Вариантов затрат:',sum(counts.values()))
    for code,n in counts.most_common(5):print(code,n)
if __name__=='__main__':demo()
