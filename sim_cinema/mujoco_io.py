"""Optional MuJoCo adapter. No viewer, GPU, or OpenGL context is required."""

from __future__ import annotations

import numpy as np

from .timeline import Trace


def record(model, data, steps, bodies, contacts, control=None):
    """Advance data in place. Sample step 0 through steps, including both ends.

    bodies: iterable of named bodies. contacts: {label: (geom_name, geom_name)}.
    control(model, data, step) may set controls before each sample. Recorded
    steps are relative to entry. Use a fresh data object for independent runs.
    """
    import mujoco as mj

    names = tuple(bodies)
    ids = [model.body(name).id for name in names]
    pairs = {}
    for column, (first, second) in enumerate(contacts.values()):
        pair = tuple(sorted((model.geom(first).id, model.geom(second).id)))
        if pair in pairs or pair[0] == pair[1]:
            raise ValueError("Expected distinct, unique geom pairs")
        pairs[pair] = column
    xyz = np.empty((steps + 1, len(ids), 3))
    quat = np.empty((steps + 1, len(ids), 4))
    forces = np.zeros((steps + 1, len(contacts)))
    wrench = np.empty(6)
    for i in range(steps + 1):
        if control is not None:
            control(model, data, i)
        # mj_step advances qpos beyond the previous kinematics/contact arrays.
        # Refresh both at the same state, including the terminal sample.
        mj.mj_forward(model, data)
        xyz[i] = data.xpos[ids]
        quat[i] = data.xquat[ids]
        for k in range(data.ncon):
            c = data.contact[k]
            column = pairs.get(tuple(sorted((c.geom1, c.geom2))))
            if column is not None and c.efc_address >= 0:
                mj.mj_contactForce(model, data, k, wrench)
                forces[i, column] += max(0.0, wrench[0])
        if i < steps:
            mj.mj_step(model, data)
    return Trace(float(model.opt.timestep), names, tuple(contacts), xyz, quat, forces)
