import argparse
from pathlib import Path

from dotenv import load_dotenv

from greta_lab.config import ConfigError, load_config
from greta_lab.registry import build


def main() -> None:
    parser = argparse.ArgumentParser(prog="greta-lab")
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    load_dotenv()
    try:
        config = load_config(args.config)
        stt, llm = build("stt", config.stt), build("llm", config.llm)
    except ConfigError as e:
        raise SystemExit(f"error: {e}") from None
    print(f"built {stt} and {llm}")


if __name__ == "__main__":
    main()
