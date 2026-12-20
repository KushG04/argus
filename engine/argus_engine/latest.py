"""Single-producer, single-consumer handoff for replaceable frames."""
from threading import Condition


class Latest[T]:
    def __init__(self) -> None:
        self.condition = Condition()
        self.value: T | None = None
        self.closed = False

    def append(self, value: T) -> None:
        with self.condition:
            if not self.closed:
                self.value = value
                self.condition.notify()

    def clear(self) -> None:
        with self.condition:
            self.value = None

    def take(self, timeout: float) -> T | None:
        with self.condition:
            self.condition.wait_for(lambda: self.value is not None or self.closed, timeout)
            value, self.value = self.value, None
            return value

    def close(self) -> None:
        with self.condition:
            self.closed = True
            self.value = None
            self.condition.notify_all()
