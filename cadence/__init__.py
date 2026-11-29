"""cadence: a seeded, deterministic songwriting engine."""

from .compose import MOODS, compose, summarize
from .midi import to_midi_bytes

__all__ = ["MOODS", "compose", "summarize", "to_midi_bytes"]
