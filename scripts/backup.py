"""Crea o restaura un respaldo local de Ritmo."""
import argparse
from contextlib import closing
from datetime import datetime
import hashlib
from pathlib import Path
import re
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from config.paths import storage_path

STORAGE = storage_path()
DATABASE = "cycling.sqlite3"
MEMBER = re.compile(r"cycling[.]sqlite3|fit/[0-9a-f]{64}[.]fit|analysis/[0-9a-f]{32}[.]npz")


def references(db: sqlite3.Connection) -> set[str]:
    rows = {"fit/" + key + ".fit" for (key,) in db.execute("SELECT sha256 FROM cycling_activityfile")}
    rows |= {"analysis/" + key + ".npz" for (key,) in db.execute("SELECT storage_key FROM cycling_analysisversion")}
    if any(not MEMBER.fullmatch(row) for row in rows):
        raise ValueError("El índice de almacenamiento del respaldo contiene nombres inválidos.")
    return rows


def backup(source: Path, output: Path) -> Path:
    if not (source / DATABASE).is_file():
        raise ValueError("Inicializa la base de datos antes de crear el respaldo.")
    if output.exists():
        raise ValueError("El archivo de destino ya existe.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as staging:
        stage = Path(staging)
        snapshot = stage / DATABASE
        with closing(sqlite3.connect(source / DATABASE)) as original, closing(sqlite3.connect(snapshot)) as copy:
            original.backup(copy)
            files = references(copy)
        package = stage / "ritmo.zip"
        with ZipFile(package, "w", compression=ZIP_DEFLATED) as zip_file:
            zip_file.write(snapshot, DATABASE)
            for relative in sorted(files):
                zip_file.write(source / relative, relative)
        with output.open("xb") as target, package.open("rb") as contents:
            shutil.copyfileobj(contents, target)
    return output


def restore(archive: Path, output: Path) -> Path:
    if output.exists():
        raise ValueError("Selecciona un directorio nuevo para restaurar el respaldo.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as staging:
        stage = Path(staging) / "store"
        stage.mkdir()
        with ZipFile(archive) as package:
            members = package.namelist()
            if len(members) != len(set(members)) or DATABASE not in members or any(
                    not MEMBER.fullmatch(name) for name in members):
                raise ValueError("El ZIP no es un respaldo compatible de Ritmo.")
            for name in members:
                path = stage / name
                path.parent.mkdir(exist_ok=True)
                with package.open(name) as source, path.open("xb") as target:
                    shutil.copyfileobj(source, target)
                if name.startswith("fit/"):
                    with path.open("rb") as raw:
                        if hashlib.file_digest(raw, "sha256").hexdigest() != path.stem:
                            raise ValueError("Un FIT del respaldo no coincide con su hash.")
        with closing(sqlite3.connect(stage / DATABASE)) as db:
            if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("La base SQLite del respaldo no pasó la verificación.")
            if references(db) | {DATABASE} != set(members):
                raise ValueError("El respaldo no contiene todos los archivos referenciados.")
            db.execute("UPDATE cycling_processingjob SET state='pending', progress=0 WHERE state='running'")
            db.commit()
        stage.rename(output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    save = actions.add_parser("create")
    save.add_argument("--source", type=Path, default=STORAGE)
    save.add_argument("--output", type=Path)
    load = actions.add_parser("restore")
    load.add_argument("archive", type=Path)
    load.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "create":
            output = args.output or args.source / "backups" / datetime.now().strftime("ritmo-%Y%m%d-%H%M%S.zip")
            print(backup(args.source.resolve(), output.resolve()))
        else:
            print(restore(args.archive.resolve(), args.output.resolve()))
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(1, f"Error: {error}\n")
