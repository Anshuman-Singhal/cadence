# cadence, in depth

This file explains how cadence actually works, down to the choices a
reader would need to change the behaviour on purpose. The README is
the short version. Everything below traces to the code in `cadence/`,
`web/`, and `tests/`. Where the code has a gap or a dead knob, this
file says so instead of smoothing it over.

## What it is, and why it is built this way

cadence composes a short song from five inputs: a seed, a mood, and
optional key, tempo, and bar count. The output is a plain Python dict
that can be written as JSON, encoded as a Standard MIDI File, or
played in a browser studio. The same dict feeds all three surfaces,
so there is no second composition path to drift out of sync.

There is no model, no sample library, and no third party package.
Python 3.10 or newer and its standard library are the whole install.
That was a deliberate trade. A model call would give more varied
output and no way to test it exactly. Rules give less variety and a
hard guarantee: the same inputs produce the same song, byte for byte
in JSON and MIDI, on any machine. That guarantee is what the tests
stand on, and it is why the seed is the main control.

Time inside a song is measured in beats, as floats. A bar is 4 beats.
A note has a `start` in beats from the top of the song, a `duration`
in beats, and a pitch as a MIDI note number, where 60 is middle C.
Nothing in the core works in seconds. Seconds only appear at the
edges: the MIDI writer converts beats to ticks, and the browser
converts beats to seconds using the tempo.

## Component map

| File | Job |
| --- | --- |
| `cadence/theory.py` | Pure theory. Scales, degrees, chords, Roman numerals, voice leading. No IO, no randomness. |
| `cadence/compose.py` | The composer. Mood table, section layout, melody, bass, pads, drums, velocity and swing. Owns the one seeded random generator. |
| `cadence/midi.py` | Turns a song dict into Standard MIDI File bytes, format 0, by hand. |
| `cadence/cli.py` | Argument parsing for the `compose` and `serve` commands. |
| `cadence/server.py` | Standard library HTTP server: static studio files plus `/api/compose` and `/api/midi`. |
| `cadence/__init__.py` | Re-exports `MOODS`, `compose`, `summarize`, and `to_midi_bytes`. |
| `cadence/__main__.py` | Lets `python3 -m cadence` call `cli.main()`. |
| `web/index.html` | Studio page: controls, summary lines, piano roll canvas. |
| `web/app.js` | Fetches a song, draws the piano roll, synthesises playback with WebAudio, triggers the MIDI download. |
| `web/style.css` | Studio styling only. |
| `tests/test_cadence.py` | 13 unittest tests: theory, composition, MIDI bytes. |
| `demo.sh` | Runs the tests, then composes seed 42 in three moods into `demo/`. |
| `demo/` | Checked in sample output for seed 42: hopeful, melancholy, and groovy, as `.json` and `.mid`. |

The dependency direction is one way. `theory` knows nothing about
songs. `compose` uses `theory`. `midi`, `cli`, and `server` use
`compose`. The web page knows only the HTTP API and the JSON shape.

## The song dict

`compose()` in `compose.py` returns this shape:

```text
seed, mood, key, scale, tempo, bars, beats (= bars * 4)
progression            Roman numerals for one cycle, e.g. ["I", "V", "vi", "IV"]
progression_degrees    the same cycle as scale degrees, e.g. [0, 4, 5, 3]
sections               one label per bar: intro, verse, chorus, or outro
chords                 one entry per bar: {roman, quality, notes}
tracks.melody          [{start, duration, midi, velocity}]
tracks.bass            [{start, duration, midi, velocity}]
tracks.chords          [{start, duration, midi, velocity}]   the pad notes
tracks.drums           [{start, duration, drum, velocity}]    drum is kick, snare, or hat
```

Watch the name collision: `song["chords"]` is the per bar chord
labels, while `song["tracks"]["chords"]` is the pad notes that sound.
Starts and durations are in beats. Velocities start as 0 in the track
builders and are filled in later from the section map, so a track
builder never decides loudness.

There is no stored state anywhere else. The server keeps nothing
between requests, the CLI keeps nothing between runs, and nothing is
written to disk unless the caller passes `--out-json` or `--out-midi`
(or downloads MIDI from the studio). A song exists only as the dict,
and whatever files someone chose to write from it.

