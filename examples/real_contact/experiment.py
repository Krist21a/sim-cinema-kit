"""A bench experiment with one pair of independently released pendulums."""

from pathlib import Path

import mujoco as mj

from sim_cinema import Timeline, contact_edges, record

HERE = Path(__file__).resolve().parent
THRESHOLD = 1.0
FPS = 24
COUNT = 84


def simulate():
    m = mj.MjModel.from_xml_string((HERE / "impact.xml").read_text(encoding="utf8"))
    d = mj.MjData(m)
    mj.mj_resetDataKeyframe(m, d, 0)
    bodies = ("left", "right")
    trace = record(m, d, 2200, bodies, {s: (s + "_bob", "anvil") for s in bodies})
    return trace


def plan(trace):
    # Anchor each force crossing to its nearest available movie frame.
    edges = contact_edges(trace.forces, threshold=THRESHOLD, sample_rate=1 / trace.dt)
    if [e.channel for e in edges] != [0, 1, 0, 1]:
        raise ValueError(f"Unexpected contact order: {edges}")
    last = len(trace.xyz) - 1
    keys = (
        [(0, 0)]
        + [(round(e.step * (COUNT - 1) / last), e.step) for e in edges]
        + [(COUNT - 1, last)]
    )
    return Timeline.from_keys(FPS, keys), edges
