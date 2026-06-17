import argparse
import shutil
import subprocess
from pathlib import Path

import uvicorn


REPO_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = REPO_ROOT / "frontend"
STATIC_DIR = Path(__file__).resolve().parent / "static"


def build_frontend(
    *, frontend_dir: Path = FRONTEND_DIR, static_dir: Path = STATIC_DIR
) -> Path:
    subprocess.run(["npm", "run", "build"], cwd=frontend_dir, check=True)
    dist_dir = frontend_dir / "dist"
    if not (dist_dir / "index.html").is_file():
        raise RuntimeError(f"Frontend build did not produce {dist_dir / 'index.html'}")

    if static_dir.exists():
        shutil.rmtree(static_dir)
    shutil.copytree(dist_dir, static_dir)
    return static_dir


def serve() -> None:
    uvicorn.run("ralph.app:app", host="127.0.0.1", port=8000)


def main() -> None:
    parser = argparse.ArgumentParser(prog="ralph")
    subcommands = parser.add_subparsers(dest="command")
    subcommands.add_parser("build", help="Build the Vue frontend into ralph/static")
    args = parser.parse_args()

    if args.command == "build":
        build_frontend()
        return

    serve()


if __name__ == "__main__":
    main()
