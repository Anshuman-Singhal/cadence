# cadence

A seeded songwriting engine: real music theory, real compositions, zero
dependencies, zero API keys, zero models. Give it a seed and a mood and
it composes a complete song (chord progression, voice-led pads, bass,
melody, and drums) that sounds the same every time you play that seed,
and different for every other seed. Open the browser studio, press
Generate, press Play, and you are listening to rules, not a recording.

For the full picture (how the theory, melody walk, MIDI writer, and
studio fit together, and where the limits are), read
[DEEP-DIVE.md](DEEP-DIVE.md).

## What it does

- **Five moods, five musical personalities.** Hopeful (bright major),
  driving (fast mixolydian), melancholy (slow minor), dreamy (swung
  dorian), and groovy (pentatonic riffs). Each mood carries its own
  scale, progression template, tempo range, density, and swing.
- **A real theory engine (`cadence/theory.py`).** Scales are semitone
  intervals, chords are built by stacking scale degrees, and qualities
  and Roman numerals are derived from the intervals, so every chord is
  correct for its mode by construction, including the diminished chord
  in dorian and the flat seventh in mixolydian.
- **A composition engine (`cadence/compose.py`).** One seeded random
  generator drives everything, so output is fully reproducible. Melody
  is a stepwise walk over scale degrees with enforced rules: downbeats
  land on chord tones, phrases end on chord tones, no pitch repeats
  more than three times, and the range stays inside two octaves.
  Pads are voice-led bar to bar (octave shifts chosen to minimize
  movement), bass anchors roots and fifths, and drums put snares on
  beats 2 and 4 with mood-specific kick and hat patterns.
- **A MIDI writer from scratch (`cadence/midi.py`).** Standard MIDI
  File format 0, 480 ticks per quarter note, hand-encoded variable
  length quantities, tempo meta event, program changes, and paired
  note on/off events. The files open in any DAW or notation app.
- **A browser studio (`web/` + `cadence/server.py`).** A standard
  library HTTP server serves a single-page studio: seed, mood, key,
  tempo, and bar controls; a piano roll visualization; WebAudio
  playback synthesized live (no samples); and one-click MIDI download.
  The same composition JSON powers the CLI, the studio, and the MIDI
  file, so what you see is exactly what you hear.

## Why it matters

Most generative music demos are either a model call or a random note
generator dressed up as a song. This is the third option, and the
interesting one for a portfolio: a deterministic system whose output
you can reason about, test, and reproduce. The rules are the product.
A hiring manager can read the melody constraints, run the tests, change
one seed, and hear the difference immediately, with no account, key,
or install step in the way. It also shows the full loop a forward
deployed engineer lives in: a core engine with real domain rules, a
CLI for power users, a file format for interoperability, and a web UI
for everyone else, all from one codebase.

## How to run it

Requires Python 3.10 or newer. No packages to install, nothing to
download, works fully offline.

```bash
# full verification: tests, then three songs in three moods (under 30 seconds)
bash demo.sh

# tests only (13 tests)
python3 -m unittest discover -s tests -v

# compose one song to JSON and MIDI
python3 -m cadence compose --seed 42 --mood dreamy --out-json demo/song.json --out-midi demo/song.mid

# compose in a chosen key and tempo, 8 bars
python3 -m cadence compose --seed 7 --mood driving --key G --tempo 128 --bars 8

# browser studio at http://127.0.0.1:8000
python3 -m cadence serve --port 8000
```

Try these seeds in the studio to hear the range: seed 42 hopeful,
seed 42 melancholy (same seed, different mood, completely different
song), and seed 7 groovy. Every seed from 0 to 99999 is a new song.

## Project structure

```
cadence/
  theory.py    scales, chords, Roman numerals, voice leading (pure, no IO)
  compose.py   seeded composition: melody, bass, pads, drums, sections
  midi.py      Standard MIDI File writer, from scratch
  cli.py       compose and serve commands
  server.py    standard library HTTP server for the studio and API
web/
  index.html   studio controls and piano roll canvas
  app.js       WebAudio playback, no samples
  style.css
tests/
  test_cadence.py   13 tests: theory, determinism, melody rules, MIDI bytes
demo.sh        tests plus three composed songs
DEEP-DIVE.md   how the system works in detail, and its known limits
```

## What a recruiter should notice

First, determinism as a design choice: the same seed always produces
the same song, which makes the whole system testable instead of
vibes-based. Second, domain depth over API wrapping: the chord
qualities, voice leading, and melody constraints are real music theory
implemented from first principles, not fetched from a service. Third,
the delivery loop: one engine, three surfaces (CLI, MIDI file, browser
studio), each verified by tests and by a demo you can run in under a
minute.

## License

MIT. See LICENSE.
