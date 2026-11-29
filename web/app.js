// cadence studio: fetch a composed song, draw its piano roll, play it
// with WebAudio synthesis. No samples, no network beyond the local server.
let song = null;
let audioCtx = null;
let playingNodes = [];
let playing = false;
let endTimer = null;

const $ = (id) => document.getElementById(id);

function query() {
  const params = new URLSearchParams({
    seed: $("seed").value || "42",
    mood: $("mood").value,
    bars: $("bars").value,
  });
  if ($("key").value) params.set("key", $("key").value);
  if ($("tempo").value) params.set("tempo", $("tempo").value);
  return params.toString();
}

async function generate() {
  const response = await fetch("/api/compose?" + query());
  if (!response.ok) {
    $("summary").textContent = "Error: " + await response.text();
    return;
  }
  song = await response.json();
  const t = song.tracks;
  $("summary").textContent =
    `${song.mood} in ${song.key} ${song.scale} at ${song.tempo} BPM, ` +
    `${song.bars} bars: ${t.melody.length} melody notes, ${t.bass.length} bass notes, ` +
    `${t.chords.length} pad notes, ${t.drums.length} drum hits.`;
  $("progression").textContent = "Progression: " + song.progression.join(" ");
  $("play").disabled = false;
  $("download").disabled = false;
  stopPlayback();
  drawRoll();
}

function drawRoll() {
  const canvas = $("roll");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const pitched = [...song.tracks.melody, ...song.tracks.bass, ...song.tracks.chords];
  let lo = Math.min(...pitched.map((n) => n.midi));
  let hi = Math.max(...pitched.map((n) => n.midi));
  const beatToX = (beat) => (beat / song.beats) * canvas.width;
  const midiToY = (midi) => 280 - ((midi - lo) / Math.max(1, hi - lo)) * 260;
  ctx.strokeStyle = "#2a2f42";
  for (let bar = 0; bar <= song.bars; bar++) {
    const x = beatToX(bar * 4);
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 280); ctx.stroke();
  }
  const colors = { melody: "#f6c453", bass: "#4ecdc4", chords: "#7b8cff" };
  for (const [track, color] of Object.entries(colors)) {
    ctx.fillStyle = color;
    for (const note of song.tracks[track]) {
      ctx.fillRect(beatToX(note.start), midiToY(note.midi), Math.max(2, beatToX(note.duration)), 8);
    }
  }
  ctx.fillStyle = "#ff6b6b";
  for (const hit of song.tracks.drums) {
    ctx.beginPath();
    ctx.arc(beatToX(hit.start), 302, 3, 0, Math.PI * 2);
    ctx.fill();
  }
}

function noiseBuffer(ctx, seconds) {
  const buffer = ctx.createBuffer(1, ctx.sampleRate * seconds, ctx.sampleRate);
  const data = buffer.getChannelData(0);
  for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
  return buffer;
}

function tone(ctx, time, freq, duration, velocity, type, freqEnd) {
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, time);
  if (freqEnd) osc.frequency.exponentialRampToValueAtTime(freqEnd, time + duration);
  gain.gain.setValueAtTime(0, time);
  gain.gain.linearRampToValueAtTime(velocity / 127 * 0.5, time + 0.01);
  gain.gain.exponentialRampToValueAtTime(0.001, time + duration);
  osc.connect(gain).connect(ctx.destination);
  osc.start(time);
  osc.stop(time + duration + 0.05);
  playingNodes.push(osc);
}

function drum(ctx, time, kind, velocity) {
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(velocity / 127 * 0.6, time);
  if (kind === "kick") {
    tone(ctx, time, 150, 0.25, velocity, "sine", 45);
    return;
  }
  const source = ctx.createBufferSource();
  source.buffer = noiseBuffer(ctx, 0.3);
  const filter = ctx.createBiquadFilter();
  filter.type = kind === "snare" ? "bandpass" : "highpass";
  filter.frequency.value = kind === "snare" ? 1800 : 6000;
  gain.gain.exponentialRampToValueAtTime(0.001, time + (kind === "snare" ? 0.2 : 0.05));
  source.connect(filter).connect(gain).connect(ctx.destination);
  source.start(time);
  source.stop(time + 0.3);
  playingNodes.push(source);
}

function midiToFreq(midi) {
  return 440 * Math.pow(2, (midi - 69) / 12);
}

function stopPlayback() {
  for (const node of playingNodes) {
    try { node.stop(); } catch (e) { /* already stopped */ }
  }
  playingNodes = [];
  if (endTimer) clearTimeout(endTimer);
  playing = false;
  $("play").textContent = "Play";
}

function play() {
  if (playing) { stopPlayback(); return; }
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  audioCtx.resume();
  const beatSeconds = 60 / song.tempo;
  const startAt = audioCtx.currentTime + 0.1;
  for (const note of song.tracks.melody) {
    tone(audioCtx, startAt + note.start * beatSeconds, midiToFreq(note.midi),
         note.duration * beatSeconds, note.velocity, "triangle");
  }
  for (const note of song.tracks.bass) {
    tone(audioCtx, startAt + note.start * beatSeconds, midiToFreq(note.midi),
         note.duration * beatSeconds, note.velocity, "sine");
  }
  for (const note of song.tracks.chords) {
    tone(audioCtx, startAt + note.start * beatSeconds, midiToFreq(note.midi),
         note.duration * beatSeconds, note.velocity * 0.5, "sine");
  }
  for (const hit of song.tracks.drums) {
    drum(audioCtx, startAt + hit.start * beatSeconds, hit.drum, hit.velocity);
  }
  playing = true;
  $("play").textContent = "Stop";
  endTimer = setTimeout(stopPlayback, (song.beats * beatSeconds + 0.5) * 1000);
}

$("generate").addEventListener("click", generate);
$("random-seed").addEventListener("click", () => {
  $("seed").value = Math.floor(Math.random() * 100000);
  generate();
});
$("play").addEventListener("click", play);
$("download").addEventListener("click", () => {
  window.location.href = "/api/midi?" + query();
});
generate();
