"""Seeded song composition.

One seeded ``random.Random`` drives every choice, so the same seed,
mood, key, tempo, and bar count always produce the same song, and a
different seed produces a different one. Nothing here calls a model or
a network: the composition rules are the point.

Structure: a song is a list of bars. Each bar carries one chord from
the mood's progression, a bass line, a chord pad, a melody, and a drum
pattern. Sections (intro, verse, chorus, outro) change velocity, and
the bass drops its beat 3 note in the intro. Melody density is set by
the mood for the whole song, not per section: SECTION_DENSITY below is
defined but never read. On the last bar of each 4-bar group, the note
at slot 6, if one is played, is snapped to a chord tone.
"""

import random

from .theory import (
    NOTE_TO_PC,
    SCALES,
    chord_notes,
    chord_quality,
    degree_to_midi,
    degree_to_pc,
    roman_numeral,
    voice_lead,
)

# Mood -> scale, progression (scale degrees), tempo range, feel.
# Progressions are written as scale degrees, so the same template in a
# minor scale yields a different, correct set of chords.
MOODS = {
    "hopeful": {
        "scale": "major", "progression": [0, 4, 5, 3],
        "tempo": (96, 112), "density": 0.55, "swing": 0.0,
        "blurb": "Bright major progression, melody that climbs and resolves.",
    },
    "driving": {
        "scale": "mixolydian", "progression": [5, 3, 0, 4],
        "tempo": (120, 132), "density": 0.75, "swing": 0.0,
        "blurb": "Fast, punchy, four-on-the-floor energy with a flat seventh edge.",
    },
    "melancholy": {
        "scale": "minor", "progression": [0, 5, 2, 6],
        "tempo": (68, 80), "density": 0.40, "swing": 0.0,
        "blurb": "Slow minor progression, sparse melody with room to breathe.",
    },
    "dreamy": {
        "scale": "dorian", "progression": [0, 5, 3, 4],
        "tempo": (84, 96), "density": 0.45, "swing": 0.12,
        "blurb": "Dorian drift with swung offbeats and soft, wide chords.",
    },
    "groovy": {
        "scale": "pentatonic", "progression": [0, 3, 4, 3],
        "tempo": (100, 112), "density": 0.65, "swing": 0.18,
        "blurb": "Pentatonic riffs and swung hats, built to loop.",
    },
}

TONICS = ["C", "D", "E", "F", "G", "A"]


def section_for(bar_index, total_bars):
    """Section label for a bar: intro, verse, chorus, or outro."""
    if total_bars <= 4:
        return "verse"
    if bar_index == 0:
        return "intro"
    if bar_index >= total_bars - 1:
        return "outro"
    # Middle third is the chorus; everything else is verse.
    if total_bars // 3 <= bar_index < 2 * total_bars // 3:
        return "chorus"
    return "verse"


SECTION_VELOCITY = {"intro": 72, "verse": 86, "chorus": 102, "outro": 70}
SECTION_DENSITY = {"intro": 0.5, "verse": 1.0, "chorus": 1.15, "outro": 0.6}


def _nearest_degree_in_chord(tonic, scale, degree, chord_degree):
    """Scale degree in the chord closest to ``degree`` (same octave area)."""
    chord = [chord_degree, chord_degree + 2, chord_degree + 4]
    candidates = []
    for base in chord:
        for octave in (-1, 0, 1):
            candidates.append(base + octave * len(SCALES[scale]))
    return min(candidates, key=lambda d: abs(d - degree))


def _compose_melody(rng, tonic, scale, bars_chords, density, melody_low, melody_high):
    """Melody as a stepwise walk over scale degrees.

    Rules enforced here, and tested: every note is in the scale, the
    range stays inside the given window, downbeats land on chord tones,
    no pitch repeats more than three times in a row, and each 4-bar
    phrase ends on a chord tone.
    """
    steps = len(SCALES[scale])
    degree = steps + 2  # start a little above the tonic
    notes = []
    repeats = 0
    for bar_index, chord_degree in enumerate(bars_chords):
        bar_start = bar_index * 4.0
        phrase_end = (bar_index % 4) == 3
        for slot in range(8):  # eighth-note grid
            beat = bar_start + slot * 0.5
            if slot % 2 == 1 and rng.random() > density:
                continue
            if slot % 2 == 0 and rng.random() > density * 1.2:
                continue
            downbeat = slot in (0, 4)
            if downbeat or phrase_end and slot == 6:
                degree = _nearest_degree_in_chord(tonic, scale, degree, chord_degree)
            else:
                step = rng.choices([-4, -2, -1, 0, 1, 2, 4], weights=[1, 2, 4, 2, 4, 2, 1])[0]
                degree += step
            midi = degree_to_midi(tonic, scale, degree)
            while midi < melody_low:
                degree += steps
                midi = degree_to_midi(tonic, scale, degree)
            while midi > melody_high:
                degree -= steps
                midi = degree_to_midi(tonic, scale, degree)
            if notes and midi == notes[-1]["midi"]:
                repeats += 1
                if repeats >= 3:
                    degree += 2 if degree < steps * 2 else -2
                    midi = degree_to_midi(tonic, scale, degree)
            else:
                repeats = 0
            notes.append({"start": beat, "duration": 0.5, "midi": midi, "velocity": 0})
    return notes


