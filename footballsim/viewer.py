"""Turns EventLogs into one HTML page you can watch. Reads logs only; no engine state."""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .drills import LINE
from .engine.events import EventLog
from .engine.geometry import FIELD_WIDTH


def write_replay(plays: list[tuple[str, EventLog]], out: Path, lines: list[float] | None = None) -> None:
    """`lines` is where each play started, when they did not all start in the same place."""
    data = [{
        "title": title, "line": line, "sides": log.sides,
        "frames": [asdict(f) for f in log.frames],
        "events": [asdict(e) for e in log.events],
        "fouls": [asdict(f) for f in log.fouls],
    } for (title, log), line in zip(plays, lines or [LINE] * len(plays))]
    payload = json.dumps({"width": FIELD_WIDTH, "reps": data}).replace("</", "<\\/")
    out.write_text(PAGE.replace("__DATA__", payload), encoding="utf-8")


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rep replay</title>
<style>
  body { margin: 0; font: 15px/1.45 system-ui, sans-serif; background: #f3f4f1; color: #1c211d; }
  main { max-width: 1000px; margin: 0 auto; padding: 20px 16px; }
  .bar { display: flex; flex-wrap: wrap; gap: 10px 14px; align-items: center; margin-bottom: 12px; }
  select, button { font: inherit; padding: 6px 12px; border: 1px solid #9aa39c; border-radius: 6px;
    background: #fff; color: inherit; }
  button { min-width: 74px; }
  input[type=range] { flex: 1 1 200px; accent-color: #2f6b45; }
  #clock { font-variant-numeric: tabular-nums; min-width: 3.5em; }
  canvas { width: 100%; display: block; border-radius: 6px; background: #3f7a53; }
  ol { list-style: none; padding: 0; margin: 14px 0 0; font-variant-numeric: tabular-nums; }
  li { padding: 2px 0; color: #8b938d; } li.done { color: inherit; }
  .key { display: flex; gap: 18px; margin-top: 10px; }
  .key i { display: inline-block; width: 11px; height: 11px; border-radius: 50%; margin-right: 6px; }
</style></head><body><main>
<div class="bar">
  <select id="rep" aria-label="Rep"></select>
  <button id="play">Pause</button>
  <select id="speed" aria-label="Speed"><option value="1">Full speed</option>
    <option value="0.5" selected>Half speed</option><option value="0.2">Slow motion</option></select>
  <input id="seek" type="range" min="0" step="0.01" aria-label="Time"><span id="clock"></span>
</div>
<canvas id="field" width="1600" height="900"></canvas>
<div class="key"><span><i style="background:#ffd447"></i>Offense</span>
  <span><i style="background:#1d2a44"></i>Defense</span>
  <span><i style="background:#7a3b12"></i>Ball, larger when higher</span></div>
<ol id="events"></ol>
</main><script>
const DATA = __DATA__;
const $ = id => document.getElementById(id), g = $("field").getContext("2d");
let rep, time = 0, playing = true, last = 0, view;
DATA.reps.forEach((r, i) => $("rep").add(new Option(
  `${i + 1}. ${r.title}`, i)));

function words(e) {
  const d = e.data;
  switch (e.kind) {
    case "press": return `Press: ${d.technique} against ${d.release} release, ${d.corner_won ? "corner" : "receiver"} wins`;
    case "touch": return `${d.player} gets a hand on it${d.contested ? ", contested" : ""}`;
    case "contact": return `${d.blocker} meets ${d.rusher}: ${d.set} set against ${d.move}`;
    case "double_team": return `${d.blocker} doubles ${d.rusher}`;
    case "counter": return `${d.rusher} counters with ${d.move}: ${d.expected ? "blocker was waiting" : d.worked ? "gains ground" : "goes nowhere"}`;
    case "rusher_free": return `${d.rusher} beats ${d.blocker}`;
    case "exchange": return `${d.looper} loops behind ${d.penetrator}: ${d.blockers.join(" and ")} ${d.clean ? "pass them off" : "miss the switch"}`;
    case "pickup": return `${d.blocker} leaves the double team for ${d.rusher}`;
    case "pressure": return `${d.rusher} pressures the QB${d.at_fault.length ? ", given up by " + d.at_fault.join(" and ") : ""}`;
    case "sack": return `Sack by ${d.rusher}`;
    case "press_broken": return `${d.receiver} breaks loose after ${d.seconds} s`;
    case "route_break": return `${d.player} breaks`;
    case "fake_break": return `${d.player} fakes a break`;
    case "bit_on_fake": return `${d.player} bites on the fake`;
    case "throw": return `Throw to ${d.target} (${d.arc}), nearest defender ${d.separation} yards away`;
    case "handoff": return `Handoff to ${d.player}`;
    case "fake_handoff": return `Fake to ${d.player}`;
    case "run_block": return `${d.blocker} blocks ${d.rusher}`;
    case "climb": return `${d.blocker} climbs to ${d.rusher}`;
    case "shed_block": return `${d.rusher} sheds ${d.blocker}`;
    case "fumble": return `${d.player} fumbles, forced by ${d.by}`;
    case "recovered": return d.player ? `${d.player} recovers` : "Out of bounds";
    case "scramble": return "QB takes off";
    case "wrapped": return `${d.player} wraps up ${d.carrier}`;
    case "missed_tackle": return `${d.player} misses ${d.carrier}`;
    case "broken_tackle": return `${d.carrier} breaks ${d.player}'s tackle`;
    case "tackled": return `${d.player} brings down ${d.carrier}`;
    case "ran_out": return `${d.player} goes out of bounds`;
    case "touchdown": return `Touchdown, ${d.player}`;
    case "kick": return `${d.player} kicks`;
    case "kick_caught": return `${d.player} catches the kick${d.fair ? ", fair catch" : ""}`;
    case "kick_landed": return "The kick lands";
    case "kick_blocked": return `${d.player} blocks it`;
    case "return": return `${d.player} runs it back`;
    case "missed": return `No good, ${d.why}`;
    case "field_goal": return "Good";
    case "ball_landed": return "Ball hits the ground";
    default: return e.kind.replaceAll("_", " ") + (d.player ? ` (${d.player})` : "");
  }
}
function choose(i) {
  rep = DATA.reps[i]; time = 0; playing = true; $("play").textContent = "Pause";
  $("seek").max = rep.frames.at(-1).time;
  const xs = rep.frames.flatMap(f => [...Object.values(f.players).map(p => p[0]), f.ball[0]]);
  const ys = rep.frames.flatMap(f => [...Object.values(f.players).map(p => p[1]), f.ball[1]]);
  const low = Math.min(...xs) - 3, wide = Math.max(Math.max(...xs) + 4 - low, 16);
  const tall = Math.max(Math.max(...ys) - Math.min(...ys) + 6, 9);
  const scale = Math.min(1600 / wide, 900 / tall), middle = (Math.max(...ys) + Math.min(...ys)) / 2;
  view = { scale, left: low - (1600 / scale - wide) / 2, bottom: middle - 450 / scale };
  const lineOnly = ["contact", "double_team", "counter"];
  const crowded = Object.keys(rep.sides).length > 12;
  $("events").replaceChildren(...rep.events.filter(e => !(crowded && lineOnly.includes(e.kind))).map(e => {
    const li = document.createElement("li"); li.dataset.t = e.time;
    li.textContent = `${e.time.toFixed(1)} s  ${words(e)}`; return li;
  }), ...rep.fouls.map(f => {
    const li = document.createElement("li"); li.dataset.t = f.time;
    li.textContent = `${f.time.toFixed(1)} s  ${f.kind.replaceAll("_", " ")}, ${f.called ? "flag" : "not called"}`;
    return li;
  }));
}
const defends = id => rep.sides[id] === "defense";
const X = x => (x - view.left) * view.scale, Y = y => 900 - (y - view.bottom) * view.scale;
function at(t) {
  const f = rep.frames, i = Math.min(Math.floor(t / 0.1 + 1e-6), f.length - 1);
  const a = f[i], b = f[Math.min(i + 1, f.length - 1)], k = Math.min(1, Math.max(0, (t - a.time) / 0.1));
  const mix = (p, q) => p.map((v, n) => v + (q[n] - v) * k);
  return { ball: mix(a.ball, b.ball), players: Object.fromEntries(
    Object.keys(a.players).map(id => [id, mix(a.players[id], b.players[id])])) };
}
function dot(x, y, r, fill) { g.fillStyle = fill; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); }
function draw() {
  g.fillStyle = "#3f7a53"; g.fillRect(0, 0, 1600, 900);
  g.textAlign = "center"; g.font = "26px system-ui, sans-serif";
  g.fillStyle = "#2f5f8a";
  for (const x of [-10, 100]) g.fillRect(X(x), Y(DATA.width), 10 * view.scale, DATA.width * view.scale);
  for (let x = Math.ceil(view.left / 5) * 5; X(x) < 1600; x += 5) {
    g.fillStyle = "rgba(255,255,255,.4)"; g.fillRect(X(x) - 1, Y(DATA.width), 2, DATA.width * view.scale);
    if (x % 10 === 0 && x >= 0 && x <= 100 && X(x) > 50 && X(x) < 1550) { g.fillStyle = "#fff"; g.fillText(x === 0 || x === 100 ? "Goal" : `${Math.min(x, 100 - x)}`, X(x), 890); }
  }
  g.fillStyle = "#fff"; g.fillRect(0, Y(0) - 4, 1600, 4);
  g.fillRect(0, Y(DATA.width), 1600, 4);
  g.fillStyle = "#8fc7ff"; g.fillRect(X(rep.line) - 2, 0, 4, 900);
  for (const id of Object.keys(rep.frames[0].players)) {
    g.strokeStyle = defends(id) ? "rgba(29,42,68,.7)" : "rgba(255,212,71,.7)"; g.lineWidth = 3;
    g.beginPath();
    for (const f of rep.frames) { if (f.time > time) break; g.lineTo(X(f.players[id][0]), Y(f.players[id][1])); }
    g.stroke();
  }
  const now = at(time);
  g.font = "600 20px system-ui, sans-serif"; g.textBaseline = "middle";
  for (const [id, p] of Object.entries(now.players)) {
    dot(X(p[0]), Y(p[1]), 23, defends(id) ? "#1d2a44" : "#ffd447");
    g.fillStyle = defends(id) ? "#fff" : "#1c211d"; g.fillText(id, X(p[0]), Y(p[1]) + 1);
  }
  g.textBaseline = "alphabetic";
  const [bx, by, h] = now.ball;
  dot(X(bx), Y(by), 6, "rgba(0,0,0,.3)");
  dot(X(bx), Y(by) - h * 9, 9 + h * 1.5, "#7a3b12");
}
function tick(ms) {
  const dt = Math.min(0.1, (ms - last) / 1000); last = ms;
  const end = rep.frames.at(-1).time;
  if (playing) time = Math.min(end, time + dt * $("speed").value);
  if (playing && time >= end) { playing = false; $("play").textContent = "Replay"; }
  $("seek").value = time; $("clock").textContent = time.toFixed(1) + " s";
  document.querySelectorAll("#events li").forEach(li => li.classList.toggle("done", +li.dataset.t <= time + 1e-6));
  draw(); requestAnimationFrame(tick);
}
$("rep").onchange = e => choose(+e.target.value);
$("play").onclick = () => {
  if (!playing && time >= rep.frames.at(-1).time) time = 0;
  playing = !playing; $("play").textContent = playing ? "Pause" : "Play";
};
$("seek").oninput = e => { playing = false; $("play").textContent = "Play"; time = +e.target.value; };
choose(0); requestAnimationFrame(tick);
</script></body></html>
"""