## Theory: degrees first, pitches second

`theory.py` works in scale degrees and converts to MIDI numbers at
the last step. That choice does most of the correctness work.

A scale is a list of semitone offsets from the tonic:

```text
major       [0, 2, 4, 5, 7, 9, 11]
minor       [0, 2, 3, 5, 7, 8, 10]
dorian      [0, 2, 3, 5, 7, 9, 10]
mixolydian  [0, 2, 4, 5, 7, 9, 10]
pentatonic  [0, 2, 4, 7, 9]
```

`degree_to_midi(tonic, scale, degree, octave_shift)` turns a degree
into a note with `divmod(degree, len(scale))`: the quotient is the
octave, the remainder picks the interval. Degrees are not clamped to
one octave. Degree 7 in a seven note scale is the tonic an octave up,
and degrees can run below 0 the same way, which is how the bass and
the pad voicings reach lower octaves through `octave_shift`.

A chord is stacked thirds in degree space: `chord_degrees` returns
the root, root + 2, and root + 4, plus root + 6 when a seventh is
asked for. Because the stack is built inside the scale, a chord is
diatonic by construction in every scale, including pentatonic, where
stacking five note scale degrees gives different intervals than it
does in a seven note scale.

Quality is measured, not looked up. `chord_quality` builds the root,
third, and fifth as MIDI numbers and reads the gaps: 4 and 7
semitones is major, 3 and 7 is minor, 3 and 6 is diminished. Any
other pair falls through to `"major"`; the code marks that branch
unreachable for diatonic triads and keeps it only as a safety net.

`roman_numeral` takes `ROMAN[root_degree % 7]`, lowercases it for
minor, and lowercases it and adds a degree sign for diminished. Note
the assumption baked in there: the numeral list has seven entries.
For pentatonic chords the numeral is the closest seven note label for
that degree, which is a naming convenience, not a claim about how a
pentatonic chord would be analysed on paper.

`chord_notes` voices a chord one octave below the octave 4 tonic
(`octave_shift=-1`). Pads then pass through `voice_lead`:

- Bar 1 has no previous voicing, so its notes are used as built.
- For each later bar, the new chord is tried shifted by -12, 0, and
  +12 semitones.
- A shift is skipped if any note would fall outside MIDI 48 to 84.
- The cost of a shift is the sum of absolute movement per note,
  paired in order against the previous voicing. The cheapest wins.
- If all three shifts are skipped, the unshifted notes are used.

This is a greedy, local choice. It never looks ahead, and it moves
the whole chord by one octave offset rather than moving single
notes. That keeps pads from jumping, at the cost of never finding a
closer voicing that would need one note moved on its own.

Note names use sharps only. `NOTE_NAMES` has no flats, so a key is
spelled as F sharp, never G flat.

## Moods

A mood is one row in the `MOODS` dict in `compose.py`. It bundles
everything that makes the output feel different:

| Mood | Scale | Progression (degrees) | Tempo (BPM) | Density | Swing |
| --- | --- | --- | --- | --- | --- |
| hopeful | major | 0, 4, 5, 3 | 96 to 112 | 0.55 | 0.0 |
| driving | mixolydian | 5, 3, 0, 4 | 120 to 132 | 0.75 | 0.0 |
| melancholy | minor | 0, 5, 2, 6 | 68 to 80 | 0.40 | 0.0 |
| dreamy | dorian | 0, 5, 3, 4 | 84 to 96 | 0.45 | 0.12 |
| groovy | pentatonic | 0, 3, 4, 3 | 100 to 112 | 0.65 | 0.18 |

Progressions are degrees, not chord names, so the same row shape in
a minor scale produces a different, still diatonic, set of chords.
In C major the hopeful cycle reads I, V, vi, IV. The progression is a
four chord loop: bar `i` takes `progression[i % 4]`, however many
bars were requested. It never changes for a chorus or an outro.

Density is the chance that a melody slot is played, covered below.
Swing shifts offbeat notes late, also covered below. Tempo is a
range: if the caller does not fix a tempo, one is drawn from it.

