"""Decode Garmin FIT activity records without depending on Django."""
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import fitdecode

FIELDS = (
    "distance", "latitude", "longitude", "altitude", "speed", "heart_rate",
    "temperature", "power", "cadence",
)
SEMICIRCLE = 180 / 2**31


@dataclass
class FitActivity:
    records: list[dict[str, Any]]
    events: list[dict[str, Any]]
    laps: list[dict[str, Any]]
    sessions: list[dict[str, Any]]
    filename_type: str | None = None


def to_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.replace(tzinfo=value.tzinfo or timezone.utc).timestamp()
    if isinstance(value, (bytes, bytearray)):
        return value.hex()
    if isinstance(value, (list, tuple)):
        return [to_value(item) for item in value]
    return value


def read_fit(path: Path) -> FitActivity:
    activity = FitActivity([], [], [], [])
    try:
        with fitdecode.FitReader(path, check_crc=fitdecode.CrcCheck.RAISE,
                                 error_handling=fitdecode.ErrorHandling.RAISE) as fit:
            for record in fit:
                if not isinstance(record, fitdecode.FitDataMessage):
                    continue
                if record.name not in {"file_id", "record", "lap", "event", "session"}:
                    continue
                values = {field.name: to_value(field.value) for field in record.fields}
                if record.name == "file_id":
                    activity.filename_type = values.get("type")
                elif record.name == "record":
                    if values.get("timestamp") is None:
                        continue
                    lat, lon = values.get("position_lat"), values.get("position_long")
                    values["latitude"] = None if lat is None else lat * SEMICIRCLE
                    values["longitude"] = None if lon is None else lon * SEMICIRCLE
                    for field in ("altitude", "speed"):
                        enhanced = values.get("enhanced_" + field)
                        if enhanced is not None:
                            values[field] = enhanced
                    activity.records.append({"timestamp": values["timestamp"],
                                             **{f: values.get(f) for f in FIELDS}})
                elif record.name == "lap":
                    activity.laps.append(values)
                elif record.name == "session":
                    activity.sessions.append(values)
                elif values.get("event") == "timer" and values.get("timestamp") is not None:
                    activity.events.append(values)
    except (fitdecode.FitError, ValueError, OSError, EOFError) as error:
        raise ValueError("El archivo FIT es ilegible o su verificación CRC falló.") from error
    if activity.filename_type not in (None, "activity") or not activity.records:
        raise ValueError("El FIT debe contener registros de una actividad con fecha y hora.")
    return activity
