from car_station import CarStation, ElectricStation, NoDining, PeopleDinner, Stats
from cars import Car, CarType, Passengers
from station_logger import ConsoleSink, Logger, LogLevel, PatternFormatter
from station_queues import CircularQueue, LinkedQueue, Queue, QueueFullException, TwoStackQueue


def main():
    print("\nLogs")
    logger = Logger("Demo", LogLevel.TRACE, PatternFormatter("[%l] %n: %m"), ConsoleSink())
    queues: list[tuple[str, Queue[int]]] = [
        ("Circular queue", CircularQueue(2)),
        ("Linked queue", LinkedQueue()),
        ("Queue with two stacks", TwoStackQueue()),
    ]
    queue_results = []
    for name, queue in queues:
        queue.enqueue(10)
        queue.enqueue(20)
        if queue.isFull():
            try:
                queue.enqueue(99)
            except QueueFullException as error:
                logger.warn(str(error))
        first = queue.dequeue()
        queue.enqueue(30)
        second = queue.dequeue()
        third = queue.dequeue()
        queue_results.append(f"{name}: {first}, {second}, {third}")

    stats = Stats()
    fuel = ElectricStation(stats, logger)
    station = CarStation("north", CircularQueue(2), fuel, PeopleDinner(stats, logger), stats, logger)
    express = CarStation("express", LinkedQueue(), fuel, NoDining(), stats, logger)
    car = Car(1, CarType.ELECTRIC, Passengers.PEOPLE, True, 25)
    express_accepts = "Yes." if express.canServe(car) else "No."
    if station.canServe(car):
        station.addCar(car)
    station.serveCars()

    print("\nResults")
    print("Numbers in the order they came out")
    for result in queue_results:
        print(result)
    print(f"Can a car that needs dinner use express? {express_accepts}")
    print(f"Cars served: {stats.served}")


if __name__ == "__main__":
    main()
