from datetime import datetime
from enum import IntEnum
import json
from pathlib import Path
from typing import Protocol


class ConfigException(Exception):
    pass


class Config:
    def __init__(self, path: Path):
        self.folder = path.parent
        self.values: dict[str, str] = {}
        self.station_errors: list[str] = []
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, separator, value = line.partition("=")
            key = key.strip()
            if not separator or not key or key in self.values:
                reason = "repeated key" if separator and key in self.values else "expected key = value"
                error = f"Config line {number}: {reason} ({key!r})"
                if key.startswith("station."):
                    self.station_errors.append(error)
                    continue
                raise ConfigException(error)
            self.values[key] = value.strip()

    def get(self, key: str) -> str | None:
        return self.values.get(key)

    def getOr(self, key: str, default: str) -> str:
        return self.values.get(key, default)

    def __getitem__(self, key: str) -> str | None:
        return self.get(key)


class LogLevel(IntEnum):
    TRACE = 10
    INFO = 20
    WARN = 30
    ERROR = 40


class Sink(Protocol):
    def write(self, line: str) -> None: ...


class ConsoleSink:
    def write(self, line: str) -> None:
        print(line)


class FileSink:
    def __init__(self, path: Path):
        self.path = path

    def write(self, line: str) -> None:
        with self.path.open("a", encoding="utf-8") as file:
            file.write(line + "\n")


class MultiSink:
    def __init__(self, sinks: list[Sink]):
        self.sinks = sinks

    def write(self, line: str) -> None:
        for sink in self.sinks:
            sink.write(line)


class Formatter(Protocol):
    def format(self, level: LogLevel, name: str, message: str) -> str: ...


class PatternFormatter:
    def __init__(self, pattern: str):
        self.pattern = pattern

    def format(self, level: LogLevel, name: str, message: str) -> str:
        values = {
            "%t": datetime.now().strftime("%H:%M:%S"),
            "%l": level.name,
            "%n": name,
            "%m": message,
        }
        result = []
        index = 0
        while index < len(self.pattern):
            token = self.pattern[index:index + 2]
            if token in values:
                result.append(values[token])
                index += 2
            else:
                result.append(self.pattern[index])
                index += 1
        return "".join(result)


class JsonFormatter:
    def format(self, level: LogLevel, name: str, message: str) -> str:
        return json.dumps({
            "time": datetime.now().strftime("%H:%M:%S"),
            "level": level.name,
            "logger": name,
            "message": message,
        })


class Logger:
    def __init__(self, name: str, level: LogLevel, formatter: Formatter, sink: Sink):
        self.name = name
        self.level = level
        self.formatter = formatter
        self.sink = sink

    def log(self, level: LogLevel, message: str) -> None:
        if level >= self.level:
            line = self.formatter.format(level, self.name, message)
            self.sink.write(line)

    def trace(self, message: str) -> None:
        self.log(LogLevel.TRACE, message)

    def info(self, message: str) -> None:
        self.log(LogLevel.INFO, message)

    def warn(self, message: str) -> None:
        self.log(LogLevel.WARN, message)

    def error(self, message: str) -> None:
        self.log(LogLevel.ERROR, message)


class LoggerFactory:
    def __init__(self, config: Config):
        defaults = {
            "log.level": "INFO",
            "log.sinks": "console",
            "log.file": "app.log",
            "log.format": "pattern",
            "log.pattern": "[%l] %n: %m",
        }
        level_name = config.getOr("log.level", defaults["log.level"])
        try:
            self.level = LogLevel[level_name.upper()]
        except KeyError:
            raise ConfigException(f"Unknown log level: {level_name}") from None

        names = [name.strip() for name in config.getOr("log.sinks", defaults["log.sinks"]).split(",")]
        sinks: list[Sink] = []
        for name in names:
            if name == "console":
                sinks.append(ConsoleSink())
            elif name == "file":
                filename = config.getOr("log.file", defaults["log.file"])
                if not filename:
                    raise ConfigException("log.file cannot be empty")
                sinks.append(FileSink(config.folder / filename))
            else:
                raise ConfigException(f"Unknown log sink: {name!r}")
        self.sink = sinks[0] if len(sinks) == 1 else MultiSink(sinks)

        format_name = config.getOr("log.format", defaults["log.format"])
        if format_name == "pattern":
            self.formatter: Formatter = PatternFormatter(config.getOr("log.pattern", defaults["log.pattern"]))
        elif format_name == "json":
            self.formatter = JsonFormatter()
        else:
            raise ConfigException(f"Unknown log format: {format_name!r}")

        # Configuration notices remain visible even at level ERROR.
        notices = Logger("Config", LogLevel.WARN, self.formatter, self.sink)
        keys = ["log.level", "log.sinks", "log.format"]
        if "file" in names:
            keys.append("log.file")
        if format_name == "pattern":
            keys.append("log.pattern")
        for key in keys:
            if config[key] is None:
                notices.warn(f"{key} is missing. Using {defaults[key]}")

    def create(self, name: str) -> Logger:
        return Logger(name, self.level, self.formatter, self.sink)
