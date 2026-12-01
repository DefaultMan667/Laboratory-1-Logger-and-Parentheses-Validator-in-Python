from typing import Generic, Protocol, TypeVar, cast


T = TypeVar("T")


class QueueFullException(Exception):
    pass


class Queue(Protocol[T]):
    def enqueue(self, item: T) -> None: ...
    def dequeue(self) -> T: ...
    def size(self) -> int: ...
    def isEmpty(self) -> bool: ...
    def isFull(self) -> bool: ...


class CircularQueue(Generic[T]):
    def __init__(self, capacity: int):
        if capacity <= 0:
            raise ValueError("Queue capacity must be positive")
        self.items: list[T | None] = [None] * capacity
        self.capacity = capacity
        self.head = 0
        self.count = 0

    def enqueue(self, item: T) -> None:
        if self.isFull():
            raise QueueFullException("Circular queue is full")
        tail = (self.head + self.count) % self.capacity
        self.items[tail] = item
        self.count += 1

    def dequeue(self) -> T:
        if self.isEmpty():
            raise IndexError("Queue is empty")
        item = self.items[self.head]
        self.items[self.head] = None
        self.head = (self.head + 1) % self.capacity
        self.count -= 1
        return cast(T, item)

    def size(self) -> int:
        return self.count

    def isEmpty(self) -> bool:
        return self.count == 0

    def isFull(self) -> bool:
        return self.count == self.capacity


class Node(Generic[T]):
    def __init__(self, item: T):
        self.item = item
        self.next: Node[T] | None = None


class LinkedQueue(Generic[T]):
    def __init__(self):
        self.head: Node[T] | None = None
        self.tail: Node[T] | None = None
        self.count = 0

    def enqueue(self, item: T) -> None:
        node = Node(item)
        if self.tail is None:
            self.head = node
        else:
            self.tail.next = node
        self.tail = node
        self.count += 1

    def dequeue(self) -> T:
        if self.head is None:
            raise IndexError("Queue is empty")
        item = self.head.item
        self.head = self.head.next
        if self.head is None:
            self.tail = None
        self.count -= 1
        return item

    def size(self) -> int:
        return self.count

    def isEmpty(self) -> bool:
        return self.count == 0

    def isFull(self) -> bool:
        return False


class TwoStackQueue(Generic[T]):
    def __init__(self):
        self.incoming: list[T] = []
        self.outgoing: list[T] = []

    def enqueue(self, item: T) -> None:
        self.incoming.append(item)

    def dequeue(self) -> T:
        if self.isEmpty():
            raise IndexError("Queue is empty")
        if not self.outgoing:
            while self.incoming:
                self.outgoing.append(self.incoming.pop())
        return self.outgoing.pop()

    def size(self) -> int:
        return len(self.incoming) + len(self.outgoing)

    def isEmpty(self) -> bool:
        return self.size() == 0

    def isFull(self) -> bool:
        return False
