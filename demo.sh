#!/bin/bash
# cadence demo: tests, then three composed songs in three moods.
set -e
cd "$(dirname "$0")"
mkdir -p demo

echo "=== tests ==="
python3 -m unittest discover -s tests -v 2>&1 | tail -20

echo ""
echo "=== three songs, three moods (same seed, different character) ==="
for mood in hopeful melancholy groovy; do
  python3 -m cadence compose --seed 42 --mood "$mood" \
    --out-json "demo/song-$mood.json" --out-midi "demo/song-$mood.mid"
done

echo ""
echo "=== studio ==="
echo "Start the browser studio with: python3 -m cadence serve --port 8000"
echo "Then open http://127.0.0.1:8000 and press Generate, then Play."
ls -la demo/
