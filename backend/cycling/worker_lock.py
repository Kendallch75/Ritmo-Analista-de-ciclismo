"""Garantiza un trabajador por almacén y libera el bloqueo al terminar el proceso."""
from contextlib import contextmanager
import os

from django.conf import settings


@contextmanager
def exclusive_worker():
    path = settings.STORAGE / ".worker.lock"
    with path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError("Ya hay un procesador FIT activo para este almacenamiento.") from error
        yield