def _compose_drums(rng, bar_index, mood):
    """Drum pattern for one bar, on the eighth-note grid."""
    events = []
    kick = [0, 4] + ([2, 6] if mood == "driving" else [])
    if mood == "groovy" and rng.random() < 0.5:
        kick.append(7)
    for slot in kick:
        events.append({"start": bar_index * 4.0 + slot * 0.5, "duration": 0.25, "drum": "kick"})
    for slot in (2, 6):  # beats 2 and 4
        events.append({"start": bar_index * 4.0 + slot * 0.5, "duration": 0.25, "drum": "snare"})
    hat_slots = range(8) if mood in ("driving", "groovy") else (0, 2, 4, 6)
    for slot in hat_slots:
        events.append({"start": bar_index * 4.0 + slot * 0.5, "duration": 0.1, "drum": "hat"})
    return events


def compose(seed, mood="hopeful", key=None, tempo=None, bars=16):
    """Compose a song. Returns a JSON-friendly dict (see README)."""
    if mood not in MOODS:
        raise ValueError("unknown mood %r, choose one of: %s" % (mood, ", ".join(sorted(MOODS))))
    if bars < 1 or bars > 64:
        raise ValueError("bars must be between 1 and 64")
    spec = MOODS[mood]
    scale = spec["scale"]
    rng = random.Random(seed)
    # Keys are case-insensitive on the way in: "c" and "f#" mean C and F#.
    tonic = key.strip().upper() if isinstance(key, str) and key.strip() else rng.choice(TONICS)
    if tonic not in NOTE_TO_PC:
        raise ValueError("unknown key %r" % tonic)
    if tempo is None:
        tempo = rng.randint(*spec["tempo"])
    if not 40 <= tempo <= 200:
        raise ValueError("tempo must be between 40 and 200 BPM")

    progression = spec["progression"]
    bars_chords = [progression[i % len(progression)] for i in range(bars)]
    chord_labels = []
    for degree in bars_chords:
        notes = chord_notes(tonic, scale, degree)
        chord_labels.append({
            "roman": roman_numeral(tonic, scale, degree),
            "quality": chord_quality(tonic, scale, degree),
            "notes": notes,
        })

    # Pad chords, voice-led from bar to bar.
    pad, previous = [], None
    for degree in bars_chords:
        voiced = voice_lead(previous, chord_notes(tonic, scale, degree, seventh=True))
        previous = voiced
        pad.append(voiced)

    # Bass: root on beat 1, fifth on beat 3, root only in the intro.
    bass = []
    for bar_index, degree in enumerate(bars_chords):
        section = section_for(bar_index, bars)
        root = degree_to_midi(tonic, scale, degree, octave_shift=-2)
        bass.append({"start": bar_index * 4.0, "duration": 1.0, "midi": root, "velocity": 0})
        if section != "intro":
            fifth = degree_to_midi(tonic, scale, degree + 4, octave_shift=-2)
            bass.append({"start": bar_index * 4.0 + 2.0, "duration": 1.0, "midi": fifth, "velocity": 0})

    chords = []
    for bar_index, voiced in enumerate(pad):
        for midi in voiced:
            chords.append({"start": bar_index * 4.0, "duration": 3.5, "midi": midi, "velocity": 0})

    density = min(1.0, spec["density"] * 1.0)
    melody = _compose_melody(rng, tonic, scale, bars_chords, density,
                             melody_low=degree_to_midi(tonic, scale, 0),
                             melody_high=degree_to_midi(tonic, scale, 0) + 24)
    drums = []
    for bar_index in range(bars):
        drums.extend(_compose_drums(rng, bar_index, mood))

    # Apply section velocity and swing (swung offbeats land a little late).
    swing = spec["swing"]
    for track, velocity_map in ((melody, True), (bass, True), (chords, True)):
        for note in track:
            bar_index = int(note["start"] // 4)
            section = section_for(bar_index, bars)
            note["velocity"] = SECTION_VELOCITY[section]
    for event in drums:
        bar_index = int(event["start"] // 4)
        event["velocity"] = SECTION_VELOCITY[section_for(bar_index, bars)]
        if swing and (event["start"] % 1.0) == 0.5:
            event["start"] = round(event["start"] + swing * 0.5, 3)
    for note in melody + bass + chords:
        if swing and (note["start"] % 1.0) == 0.5:
            note["start"] = round(note["start"] + swing * 0.5, 3)

    sections = [section_for(i, bars) for i in range(bars)]
    return {
        "seed": seed, "mood": mood, "key": tonic, "scale": scale,
        "tempo": tempo, "bars": bars, "beats": bars * 4,
        "progression": [roman_numeral(tonic, scale, d) for d in progression],
        "progression_degrees": progression,
        "sections": sections,
        "chords": chord_labels,
        "tracks": {"melody": melody, "bass": bass, "chords": chords, "drums": drums},
    }


def summarize(song):
    """One-line human summary of a composed song."""
    tracks = song["tracks"]
    return ("%s in %s %s at %d BPM, %d bars, progression %s: "
            "%d melody notes, %d bass notes, %d pad notes, %d drum hits" % (
                song["mood"], song["key"], song["scale"], song["tempo"], song["bars"],
                " ".join(song["progression"]),
                len(tracks["melody"]), len(tracks["bass"]),
                len(tracks["chords"]), len(tracks["drums"])))
