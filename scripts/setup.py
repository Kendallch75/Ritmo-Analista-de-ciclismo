"""Inicializa los dos entornos y aplica las migraciones de forma idempotente."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def npm_command() -> tuple[list[str], dict]:
    env = os.environ.copy()
    node = shutil.which("node")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if node and npm:
        command = [npm]
    elif os.name == "nt":
        portable = ROOT / ".tooling/node/package/bin/node.exe"
        cli = ROOT / ".tooling/npm/package/bin/npm-cli.js"
        if not portable.is_file() or not cli.is_file():
            raise SystemExit("Instala Node.js 22 LTS con npm y vuelve a ejecutar el script.")
        node = str(portable)
        command = [node, str(cli)]
        env["PATH"] = str(portable.parent) + os.pathsep + env["PATH"]
    else:
        raise SystemExit("Instala Node.js 22 LTS con npm y vuelve a ejecutar el script.")
    version = subprocess.check_output([node, "--version"], env=env, text=True).strip()
    if int(version.split(".")[0].lstrip("v")) < 20:
        raise SystemExit("Se necesita Node.js 20 o posterior. Se recomienda Node.js 22 LTS.")
    env.setdefault("npm_config_cache", str(ROOT / ".tooling/npm-cache"))
    return command, env


def fingerprint(*paths: Path) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def changed(marker: Path, value: str) -> bool:
    return not marker.is_file() or marker.read_text(encoding="ascii") != value


def prepare(*, offline: bool = False) -> None:
    if sys.version_info < (3, 11):
        raise SystemExit("Se necesita Python 3.11 o posterior.")
    command, env = npm_command()
    if not PYTHON.is_file():
        if offline:
            raise SystemExit("Inicializa el entorno con conexión antes de usar --offline.")
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    marker = VENV / ".requirements"
    current = fingerprint(ROOT / "requirements.txt", ROOT / "requirements-dev.txt")
    if changed(marker, current) and not offline:
        subprocess.run([str(PYTHON), "-m", "pip", "--disable-pip-version-check", "install",
                        "-r", "requirements-dev.txt"], cwd=ROOT, check=True)
        marker.write_text(current, encoding="ascii")
    config = ROOT / ".env"
    if not config.exists():
        with config.open("xb") as output:
            output.write((ROOT / ".env.example").read_bytes())
    for argument in ("migrate", "initialize"):
        subprocess.run([str(PYTHON), "backend/manage.py", argument, "--noinput"] if argument == "migrate"
                       else [str(PYTHON), "backend/manage.py", argument], cwd=ROOT, check=True)
    current = fingerprint(FRONTEND / "package.json", FRONTEND / "package-lock.json")
    marker = FRONTEND / "node_modules/.ritmo-lock"
    vite = FRONTEND / "node_modules/vite/bin/vite.js"
    if not vite.is_file() or changed(marker, current):
        if offline and not vite.is_file():
            raise SystemExit("Instala las dependencias de React con conexión antes de usar --offline.")
        if not offline:
            subprocess.run([*command, "ci", "--no-audit", "--no-fund"], cwd=FRONTEND, env=env, check=True)
            marker.write_text(current, encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    prepare(offline=args.offline)
