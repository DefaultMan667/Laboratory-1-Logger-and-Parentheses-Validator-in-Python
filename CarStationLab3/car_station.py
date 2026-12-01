from typing import Iterable, Protocol

from cars import Car, CarType, Passengers
from station_logger import Config, ConfigException, Logger, LoggerFactory
from station_queues import CircularQueue, LinkedQueue, Queue, TwoStackQueue


class NoStationException(Exception):
    pass


class Stats:
    def __init__(self):
        self.total = 0
        self.rejected = 0
        self.served = 0
        self.unserved = 0
        self.fuel = dict.fromkeys(CarType, 0)
        self.consumption = dict.fromkeys(CarType, 0)
        self.passengers = dict.fromkeys(Passengers, 0)
        self.dining_by = dict.fromkeys(Passengers, 0)

    def to_dict(self) -> dict:
        dining = sum(self.dining_by.values())
        return {
            "TOTAL": self.total,
            "REJECTED": self.rejected,
            "ELECTRIC": self.fuel[CarType.ELECTRIC],
            "GAS": self.fuel[CarType.GAS],
            "PEOPLE": self.passengers[Passengers.PEOPLE],
            "ROBOTS": self.passengers[Passengers.ROBOTS],
            "DINING": dining,
            "NOT_DINING": self.served - dining,
            "DINING_BY": dict(self.dining_by),
            "CONSUMPTION": dict(self.consumption),
            "SERVED": self.served,
            "UNSERVED": self.unserved,
        }


class Refuelable(Protocol):
    def accepts(self, car_type: CarType) -> bool: ...
    def refuel(self, car: Car) -> None: ...


class Dineable(Protocol):
    def accepts(self, passengers: Passengers) -> bool: ...
    def serveDinner(self, car: Car) -> None: ...


class FuelService:
    fuel_type: CarType

    def __init__(self, stats: Stats, logger: Logger):
        self.stats = stats
        self.logger = logger

    def accepts(self, car_type: CarType) -> bool:
        return car_type == self.fuel_type

    def refuel(self, car: Car) -> None:
        self.stats.fuel[self.fuel_type] += 1
        self.stats.consumption[self.fuel_type] += car.consumption
        self.logger.info(f"Refueling {self.fuel_type.value.lower()} car {car.id}")


class ElectricStation(FuelService):
    fuel_type = CarType.ELECTRIC


class GasStation(FuelService):
    fuel_type = CarType.GAS


class DinnerService:
    passenger_type: Passengers

    def __init__(self, stats: Stats, logger: Logger):
        self.stats = stats
        self.logger = logger

    def accepts(self, passengers: Passengers) -> bool:
        return passengers == self.passenger_type

    def serveDinner(self, car: Car) -> None:
        self.stats.dining_by[self.passenger_type] += 1
        self.logger.info(f"Serving dinner to {self.passenger_type.value.lower()} in car {car.id}")


class PeopleDinner(DinnerService):
    passenger_type = Passengers.PEOPLE


class RobotDinner(DinnerService):
    passenger_type = Passengers.ROBOTS


class NoDining:
    def accepts(self, passengers: Passengers) -> bool:
        return False

    def serveDinner(self, car: Car) -> None:
        pass


class CarStation:
    def __init__(self, name: str, queue: Queue[Car], fuel: Refuelable,
                 dining: Dineable, stats: Stats, logger: Logger):
        self.name = name
        self.queue = queue
        self.fuel = fuel
        self.dining = dining
        self.stats = stats
        self.logger = logger

    def canServe(self, car: Car) -> bool:
        if not self.fuel.accepts(car.type):
            return False
        return not car.isDining or self.dining.accepts(car.passengers)

    def addCar(self, car: Car) -> None:
        self.queue.enqueue(car)
        self.logger.trace(f"Car {car.id} joined the queue at {self.name}")

    def serveCars(self) -> None:
        served = self.queue.size()
        while not self.queue.isEmpty():
            car = self.queue.dequeue()
            if car.isDining:
                self.dining.serveDinner(car)
            self.fuel.refuel(car)
            self.stats.passengers[car.passengers] += 1
            self.stats.served += 1
        if served:
            vehicle = "car" if served == 1 else "cars"
            self.logger.info(f"Station {self.name} served {served} {vehicle}")


class StationFactory:
    def __init__(self, stats: Stats, loggers: LoggerFactory):
        self.stats = stats
        self.loggers = loggers
        self.logger = loggers.create("StationFactory")

    def create_all(self, config: Config) -> list[CarStation]:
        for error in config.station_errors:
            self.logger.error(f"{error}. Station skipped.")
        stations = []
        for key, line in config.values.items():
            if key.startswith("station."):
                try:
                    stations.append(self.create(key[len("station."):], line))
                except ConfigException as error:
                    self.logger.error(f"{key}: {error}. Station skipped.")
        if not stations:
            raise ConfigException("No valid stations in config")
        return stations

    def create(self, name: str, line: str) -> CarStation:
        words = line.split()
        if not name or len(words) not in (3, 4):
            raise ConfigException("Expected station name, fuel, restaurant, queue and optional capacity")
        fuel_name, dining_name, queue_name = words[:3]
        fuels = {"ELECTRIC": ElectricStation, "GAS": GasStation}
        dinners = {"PEOPLE": PeopleDinner, "ROBOTS": RobotDinner}
        if fuel_name not in fuels:
            raise ConfigException(f"Unknown fuel {fuel_name!r}")
        if dining_name != "NONE" and dining_name not in dinners:
            raise ConfigException(f"Unknown restaurant {dining_name!r}")

        queue: Queue[Car]
        if queue_name == "circular":
            if len(words) != 4:
                raise ConfigException("Circular queue needs a capacity")
            try:
                queue = CircularQueue(int(words[3]))
            except ValueError:
                raise ConfigException("Circular queue capacity must be a positive integer") from None
            except (OverflowError, MemoryError):
                raise ConfigException("Circular queue capacity is too large") from None
        elif queue_name in ("linked", "stacks"):
            if len(words) == 4 and words[3] != "0":
                raise ConfigException("Unbounded queues accept only an omitted or zero capacity")
            queue = LinkedQueue() if queue_name == "linked" else TwoStackQueue()
        else:
            raise ConfigException(f"Unknown queue {queue_name!r}")

        station_log = self.loggers.create(name)
        fuel = fuels[fuel_name](self.stats, station_log)
        dining: Dineable = NoDining() if dining_name == "NONE" else dinners[dining_name](self.stats, station_log)
        self.logger.info(f"Built station {name}: {fuel_name} {dining_name} {queue_name}")
        return CarStation(name, queue, fuel, dining, self.stats, station_log)


class Dispatcher:
    def __init__(self, stations: list[CarStation], serve_every: int, logger: Logger):
        self.stations = stations
        self.serve_every = serve_every
        self.logger = logger

    def dispatch(self, car: Car) -> None:
        for station in self.stations:
            if not station.canServe(car):
                continue
            if station.queue.isFull():
                self.logger.warn(f"Station {station.name} is full for car {car.id}. Trying the next station.")
                continue
            station.addCar(car)
            return
        raise NoStationException(f"No station for car {car.id}")

    def process(self, cars: Iterable[Car | None], stats: Stats) -> None:
        for car in cars:
            stats.total += 1
            if car is None:
                stats.rejected += 1
            else:
                try:
                    self.dispatch(car)
                except NoStationException as error:
                    stats.unserved += 1
                    self.logger.error(str(error))
            if stats.total % self.serve_every == 0:
                self.finish()
        self.finish()

    def finish(self) -> None:
        for station in self.stations:
            station.serveCars()
