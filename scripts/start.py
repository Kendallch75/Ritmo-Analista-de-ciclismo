"""Inicia Django, el worker FIT y la interfaz local."""
import argparse
import os
import subprocess
import time

from setup import FRONTEND, PYTHON, ROOT, npm_command, prepare


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Reutiliza dependencias ya instaladas.")
    parser.add_argument("--setup-only", action="store_true", help="Prepara los entornos sin iniciar servidores.")
    args = parser.parse_args()
    prepare(offline=args.offline)
    if args.setup_only:
        return 0
    _, env = npm_command()
    node = env["PATH"].split(os.pathsep)[0]
    vite = FRONTEND / "node_modules/vite/bin/vite.js"
    node_command = str((ROOT / ".tooling/node/package/bin/node.exe")) if os.name == "nt" and ".tooling" in node else "node"
    commands = [
        ([str(PYTHON), "backend/manage.py", "runserver", "127.0.0.1:8000", "--noreload"], ROOT),
        ([str(PYTHON), "backend/manage.py", "process_jobs"], ROOT),
        ([node_command, str(vite), "--host", "127.0.0.1", "--strictPort"], FRONTEND),
    ]
    processes = []
    try:
        for command, directory in commands:
            processes.append(subprocess.Popen(command, cwd=directory, env=env))
        print("Ritmo está iniciando en http://127.0.0.1:5173/  ·  Ctrl+C para detener.", flush=True)
        while all(process.poll() is None for process in processes):
            time.sleep(.5)
        codes = [process.returncode for process in processes if process.returncode is not None]
        return next((code for code in codes if code != 0), 1)
    except KeyboardInterrupt:
        return 0
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
        for process in reversed(processes):
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
