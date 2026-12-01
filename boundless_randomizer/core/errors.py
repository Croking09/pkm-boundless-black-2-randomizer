"""Validation used by the randomizer and the ROM adapter."""


def require(ok, msg):
    if not ok:
        raise ValueError(msg)
