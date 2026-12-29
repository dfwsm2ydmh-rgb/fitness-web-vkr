"""Расчёты раздела 3.1. Данные версии 1.0 из источника [61].

Положите программу рядом с Fitness_VKR_2026.zip и выполните
    python Raschet_3_1.py
Либо укажите путь к архиву или распакованной папке Fitness_VKR
    python Raschet_3_1.py /путь/к/Fitness_VKR

Для расчётов достаточно Python 3.10 или новее. При наличии PyArrow
добавляется сверка с разделом Parquet. Данные и архив не изменяются.
"""
import csv
import io
import sys
from collections import Counter
from fractions import Fraction as Q
from itertools import product
from pathlib import Path
from zipfile import ZipFile

STUDIO, CLUB = "Студия", "Клуб"
T, F = "PTCL", "PCLF"
PAIRS = ("PT", "PF", "CL", "FB")
LIMIT = 8


def check(condition, message):
    if not condition:
        raise ValueError(message)


def get_source():
    if len(sys.argv) > 1:
        return Path(sys.argv[1]).expanduser()
    for folder in (Path(__file__).resolve().parent, Path.cwd()):
        for name in ("Fitness_VKR_2026.zip", "Fitness_VKR", "."):
            p = folder / name
            if p.is_file() or (p / "inputs/positions.csv").is_file():
                return p
    raise SystemExit("Укажите путь к Fitness_VKR_2026.zip или к папке Fitness_VKR.")


def content(source, name):
    if source.is_dir():
        return (source / name).read_bytes()
    with ZipFile(source) as archive:
        return archive.read("Fitness_VKR/" + name)


def rows(source, name):
    text = content(source, name).decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text), delimiter=";"))


def bundles(codes):
    for flags in product((False, True), repeat=len(codes)):
        selected = "".join(c for c, flag in zip(codes, flags) if flag)
        if "T" in selected and "P" not in selected:
            continue
        if "B" in selected and not ("F" in selected and "P" in selected):
            continue
        if "A" in selected and "B" not in selected:
            continue
        yield selected or "-"


def spend(bundle, costs):
    return sum(costs[c] for c in bundle if c != "-")


def page_flags(row, fields, h):
    return {k: int(bool(row[f]) and 0 < int(row[f]) <= h) for k, f in fields.items()}


def contribution(flags, bundle):
    single = sum(flags[k] for k in bundle if k != "-")
    joint = sum(flags[a] * flags[b] for a, b in PAIRS if a in bundle and b in bundle)
    return single + joint


def ranking(options, weights, costs):
    return sorted((s for s in options if spend(s, costs) <= LIMIT),
                  key=lambda s: (-weights[s], spend(s, costs), s))


def fmt(x, n=4):
    return f"{float(x):.{n}f}".replace(".", ",")


def study(source, positions, fields, costs, options):
    by_id = {r["site_id"]: r for r in rows(source, "results/model_input.csv")}
    check(len(by_id) == len(positions) == len({r["site_id"] for r in positions}) == 270,
          "Проверьте ключи витрины и реестра.")
    check(Counter(r["segment"] for r in positions) == {STUDIO: 105, CLUB: 165},
          "Состав основной выборки изменился.")
    for h in (1500, 3000, 6000):
        print(f"\nГраница в {h} знаков")
        data = {s: [] for s in (STUDIO, CLUB)}
        folds = Counter()
        for r in positions:
            x = page_flags(r, fields, h)
            data[r["segment"]].append(x)
            d = (x["T"] - x["F"]) * (1 + x["P"])
            check(d == contribution(x, T) - contribution(x, F), r["site_id"])
            if h == 3000:
                m = by_id[r["site_id"]]
                check(all(x[c] == int(m[f]) for c, f in fields.items()),
                      "Не совпала разметка " + r["site_id"])
                if r["segment"] == STUDIO:
                    folds[int(m["fold"])] += d
                if r["site_id"] in ("F021", "F062"):
                    print(" ", r["site_id"], "P T F", x["P"], x["T"], x["F"], "вклад", d)
        score, diff = {}, {}
        for g, pages in data.items():
            counts = Counter((x["T"] - x["F"]) * (1 + x["P"]) for x in pages)
            score[g] = {s: Q(sum(contribution(x, s) for x in pages), len(pages))
                        for s in options}
            diff[g] = score[g][T] - score[g][F]
            num = sum(k * n for k, n in counts.items())
            check(Q(num, len(pages)) == diff[g], "Неверная разность")
            print(" ", g, "число сайтов по вкладам от −2 до +2",
                  [counts[k] for k in range(-2, 3)], "сумма", num, "среднее", fmt(diff[g]))
            if h == 3000:
                print("  Оба маркера", sum(x["T"] * x["F"] for x in pages),
                      "ни одного", sum(x["T"] + x["F"] == 0 for x in pages))
        cut = -diff[CLUB] / (diff[STUDIO] - diff[CLUB])
        print("  Порог веса студий", cut, "или", fmt(cut * 100, 2), "%")
        # Линейность по w позволяет проверить все варианты на границах отрезков.
        for w in (Q(0), Q(105, 270), cut, Q(85, 100), Q(1)):
            u = {s: w * score[STUDIO][s] + (1 - w) * score[CLUB][s] for s in options}
            order = ranking(options, u, costs)
            check(len(order) == 39 and order[0] == (T if w >= cut else F),
                  "Проверьте состав допустимых наборов.")
            if w == cut:
                check(order[:2] == [T, F] and u[T] == u[F] > u[order[2]], "Проверьте порог.")
                print("  В точке равенства", T, F, fmt(u[T]),
                      "ближайшая альтернатива", order[2], fmt(u[order[2]]))
            if h == 3000 and w in (Q(0), Q(105, 270), Q(1)):
                print("  Вес студий", w, "PCL / PCLV / PCLF / PTCL",
                      [fmt(u[s]) for s in ("PCL", "PCLV", F, T)])
            print("  Вес", str(w).ljust(10), "разность", fmt(u[T]-u[F]), "выбор", order[0])
        if h == 3000:
            check([folds[i] for i in range(1, 6)] == [-1, 9, 4, 5, 5], "Блоки городов")
            print("  Вклады пяти блоков городов по студиям", [folds[i] for i in range(1, 6)])
            baseline = score[STUDIO]
    return baseline


