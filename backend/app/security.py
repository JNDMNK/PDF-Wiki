"""Passwörter, Zufallswerte und Begrenzung der Versuche."""

import hashlib
import secrets
import threading
import time

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error

_hasher = PasswordHasher()
# Damit die Antwort bei unbekannten Namen genauso lange dauert.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

# Ohne leicht verwechselbare Zeichen (0/O, 1/I/L)
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        _hasher.verify(password_hash or _DUMMY_HASH, password)
    except Argon2Error:
        return False
    return password_hash is not None


def new_token() -> str:
    return secrets.token_urlsafe(32)


def digest(token: str) -> str:
    """Für Zufallswerte mit hoher Entropie. In der Datenbank steht nie der Wert selbst."""
    return hashlib.sha256(token.encode()).hexdigest()


def new_code(groups: int = 4) -> str:
    return "-".join(
        "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4)) for _ in range(groups)
    )


def normalize_code(code: str) -> str:
    return "".join(c for c in code.upper() if c.isalnum())


class RateLimiter:
    """Zählt Fehlversuche je Schlüssel in einem gleitenden Zeitfenster.

    Gesperrt wird immer nur vorübergehend und je Absender-Adresse, damit Fremde
    niemanden dauerhaft aussperren können.
    """

    def __init__(self, window_seconds: int = 900, clock=time.monotonic):
        self.window = window_seconds
        self.clock = clock
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str) -> list[float]:
        limit = self.clock() - self.window
        recent = [at for at in self._failures.get(key, []) if at > limit]
        if recent:
            self._failures[key] = recent
        else:
            self._failures.pop(key, None)
        return recent

    def blocked_for(self, limits: dict[str, int]) -> int:
        """Sekunden bis zum nächsten Versuch, 0 = erlaubt. limits: Schlüssel -> Höchstzahl."""
        with self._lock:
            wait = 0.0
            for key, maximum in limits.items():
                recent = self._recent(key)
                if len(recent) >= maximum:
                    wait = max(wait, recent[-maximum] + self.window - self.clock())
            return int(wait) + 1 if wait > 0 else 0

    def fail(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._failures.setdefault(key, []).append(self.clock())
            if len(self._failures) > 10_000:
                for key in list(self._failures):
                    self._recent(key)

    def reset(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._failures.pop(key, None)
