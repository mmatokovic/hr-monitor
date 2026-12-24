import argparse
import logging
import os
import tomllib
from pathlib import Path

from .core.runner import SOURCES, run


def main():
    parser = argparse.ArgumentParser(description="Check Croatian public sources")
    parser.add_argument("command", choices=["run"])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("monitor", nargs="?", choices=list(SOURCES))
    mode.add_argument("--all", action="store_true")
    mode.add_argument(
        "--due", action="store_true", help="Use GitHub's exact SCHEDULE cron string"
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    settings = tomllib.loads(Path("config/monitors.toml").read_text(encoding="utf-8"))
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    names = [args.monitor] if args.monitor else list(settings)
    if args.due:
        names = [
            name
            for name in names
            if settings[name]["schedule"] == os.getenv("SCHEDULE")
        ]
        if not names:
            parser.error(
                "Unknown SCHEDULE. Check the workflow and config/monitors.toml."
            )
    return run(settings, names, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