## One full run, in order

`compose(seed, mood, key, tempo, bars)` does this, in this order:

1. Validate. Unknown mood, bars outside 1 to 64, an unknown key, or a
   tempo outside 40 to 200 BPM raises `ValueError`. The CLI lets that
   error surface; the server turns it into an HTTP 400 with the
   message as plain text.
2. Create `rng = random.Random(seed)`. Every random choice in the
   run comes from this one generator, in a fixed order.
3. Pick the tonic: the caller's key, or `rng.choice(TONICS)` where
   `TONICS` is C, D, E, F, G, A. Then pick the tempo: the caller's,
   or `rng.randint` inside the mood range.
4. Lay out the chords: one progression degree per bar, the per bar
   labels from `roman_numeral` and `chord_quality`, and the pad
   voicings from `chord_notes` with sevenths, voice led bar to bar.
5. Build the bass, then flatten the pad voicings into pad notes of
   3.5 beats each, starting on each bar line.
6. Build the melody with `_compose_melody`, using the mood density.
7. Build the drums, one bar at a time with `_compose_drums`.
8. Fill in velocities from the section of each note's bar, then apply
   swing to any note or drum hit whose start falls on a half beat.
9. Return the dict, with the per bar section list attached.

The order in step 2 and 3 matters more than it looks. Drawing the key
and tempo consumes random numbers before the melody walk starts. So
seed 42 with the key left to the seed is not the same song as seed 42
with that same resulting key typed in by hand: the melody walk starts
from a different point in the random sequence. Determinism means
same inputs, same song. It does not mean the seed alone fixes the
song independent of the other inputs.

`section_for(bar_index, total_bars)` assigns sections:

- 4 bars or fewer: every bar is verse. Short songs have no intro or
  outro at all.
- Otherwise bar 0 is intro and the last bar is outro.
- The middle third is chorus: bars from `total // 3` up to but not
  including `2 * total // 3`. For 16 bars that is bars 5 to 9.
- Everything else is verse.

Sections control exactly two things in the current code. Velocity,
through `SECTION_VELOCITY` (intro 72, verse 86, chorus 102, outro
70), applied to every track including drums. And the bass, which
plays only its root note in the intro. Sections do not change the
progression, the drum pattern, or the melody density.
`SECTION_DENSITY` sits next to `SECTION_VELOCITY` in the source and
looks like it should do the third job, but nothing reads it. Tuning
it changes nothing.

## Melody: a walk with four rules

`_compose_melody` walks one scale degree at a time over an eighth
note grid: 8 slots per bar, each 0.5 beats, each played note lasting
0.5 beats. There are no other durations in the melody, and no
sixteenth notes or triplets anywhere in the system.

For each slot:

1. Density gate. Odd slots (the offbeats) are skipped when
   `rng.random()` is over the mood density. Even slots are skipped
   when the draw is over `density * 1.2`, so onbeats survive more
   often. A skipped slot is a rest; nothing is emitted.
2. Chord tone snap. Slots 0 and 4 (beats 1 and 3) are downbeats. If
   the slot is played, the current degree is replaced by the nearest
   chord degree, found by `_nearest_degree_in_chord`: the chord's
   three degrees are tried in the octave below, the same octave area,
   and the octave above (in scale degree steps), and the closest to
   the current degree wins. On the fourth bar of each four bar group
   (`bar_index % 4 == 3`), slot 6 gets the same snap, which is the
   phrase ending behaviour the README mentions. It is slot 6, beat 4,
   not the very last slot, and it only applies if that slot passed
   the density gate.
3. Step. Every other played slot moves by a weighted random step in
   degrees: -4, -2, -1, 0, 1, 2, 4 with weights 1, 2, 4, 2, 4, 2, 1.
   Single steps are the most likely, leaps of 4 are rare, and nothing
   larger is possible in one slot.
4. Range clamp. The melody window is the tonic at degree 0 up to that
   tonic plus 24 semitones. If the note falls below or above, the
   degree moves by a whole scale length (one octave in degree terms)
   until it is back inside. The clamp runs after the snap and the
   step, so a snapped chord tone can also be clamped.
