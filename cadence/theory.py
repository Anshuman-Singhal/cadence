"""Music theory primitives for cadence.

Everything here is pure data and arithmetic: no IO, no randomness, no
dependencies. A scale is a list of semitone offsets from a tonic. A chord
is built by stacking scale degrees, so diatonic chords are correct for
every mode by construction, not by a lookup table of special cases.

Pitch representation: MIDI note numbers, where 60 is middle C (C4).
A scale degree is an integer that may run past the top of the scale;
degree 7 in a 7-note scale is the tonic an octave up.
"""

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_TO_PC = {name: i for i, name in enumerate(NOTE_NAMES)}

SCALES = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10],
    "pentatonic": [0, 2, 4, 7, 9],
}

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII"]


def tonic_base_midi(tonic):
    """MIDI number of the tonic in octave 4 (C4 = 60)."""
    return 60 + NOTE_TO_PC[tonic]


def degree_to_midi(tonic, scale, degree, octave_shift=0):
    """Convert a scale degree to a MIDI note.

    ``degree`` counts scale steps from the tonic, wrapping octaves.
    ``octave_shift`` moves the result by whole octaves.
    """
    intervals = SCALES[scale]
    steps = len(intervals)
    octave, step = divmod(degree, steps)
    return tonic_base_midi(tonic) + (octave + octave_shift) * 12 + intervals[step]


def degree_to_pc(tonic, scale, degree):
    """Pitch class (0-11) of a scale degree, for scale-membership checks."""
    intervals = SCALES[scale]
    return (NOTE_TO_PC[tonic] + intervals[degree % len(intervals)]) % 12


def chord_degrees(root_degree, seventh=False):
    """Scale degrees of a triad (plus seventh) built on ``root_degree``."""
    degrees = [root_degree, root_degree + 2, root_degree + 4]
    if seventh:
        degrees.append(root_degree + 6)
    return degrees


def chord_quality(tonic, scale, root_degree):
    """Return 'major', 'minor', or 'diminished' for a diatonic triad.

    The third and fifth are measured in semitones from the root, so the
    answer follows from the scale instead of a mode-specific table.
    """
    root = degree_to_midi(tonic, scale, root_degree)
    third = degree_to_midi(tonic, scale, root_degree + 2) - root
    fifth = degree_to_midi(tonic, scale, root_degree + 4) - root
    if third == 4 and fifth == 7:
        return "major"
    if third == 3 and fifth == 7:
        return "minor"
    if third == 3 and fifth == 6:
        return "diminished"
    return "major"  # unreachable for diatonic triads, kept for safety


def roman_numeral(tonic, scale, root_degree):
    """Roman numeral for a diatonic chord, e.g. 'vi' or 'vii°'."""
    quality = chord_quality(tonic, scale, root_degree)
    numeral = ROMAN[root_degree % 7]
    if quality == "minor":
        numeral = numeral.lower()
    elif quality == "diminished":
        numeral = numeral.lower() + "°"
    return numeral


def chord_notes(tonic, scale, root_degree, seventh=False):
    """MIDI notes of a chord, voiced in one octave above a low root."""
    return [degree_to_midi(tonic, scale, d, octave_shift=-1) for d in chord_degrees(root_degree, seventh)]


def voice_lead(previous, notes):
    """Shift ``notes`` by whole octaves to sit closest to ``previous``.

    Tries -12, 0, and +12 and keeps the shift with the smallest total
    movement, which is what keeps pad chords from jumping around.
    Candidates that would fall outside 48-84 are skipped, and if all
    three are skipped the notes are returned unshifted. When there is
    no previous voicing, the notes are also returned unshifted, exactly
    as ``chord_notes`` built them.
    """
    if previous is None:
        return notes
    best, best_cost = None, None
    for shift in (-12, 0, 12):
        candidate = [n + shift for n in notes]
        if min(candidate) < 48 or max(candidate) > 84:
            continue
        cost = sum(abs(a - b) for a, b in zip(candidate, previous))
        if best_cost is None or cost < best_cost:
            best, best_cost = candidate, cost
    return best if best is not None else notes


def note_name(midi):
    """Human-readable note name, e.g. 60 -> 'C4'."""
    return NOTE_NAMES[midi % 12] + str(midi // 12 - 1)
