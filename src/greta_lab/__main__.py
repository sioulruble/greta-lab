import argparse
import asyncio
from pathlib import Path

from dotenv import load_dotenv

from greta_lab.config import ConfigError, load_config
from greta_lab.pipeline import run


def main() -> None:
    parser = argparse.ArgumentParser(prog="greta-lab")
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    load_dotenv()
    try:
        asyncio.run(run(load_config(args.config)))
    except (ConfigError, ConnectionError) as e:
        raise SystemExit(f"error: {e}") from None


if __name__ == "__main__":
    main()
