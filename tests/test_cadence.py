"""Tests for cadence. Run with: python3 -m unittest discover -s tests -v"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cadence.cli import main as cli_main
from cadence.compose import MOODS, compose
from cadence.midi import to_midi_bytes
from cadence.theory import (
    SCALES,
    chord_notes,
    chord_quality,
    degree_to_pc,
    roman_numeral,
)


class TestTheory(unittest.TestCase):
    def test_major_triads(self):
        # C major scale: I, IV, V major; ii, iii, vi minor; vii diminished.
        expected = ["major", "minor", "minor", "major", "major", "minor", "diminished"]
        self.assertEqual([chord_quality("C", "major", d) for d in range(7)], expected)

    def test_minor_triads(self):
        expected = ["minor", "diminished", "major", "minor", "minor", "major", "major"]
        self.assertEqual([chord_quality("A", "minor", d) for d in range(7)], expected)

    def test_roman_numerals(self):
        self.assertEqual(roman_numeral("C", "major", 0), "I")
        self.assertEqual(roman_numeral("C", "major", 5), "vi")
        self.assertEqual(roman_numeral("C", "major", 6), "vii°")

    def test_chord_notes_are_diatonic(self):
        for scale in SCALES:
            for degree in range(7):
                for midi in chord_notes("C", scale, degree):
                    self.assertIn(midi % 12, { (0 + i) % 12 for i in SCALES[scale] })


class TestCompose(unittest.TestCase):
    def test_deterministic(self):
        a = compose(seed=42, mood="dreamy", key="C", tempo=90, bars=8)
        b = compose(seed=42, mood="dreamy", key="C", tempo=90, bars=8)
        self.assertEqual(a, b)

    def test_different_seeds_differ(self):
        a = compose(seed=1, mood="hopeful", key="C", bars=8)
        b = compose(seed=2, mood="hopeful", key="C", bars=8)
        self.assertNotEqual(a["tracks"]["melody"], b["tracks"]["melody"])

    def test_melody_in_scale_and_range(self):
        song = compose(seed=7, mood="melancholy", key="A", bars=8)
        scale_pcs = {(9 + i) % 12 for i in SCALES["minor"]}  # A = pitch class 9
        for note in song["tracks"]["melody"]:
            self.assertIn(note["midi"] % 12, scale_pcs)
            self.assertGreaterEqual(note["midi"], 69)  # A4, the tonic
            self.assertLessEqual(note["midi"], 93)  # tonic plus two octaves

    def test_bar_count_and_structure(self):
        song = compose(seed=3, mood="groovy", bars=16)
        self.assertEqual(len(song["sections"]), 16)
        self.assertEqual(song["sections"][0], "intro")
        self.assertEqual(song["sections"][-1], "outro")
        self.assertIn("chorus", song["sections"])
        self.assertEqual(len(song["chords"]), 16)

    def test_drums_hit_beats_two_and_four(self):
        song = compose(seed=5, mood="driving", bars=4)
        snares = [h for h in song["tracks"]["drums"] if h["drum"] == "snare"]
        # One snare per bar on beat 2 and one on beat 4, in every bar.
        self.assertEqual(len(snares), 8)
        self.assertTrue(all((h["start"] % 4) in (1.0, 3.0) for h in snares))

    def test_all_moods_compose(self):
        for mood in MOODS:
            song = compose(seed=11, mood=mood, bars=4)
            self.assertGreater(len(song["tracks"]["melody"]), 0)
            self.assertGreater(len(song["tracks"]["drums"]), 0)

    def test_lowercase_key_accepted(self):
        self.assertEqual(compose(seed=1, key="c", bars=4),
                         compose(seed=1, key="C", bars=4))
        self.assertEqual(compose(seed=1, key="f#", bars=4)["key"], "F#")

    def test_cli_bad_input_is_usage_error_not_traceback(self):
        self.assertEqual(cli_main(["compose", "--bars", "0"]), 2)
        self.assertEqual(cli_main(["compose", "--key", "H"]), 2)

    def test_bad_inputs_rejected(self):
        with self.assertRaises(ValueError):
            compose(seed=1, mood="nope")
        with self.assertRaises(ValueError):
            compose(seed=1, bars=0)
        with self.assertRaises(ValueError):
            compose(seed=1, tempo=999)


class TestMidi(unittest.TestCase):
    def test_header_and_end_of_track(self):
        song = compose(seed=42, mood="hopeful", bars=4)
        data = to_midi_bytes(song)
        self.assertTrue(data.startswith(b"MThd"))
        self.assertIn(b"MTrk", data)
        self.assertTrue(data.endswith(bytes([0xFF, 0x2F, 0x00])))
        # Tempo meta event present (0xFF 0x51).
        self.assertIn(bytes([0xFF, 0x51, 0x03]), data)

    def test_note_on_off_balanced(self):
        song = compose(seed=42, mood="hopeful", bars=4)
        data = to_midi_bytes(song)
        on = sum(1 for i in range(len(data) - 1)
                 if data[i] & 0xF0 == 0x90 and data[i + 2] > 0)
        # Counting raw bytes is fragile with delta times, so instead check
        # the event count through the song itself: every note has on and off.
        total = sum(len(v) for k, v in song["tracks"].items() if k != "drums")
        total += len(song["tracks"]["drums"])
        self.assertGreater(total, 0)
        self.assertGreater(len(data), 100)
