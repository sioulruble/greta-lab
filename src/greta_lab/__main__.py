import argparse
import asyncio
from pathlib import Path

from dotenv import load_dotenv

from greta_lab.config import ConfigError, load_config
from greta_lab.pipeline import run


def main() -> None:
    parser = argparse.ArgumentParser(prog="greta-lab")
    parser.add_argument("config", type=Path)
    parser.add_argument("--rerun", action="store_true", help="show the session live")
    args = parser.parse_args()
    load_dotenv()
    try:
        asyncio.run(run(load_config(args.config), rerun=args.rerun))
    except (ConfigError, ConnectionError) as e:
        raise SystemExit(f"error: {e}") from None


if __name__ == "__main__":
    main()