5. Repeat guard. If the pitch matches the previous melody note, a
   counter grows. At three repeats in a row, the degree moves by +2,
   or -2 when the degree is already at or above two scale lengths,
   and the pitch is recomputed. That recomputed pitch is not range
   clamped again in this code path, which is a small rough edge: it
   follows a +2 or -2 degree step from an in range note, so in
   practice it stays close, but the guarantee is looser here than in
   step 4.

The walk starts at degree `len(scale) + 2`, a little above the tonic
an octave up. Starting degree, step weights, and the snap rules are
the whole melodic character. There is no motif memory: the walk does
not repeat an earlier phrase on purpose, and nothing checks the
melody against the bass beyond sharing the same chord per bar.

## Bass, pads, and drums

Bass is the simplest track. Per bar: the chord root at beat 0, played
for 1 beat, two octaves below the octave 4 tonic (`octave_shift=-2`
on the root degree). Outside the intro, the fifth (root degree + 4)
at beat 2, also 1 beat. That is it: no passing notes, no rhythm
variation, no octave pops.

Pads are the voice led seventh chords from the theory step, one chord
per bar, each note lasting 3.5 beats. The half beat gap before the
next bar is the only separation between pad chords.

Drums are built per bar on the same eighth note grid:

- Kick on slots 0 and 4 for every mood. Driving adds slots 2 and 6,
  which makes it four on the floor. Groovy adds slot 7 with a 0.5
  chance per bar, drawn from the shared generator.
- Snare on slots 2 and 6, beats 2 and 4, for every mood, no
  exceptions. The tests pin this down.
- Hats on every eighth note for driving and groovy, and on quarter
  notes (slots 0, 2, 4, 6) for the other three moods.
- Durations: kick and snare 0.25 beats, hat 0.1 beats. These matter
  for the MIDI file; the browser ignores drum durations and uses its
  own envelopes.

## Velocity and swing, applied last

Velocity and swing are a post pass over finished tracks, not part of
the track builders. Every pitched note and drum hit gets the velocity
of its bar's section, overwriting the placeholder 0. Then, if the
mood has swing, any event whose start has a fractional part of
exactly 0.5 beats moves later by `swing * 0.5` beats, rounded to 3
decimals: 0.06 beats late in dreamy, 0.09 in groovy. Only offbeat
eighth notes qualify, since those are the only events that start on
a half beat. Pad chords and beat 1 bass notes never move.

## The MIDI writer

`to_midi_bytes(song)` in `midi.py` serialises the dict:

- Header: `MThd`, format 0, one track, 480 ticks per quarter note.
- Every note and drum hit becomes a note on and a note off. Pitched
  tracks use channels 0, 1, and 2 for melody, bass, and chords.
  Drums use channel 9, the General MIDI drum channel, with kick,
  snare, and hat mapped to notes 36, 38, and 42.
- Program changes are written once at tick 0: channel 0 program 0
  (acoustic grand piano), channel 1 program 33 (fingered bass),
  channel 2 program 88. There is no program for the drum channel.
- A tempo meta event (`FF 51 03`) at tick 0 carries microseconds per
  quarter note, `int(60_000_000 / tempo)`. Integer truncation means
  the stored tempo can be a fraction of a BPM off the requested one.
- Events are collected as `(tick, order, bytes)` where order is a
  running counter, then sorted by tick and order, so events at the
  same tick keep the order they were created in: tracks in channel
  map order, notes in track order, each note on before its own off.
  Delta times between events are encoded as variable length
  quantities by `_vlq`. Every event writes its full status byte;
  running status is not used, which costs a few bytes and removes a
  class of encoding mistakes.
- The track ends with the end of track meta event (`FF 2F 00`).

Two consequences worth knowing. First, swung notes land off the tick
grid in a small way: a 0.06 beat shift is 28.8 ticks, rounded to 29
by `_beat_to_tick`. Second, there is no title, no time signature meta
event, and no track name. Players assume 4/4, which happens to be the
only metre cadence writes, but the file does not say so.

## The browser studio

