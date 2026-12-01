import argparse
import json
from pathlib import Path
import sys

from car_station import Dispatcher, StationFactory, Stats
from cars import make_car_reader
from station_logger import Config, ConfigException, LoggerFactory


def run(config: Config) -> dict:
    input_name = config.get("input")
    if not input_name:
        raise ConfigException("Missing input path")
    try:
        serve_every = int(config.getOr("serve.every", "5"))
    except ValueError:
        raise ConfigException("serve.every must be a positive integer") from None
    if serve_every <= 0:
        raise ConfigException("serve.every must be a positive integer")

    input_path = config.folder / input_name
    loggers = LoggerFactory(config)
    reader = make_car_reader(input_path, loggers.create("CarReader"))
    stats = Stats()
    stations = StationFactory(stats, loggers).create_all(config)
    dispatcher = Dispatcher(stations, serve_every, loggers.create("Dispatcher"))
    dispatcher.process(reader.read(input_path), stats)
    result = stats.to_dict()
    loggers.create("Stats").info(json.dumps(result))
    return result


def menu() -> int:
    from demo import main as run_demo

    folder = Path(__file__).resolve().parent
    options = ("Run with working settings", "Run with bad station settings", "Show the queue and station demo")
    try:
        while True:
            print("\nCar station (Lab 3)")
            for number, title in enumerate(options, 1):
                print(f"{number}. {title}")
            print("4. Exit")
            choice = input("Choose 1-4: ").strip()
            if choice == "4":
                break
            if choice not in ("1", "2", "3"):
                print("Please choose a number from 1 to 4.")
                continue

            print(f"\n{options[int(choice) - 1]}")
            if choice == "1":
                run_case(folder / "stations-good.conf", folder / "stats.json", from_menu=True)
            elif choice == "2":
                run_case(folder / "stations-broken.conf", from_menu=True)
            else:
                run_demo()
            input("\nPress Enter to go back to the menu.")
    except (EOFError, KeyboardInterrupt):
        print()
    return 0


def run_case(config_path: Path, expected_path: Path | None = None, *, from_menu: bool = False) -> int:
    try:
        config = Config(config_path)
        expected = None
        if expected_path is not None:
            expected = json.loads(expected_path.read_text(encoding="utf-8-sig"))
            if not isinstance(expected, dict):
                raise ConfigException("Expected statistics must be a JSON object")
            required = set(Stats().to_dict()) - {"SERVED", "UNSERVED"}
            missing = required - expected.keys()
            if missing:
                raise ConfigException(f"Expected statistics are missing: {', '.join(sorted(missing))}")
        if from_menu:
            print("\nLogs")
        result = run(config)
    except (ConfigException, OSError, UnicodeError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    if expected is not None and "SEED" in expected:
        result = {"SEED": expected["SEED"], **result}
    if from_menu:
        print("\nResults")
        print(f"Cars served: {result['SERVED']}")
        print(f"Invalid records: {result['REJECTED']}")
        print(f"Cars without a station: {result['UNSERVED']}")
        print("\nFull statistics")
    print(json.dumps(result, indent=2), flush=True)
    if expected is not None:
        differences = [key for key in expected if result.get(key) != expected[key]]
        if differences:
            print(f"Statistics differ: {', '.join(differences)}", file=sys.stderr)
            return 1
        if from_menu:
            print("\nThe numbers match stats.json.")
        else:
            print("Statistics match the reference.", file=sys.stderr)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the car station simulation.")
    parser.add_argument("config", nargs="?", type=Path, help="Path to the station configuration file")
    parser.add_argument("--expected", type=Path, help="Compare counts with a generator stats.json")
    options = parser.parse_args()
    if options.config is not None:
        return run_case(options.config, options.expected)
    if options.expected is not None:
        parser.error("--expected requires a configuration file")
    return menu()


if __name__ == "__main__":
    sys.exit(main())
