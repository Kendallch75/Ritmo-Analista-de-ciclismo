import struct

import pytest
from django.conf import settings
from fitdecode.utils import compute_crc


def sample_fit(*, cadence=False, power=False, heart=True, pause=False, irregular=False, length=240,
               start=1_080_000_000, watts=200):
    """Construye mensajes FIT binarios con CRC para probar importaciones."""

    def definition(local, global_number, fields):
        return struct.pack("<BBBH", 0x40 | local, 0, 0, global_number) + bytes([len(fields)]) + bytes(
            value for field in fields for value in field)

    def event(seconds, event_type):
        return struct.pack("<BIBB", 2, start + seconds, 0, event_type)

    file_id = definition(0, 0, [(0, 1, 0)]) + bytes([0, 4])
    fields = [(253, 4, 0x86), (0, 4, 0x85), (1, 4, 0x85), (2, 2, 0x84),
              (5, 4, 0x86), (6, 2, 0x84)]
    fields += [(3, 1, 2)] if heart else []
    fields += [(4, 1, 2)] if cadence else []
    fields += [(7, 2, 0x84)] if power else []
    data = file_id + definition(1, 20, fields)
    if pause:
        data += definition(2, 21, [(253, 4, 0x86), (0, 1, 0), (1, 1, 0)])
        data += event(0, 0) + event(60, 1) + event(90, 0)
    for i in range(length + 1):
        if irregular and i % 7 == 2:
            continue
        moving = i - (min(max(i - 60, 0), 30) if pause else 0)
        data += struct.pack("<BIiiHIH", 1, start + i, 111_000_000 + 600 * moving, -990_000_000,
                            3000 + moving, 500 * moving, 0 if pause and 60 <= i < 90 else 5000)
        if heart:
            data += bytes([145])
        if cadence:
            data += bytes([83])
        if power:
            data += struct.pack("<H", 0 if pause and 60 <= i < 90 else watts)
    content = struct.pack("<BBHI4s", 12, 0x20, 100, len(data), b".FIT") + data
    return content + struct.pack("<H", compute_crc(content))


@pytest.fixture
def fit_bytes():
    return sample_fit()


@pytest.fixture
def storage(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "STORAGE", tmp_path)
    return tmp_path