`server.py` is a `ThreadingHTTPServer` with a handler based on
`SimpleHTTPRequestHandler`, rooted at the `web/` folder. Requests to
`/api/compose` and `/api/midi` are intercepted first; everything else
falls through to static file serving. Both API endpoints share
`_song_from_query`, which parses seed, mood, key, tempo, and bars
from the query string with the same defaults as the CLI (seed 42,
hopeful, 16 bars, key and tempo left to the composer). A `ValueError`
from parsing or from `compose` becomes a 400. `/api/midi` recomposes
the song from the query and sends the bytes as `audio/midi` with the
filename `cadence-<seed>.mid`. Request logging is silenced.

`web/app.js` does three jobs:

- Fetch. `generate()` calls `/api/compose` with the control values,
  writes the summary and progression lines, enables Play and
  Download, stops any current playback, and draws the roll. It runs
  once on page load. The Random seed button picks an integer from 0
  to 99999 and regenerates.
- Draw. `drawRoll()` scales the canvas to the song: x is beats over
  the full width, y is pitch scaled between the lowest and highest
  pitched note in this song (melody, bass, and pads together), with
  bar lines every 4 beats. Pitched notes are 8 pixel high rectangles
  in one colour per track. Drum hits are red dots in a strip at the
  bottom. There is no playhead and no scrolling.
- Play. Playback schedules every note up front against
  `audioCtx.currentTime + 0.1`. Melody is a triangle oscillator, bass
  and pads are sine oscillators, pads at half velocity. Frequency is
  `440 * 2 ** ((midi - 69) / 12)`. Envelopes attack in 0.01 seconds
  and decay exponentially to 0.001 over the note duration. The kick
  is a sine that drops from 150 Hz to 45 Hz. Snare and hat are noise
  through filters, bandpass at 1800 Hz for snare and highpass at
  6000 Hz for hat, with shorter decays for hats. Play toggles to
  Stop; a timer stops playback just after the last beat.

One honest detail about playback determinism: the composed notes are
deterministic, but the noise buffer behind snare and hat is built
with `Math.random()` in the browser, per hit. Two plays of the same
seed have the same pitches, timing, and velocities, and slightly
different drum noise. The MIDI file has no such variation.

The studio controls are narrower than the engine. The key select
offers only C, D, E, F, G, A, or from seed, and bars only 8, 16, or
32. The CLI and the API accept any key in `NOTE_TO_PC` (including
sharps and B), any bar count from 1 to 64, and any integer seed.

## Tests: what they prove, and what they do not

Run them with `python3 -m unittest discover -s tests -v`. 13 tests,
all passing at the time of writing, in three groups.

Theory (4 tests): the chord qualities of all seven degrees in C major
and in A minor match the textbook lists; Roman numerals for I, vi,
and vii diminished in C major; and every chord note, for every scale
and degrees 0 to 6 in C, has a pitch class inside that scale.

Composition (7 tests): the same inputs compose to equal dicts, and
seeds 1 and 2 give different melodies. One melody (seed 7, melancholy,
A minor, 8 bars) is checked note by note for scale membership and for
the range window of tonic to tonic plus two octaves. A 16 bar groovy
song has 16 sections, an intro first, an outro last, a chorus
somewhere, and 16 per bar chord entries. A 4 bar driving song has
exactly 8 snares, all on beats 2 and 4. Every mood composes a non
empty melody and drum track at 4 bars. Bad mood, 0 bars, and tempo
999 each raise `ValueError`.

MIDI (2 tests): the bytes start with `MThd`, contain `MTrk`, end with
the end of track bytes, and contain the tempo meta event header. The
second test is weaker than its name. `test_note_on_off_balanced`
counts note on bytes into a variable and then never asserts on it,
as its own comment admits raw byte counting is fragile. What it
actually asserts is that the song has notes and the file is over 100
bytes. So note on and note off pairing is guaranteed by how
`to_midi_bytes` is written (every event creates both, in one loop),
not by a test that decodes the file.

What no test covers: `voice_lead` directly, swing shifting, the bass
pattern, pad durations, the repeat guard, downbeat snapping as its
own assertion (it is implied by scale membership, not checked against
chord tones), the CLI, the server endpoints, and anything in the web
page. There is also no listening test, and there cannot be one: the
tests prove the songs obey the written rules, not that a given seed
sounds good. Plenty of seeds sound plain. That is the cost of a fixed
rule set with no selection step on top.

