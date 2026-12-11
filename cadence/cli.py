"""Command line interface.

Usage:
    python3 -m cadence compose --seed 42 --mood dreamy
    python3 -m cadence compose --seed 7 --mood driving --bars 8 --out-midi demo/song.mid
    python3 -m cadence serve --port 8000
"""

import argparse
import json
import sys

from .compose import MOODS, compose, summarize
from .midi import to_midi_bytes


def _compose_args(parser):
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--mood", choices=sorted(MOODS), default="hopeful")
    parser.add_argument("--key", default=None, help="tonic, e.g. C, D, G (default: picked from seed)")
    parser.add_argument("--tempo", type=int, default=None, help="BPM (default: picked from mood range)")
    parser.add_argument("--bars", type=int, default=16)
    parser.add_argument("--out-json", default=None)
    parser.add_argument("--out-midi", default=None)


def _run_compose(args):
    song = compose(seed=args.seed, mood=args.mood, key=args.key, tempo=args.tempo, bars=args.bars)
    print(summarize(song))
    if args.out_json:
        with open(args.out_json, "w", encoding="utf-8") as f:
            json.dump(song, f, indent=2)
        print("wrote %s" % args.out_json)
    if args.out_midi:
        with open(args.out_midi, "wb") as f:
            f.write(to_midi_bytes(song))
        print("wrote %s" % args.out_midi)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="cadence", description="Seeded songwriting engine.")
    sub = parser.add_subparsers(dest="command", required=True)
    compose_parser = sub.add_parser("compose", help="compose a song and print its summary")
    _compose_args(compose_parser)
    serve_parser = sub.add_parser("serve", help="serve the browser studio")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args(argv)
    if args.command == "compose":
        try:
            return _run_compose(args)
        except ValueError as exc:
            # Bad bars/tempo/key from the command line is a usage error,
            # not a crash: one line on stderr, exit code 2 like argparse.
            print("error: %s" % exc, file=sys.stderr)
            return 2
    from .server import serve
    return serve(host=args.host, port=args.port)


if __name__ == "__main__":
    sys.exit(main())
