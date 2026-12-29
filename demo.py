"""Пример на условных данных. Исходные наблюдения исследования не используются."""
from fractions import Fraction

from Raschet_3_1 import F, T, bundles, contribution, ranking, spend


def main():
    # Для примера задаём оценки трудоёмкости и две условные страницы.
    costs = dict(P=2, T=2, C=2, L=1, F=3, B=5, A=4, V=2)
    options = list(bundles(costs))
    examples = {"Первая страница": "PTCL", "Вторая страница": "PCLF"}
    for name, present in examples.items():
        flags = {key: int(key in present) for key in costs}
        scores = {code: Fraction(contribution(flags, code)) for code in options}
        order = ranking(options, scores, costs)
        winner = order[0]
        delta = scores[T] - scores[F]
        if winner != present or delta != (2 if "T" in present else -2):
            raise ValueError("Проверьте порядок выбора функций.")
        print(f"{name}. Выбран {winner}, затраты {spend(winner, costs)}, "
              f"разность оценок PTCL и PCLF {int(delta):+d}.")


if __name__ == "__main__":
    main()