def costs_test(source, codes, options, values):
    grid = rows(source, "results/cost_grid.csv")
    unique = {tuple(int(r[c]) for c in codes) for r in grid}
    check(len(grid) == len(unique) == 4374, "Сетка трудоёмкости изменилась.")
    groups, winners, checks = Counter(), Counter(), {}
    for row in grid:
        key = int(row["cost_id"])
        check(key not in checks, "Повтор кода сценария")
        costs = {k: int(row[k]) for k in codes}
        win = ranking(options, values, costs)[0]
        both = (spend(T, costs) <= LIMIT, spend(F, costs) <= LIMIT)
        groups[both] += 1
        if all(both):
            winners[win] += 1
        check(win == row["choice"] and spend(win, costs) == int(row["spent"]),
              f"Расхождение для сценария {key}")
        checks[key] = (win, *both)
        if key in (2147, 2605):
            print("  Сценарий", key, costs, "оптимум", win, "оценка", fmt(values[win]))
    print("  Допустимость (PTCL, PCLF)", dict(groups))
    print("  Победители при допустимости обоих наборов", dict(winners))
    for t, f in ((True, False), (True, True), (False, True), (False, False)):
        count = sum(n for s, n in winners.items() if ("T" in s, "F" in s) == (t, f))
        print("  T, F в оптимуме", t, f, count,
              fmt(Q(100 * count, groups[True, True]), 1), "%")
    return checks


def check_parquet(source, checks):
    try:
        import pyarrow.parquet as pq
    except ImportError:
        print("Основной расчёт завершён. Для дополнительной сверки Parquet нужен PyArrow.")
        return
    path = "results/scenarios/segment=studio/h=3000/g2=2/part.parquet"
    parquet = pq.ParquetFile(io.BytesIO(content(source, path)))
    check(parquet.metadata.num_rows == 349920, "Размер раздела Parquet изменился.")
    seen = set()
    counts = Counter()
    for batch in parquet.iter_batches(columns=["cost_id", "choice", "feasible", "selected"]):
        cols = batch.to_pydict()
        for k, s, ok, top in zip(*(cols[x] for x in ("cost_id","choice","feasible","selected"))):
            winner, t, f = checks[k]
            counts[k] += 1
            if s in (T, F):
                check(ok == (t if s == T else f), "Допустимость в разделе Parquet")
            if top:
                check(k not in seen and ok and s == winner, "Ошибка выбора в Parquet")
                seen.add(k)
    check(set(counts) == set(checks) and all(n == 80 for n in counts.values()),
          "Ожидалось 80 строк на каждый вариант затрат.")
    check(len(seen) == len(checks), "Есть сценарий без выбранного набора")
    print("Сверены 349 920 строк раздела Parquet и 4 374 решения.")


def main():
    source = get_source()
    mods = rows(source, "inputs/modules.csv")
    fields = {r["code"]: r["feature"] for r in mods}
    costs = {r["code"]: int(r["cost"]) for r in mods}
    options = list(bundles(fields))
    check(len(options) == 80, "Проверьте список функций и их зависимости.")
    scores = study(source, rows(source, "inputs/positions.csv"), fields, costs, options)
    print("\nПроверка трудоёмкости")
    checks = costs_test(source, fields, options, scores)
    check_parquet(source, checks)


if __name__ == "__main__":
    main()
