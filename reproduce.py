"""Пересчёт в новом каталоге. Из архива извлекаются только данные, весь код берётся из репозитория."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile

base=Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path,help="Fitness_VKR_2026.zip")
    parser.add_argument("out",type=Path,help="Новый каталог для полного пересчёта")
    args=parser.parse_args()
    target=args.out.resolve()
    if target.exists():
        parser.error("Выберите новый каталог для результатов")
    with ZipFile(args.archive) as zipdata:
        if "Fitness_VKR/inputs_manifest.json" not in zipdata.namelist():
            parser.error("Ожидается версия архива 1.0")
        shutil.copytree(base/"research",target,ignore=shutil.ignore_patterns("__pycache__"))
        for name in zipdata.namelist():
            rel=name.removeprefix("Fitness_VKR/")
            p=Path(rel)
            if rel in ("dictionary.csv","inputs_manifest.json") or (
                len(p.parts)==2 and p.parts[0]=="inputs" and p.suffix in (".csv",".parquet")
            ):
                dest=(target/p).resolve()
                if not dest.is_relative_to(target):
                    raise ValueError("Проверьте путь входного файла")
                dest.write_bytes(zipdata.read(name))
    for cmd in ([target/"run.py"],[target/"run.py","--verify"],[base/"Raschet_3_1.py",target]):
        subprocess.run([sys.executable,*cmd],check=True,cwd=target)


if __name__=="__main__":
    main()