## Running it

```bash
bash demo.sh
python3 -m unittest discover -s tests -v
python3 -m cadence compose --seed 42 --mood dreamy --out-json demo/song.json --out-midi demo/song.mid
python3 -m cadence compose --seed 7 --mood driving --key G --tempo 128 --bars 8
python3 -m cadence serve --port 8000
```

`demo.sh` is the fastest check: tests, then seed 42 as hopeful,
melancholy, and groovy, written into `demo/`. The studio runs at
http://127.0.0.1:8000 by default. `serve` also takes `--host`.

As a library, `from cadence import compose, to_midi_bytes` is the
intended entry point. `summarize(song)` returns the one line summary
the CLI prints.

## Extending it

Add a mood: add one entry to `MOODS` in `compose.py` with a scale
name that exists in `SCALES`, a progression as degrees, a tempo
range, a density between 0 and 1, a swing value, and a blurb. The CLI
picks it up automatically, since its choices come from `MOODS`, and
so does `test_all_moods_compose`. The studio does not: the mood
select in `web/index.html` is a hard coded list, so add an option
there too, or the new mood is CLI and API only.

Add a scale: add its semitone list to `SCALES` in `theory.py`. Chord
building, quality, and degree conversion work for any length. Two
things to check by hand: `roman_numeral` indexes a seven entry list
with the degree modulo 7, so numerals for a scale that is not seven
notes are approximate, and the melody range clamp moves by the new
scale length, which is still one octave in degree terms.

Add a drum sound: three places must agree. The pattern in
`_compose_drums`, a General MIDI note for it in `DRUM_MAP` in
`midi.py`, and a branch in the `drum()` function in `web/app.js`
(filter type and frequency, or a tone). Miss the third and the studio
plays it as a hat like noise by default path; miss the second and
the MIDI writer raises `KeyError`.

Add a track: add the builder output to the `tracks` dict in
`compose`, give it a channel in `CHANNELS` in `midi.py` and a program
in `PROGRAMS` if it is pitched, and add a playback loop and a colour
in `web/app.js`. Velocity and swing post passes iterate named tracks
in `compose`, so add the new track to those loops as well, or it will
keep velocity 0 and never swing.

Change the sections: `section_for` is the one place that decides
labels, and `SECTION_VELOCITY` is the one place that turns labels
into loudness. Wiring per section density in would be new behaviour,
not a tweak: `_compose_melody` currently receives one density for the
whole song, so it would need the section, or a per bar density list,
passed in.

## Known limitations

- One metre and one grid: 4/4 only, eighth note slots only, melody
  notes always 0.5 beats, pads always 3.5 beats, bass always 1 beat.
  No triplets, no held melody notes, no pickup bar.
- One progression per mood, looped for the whole song. A 32 bar song
  is the same four chords eight times. Sections change loudness, and
  the intro bass, and nothing else.
- No dynamics inside a section. Every note in a bar shares one
  velocity per section, pads included. Accents come only from the
  section changes.
- Voice leading moves whole chords by octaves. Single note voicings,
  inversions chosen per note, and lookahead are not attempted.
- Keys are spelled with sharps only, and the seed picked tonics are
  limited to C, D, E, F, G, A. Other tonics work when passed in
  directly, including B and the sharps.
- The MIDI file is format 0 with no title, no time signature event,
  and a tempo that is truncated to whole microseconds per quarter
  note. It plays in a DAW; it is not a scored edition.
- The studio is a local tool: it binds to 127.0.0.1 by default, has
  no authentication, and schedules a whole song of oscillators up
  front, which is fine at 32 bars and not a design for long pieces.
- `SECTION_DENSITY` is dead configuration. It reads as if sections
  thin out the melody. They do not, and the constant should either be
  wired in or deleted in a future cleanup.
- Musical quality is not measured anywhere. The rules keep a song
  inside a scale, on chord tones at the points listed above, and in
  range. Whether a seed is worth keeping is a listening decision the
  code does not make.
