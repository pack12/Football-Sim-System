"""Plays every call against every coverage to build the coaches' MatchupTable."""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from ..drills import LINE
from ..engine.playbook import CONCEPTS, COVERAGES, RUNS
from ..passplay import PassGame
from ..runplay import RunGame
from .rules import read_ending

STEPS = 20


def play_out(job: tuple[str, str, int, int]) -> list[tuple[str, float]]:
    call, coverage, seed, reps = job
    out, game = [], RunGame(seed) if call in RUNS else PassGame(seed)
    for i in range(reps):
        if call in RUNS:
            log = game.run_ball(call, coverage, 1.0 if i % 2 else -1.0).log
        else:
            log = game.run(call, coverage, press=i % 3 == 0).log
        end = read_ending(log)
        stopped = end.reason in ("incomplete", "throw_away")
        out.append(("lost" if end.changed else "stopped" if stopped else "", 0.0 if stopped else end.spot - LINE))
    return out


def build(path: Path, reps: int = 300, seeds: int = 5) -> None:
    jobs = [(call, coverage, 9000 + s, reps // seeds) for call in (*CONCEPTS, *RUNS) for coverage in COVERAGES
            for s in range(seeds)]
    cells: dict[str, dict[str, dict]] = {}
    with ProcessPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(play_out, jobs, chunksize=4))
    for i in range(0, len(jobs), seeds):
        call, coverage, *_ = jobs[i]
        plays = [p for r in results[i:i + seeds] for p in r]
        gains = sorted(y for how, y in plays if not how)
        lost = [y for how, y in plays if how == "lost"]
        cells.setdefault(call, {})[coverage] = {
            "stopped": round(sum(how == "stopped" for how, _ in plays) / len(plays), 3),
            "lost": round(len(lost) / len(plays), 3),
            "lost_at": round(sum(lost) / len(lost), 1) if lost else 5.0,
            "yards": [round(gains[int((k + 0.5) / STEPS * len(gains))], 1) for k in range(STEPS)],
        }
    path.write_text(json.dumps(cells, indent=1))
