"""Standard MIDI File writer, from scratch.

Format 0 (single track), 480 ticks per quarter note. All song events
are merged, sorted by tick, and encoded with delta times. No libraries:
variable-length quantities are handled by hand, and every event writes
its own status byte (running status is not used). The test suite checks
the header, the tempo meta event, and the end-of-track marker.
"""

PPQ = 480
DRUM_MAP = {"kick": 36, "snare": 38, "hat": 42}
PROGRAMS = {0: 0, 1: 33, 2: 88}  # melody: piano, bass: fingered bass, pad: pad
CHANNELS = {"melody": 0, "bass": 1, "chords": 2, "drums": 9}


def _vlq(value):
    """Encode a non-negative integer as a MIDI variable-length quantity."""
    if value == 0:
        return bytes([0])
    out = []
    while value > 0:
        out.append(value & 0x7F)
        value >>= 7
    out.reverse()
    for i in range(len(out) - 1):
        out[i] |= 0x80
    return bytes(out)


def _beat_to_tick(beats):
    return int(round(beats * PPQ))


def to_midi_bytes(song):
    """Serialize a composed song (see compose.compose) to MIDI bytes."""
    events = []  # (tick, order, bytes)
    order = 0
    for name, channel in CHANNELS.items():
        if name == "drums":
            for event in song["tracks"]["drums"]:
                tick = _beat_to_tick(event["start"])
                midi = DRUM_MAP[event["drum"]]
                events.append((tick, order, bytes([0x90 | channel, midi, event["velocity"]]))) 
                order += 1
                events.append((tick + _beat_to_tick(event["duration"]), order,
                               bytes([0x80 | channel, midi, 0])))
                order += 1
        else:
            for note in song["tracks"][name]:
                tick = _beat_to_tick(note["start"])
                events.append((tick, order, bytes([0x90 | channel, note["midi"], note["velocity"]])))
                order += 1
                events.append((tick + _beat_to_tick(note["duration"]), order,
                               bytes([0x80 | channel, note["midi"], 0])))
                order += 1
    events.sort(key=lambda e: (e[0], e[1]))

    track = bytearray()
    # Tempo meta event (microseconds per quarter note).
    track += _vlq(0) + bytes([0xFF, 0x51, 0x03]) + int(60_000_000 / song["tempo"]).to_bytes(3, "big")
    # Program changes for the pitched channels.
    for channel, program in PROGRAMS.items():
        track += _vlq(0) + bytes([0xC0 | channel, program])
    last_tick = 0
    for tick, _order, data in events:
        track += _vlq(tick - last_tick) + data
        last_tick = tick
    track += _vlq(0) + bytes([0xFF, 0x2F, 0x00])  # end of track

    header = b"MThd" + (6).to_bytes(4, "big") + (0).to_bytes(2, "big") \
        + (1).to_bytes(2, "big") + PPQ.to_bytes(2, "big")
    return header + b"MTrk" + len(track).to_bytes(4, "big") + bytes(track)
