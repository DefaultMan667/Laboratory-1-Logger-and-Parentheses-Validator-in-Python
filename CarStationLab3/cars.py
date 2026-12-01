from dataclasses import dataclass
from enum import Enum
import json
from pathlib import Path
from typing import Iterable, Iterator, Protocol

from station_logger import ConfigException, Logger


class InvalidCarException(Exception):
    pass


class CarType(str, Enum):
    ELECTRIC = "ELECTRIC"
    GAS = "GAS"


class Passengers(str, Enum):
    PEOPLE = "PEOPLE"
    ROBOTS = "ROBOTS"


@dataclass(frozen=True)
class Car:
    id: int
    type: CarType
    passengers: Passengers
    isDining: bool
    consumption: int


def car_from_fields(car_id, fuel, passengers, dining, consumption) -> Car:
    if type(car_id) is not int or car_id <= 0:
        raise InvalidCarException(f"Invalid car id: {car_id!r}")
    try:
        car_type = CarType(fuel)
    except ValueError:
        raise InvalidCarException(f"Car {car_id}: unknown type {fuel!r}") from None
    try:
        passenger_type = Passengers(passengers)
    except ValueError:
        raise InvalidCarException(f"Car {car_id}: invalid passengers {passengers!r}") from None
    if type(dining) is not bool:
        raise InvalidCarException(f"Car {car_id}: isDining must be true or false")
    if type(consumption) is not int or consumption < 0:
        raise InvalidCarException(f"Car {car_id}: consumption must be a nonnegative integer")
    return Car(car_id, car_type, passenger_type, dining, consumption)


class CarReader(Protocol):
    def read(self, path: Path) -> Iterator[Car | None]: ...


class BaseCarReader:
    def __init__(self, logger: Logger):
        self.logger = logger

    def parse_records(self, records: Iterable) -> Iterator[Car | None]:
        for number, record in records:
            try:
                car = self.parse(record)
            except InvalidCarException as error:
                self.logger.error(f"Record {number} rejected: {error}")
                yield None
            else:
                self.logger.trace(f"Read car {car.id}")
                yield car


class LinesCarReader(BaseCarReader):
    def read(self, path: Path) -> Iterator[Car | None]:
        with path.open(encoding="utf-8-sig") as file:
            records = ((number, line) for number, line in enumerate(file, 1) if line.strip())
            yield from self.parse_records(records)

    def parse(self, line: str) -> Car:
        fields = line.split()
        if len(fields) != 5:
            raise InvalidCarException(f"Expected 5 fields, got {len(fields)}")
        car_id, fuel, passengers, dining, consumption = fields
        try:
            car_id = int(car_id)
        except ValueError:
            raise InvalidCarException(f"Invalid car id: {car_id!r}") from None
        try:
            consumption = int(consumption)
        except ValueError:
            raise InvalidCarException(f"Car {car_id}: invalid consumption {consumption!r}") from None
        dining = {"true": True, "false": False}.get(dining)
        return car_from_fields(car_id, fuel, passengers, dining, consumption)


class JsonCarReader(BaseCarReader):
    def read(self, path: Path) -> Iterator[Car | None]:
        with path.open(encoding="utf-8-sig") as file:
            data = json.load(file)
        if isinstance(data, dict):
            data = data.get("cars")
        if not isinstance(data, list):
            raise ConfigException("Car JSON must contain a list of cars")
        yield from self.parse_records(enumerate(data, 1))

    def parse(self, record) -> Car:
        if not isinstance(record, dict):
            raise InvalidCarException("Expected a car object")
        try:
            return car_from_fields(
                record["id"], record["type"], record["passengers"],
                record["isDining"], record["consumption"],
            )
        except KeyError as error:
            raise InvalidCarException(f"Missing field {error}") from None


def make_car_reader(path: Path, logger: Logger) -> CarReader:
    if path.suffix.lower() == ".txt":
        return LinesCarReader(logger)
    if path.suffix.lower() == ".json":
        return JsonCarReader(logger)
    raise ConfigException(f"Unsupported car file format: {path.suffix!r}")
