"""Helper (not a test module): read a run-time switch (`boolean` control).

The on/off guards (`artifact_guard`, `eye_guard`, `drowsy_guard`, `chime`,
`delta_guard`, `slow_guard`, `fast_guard`) are `boolean` controls since
refrain 0.31. A host sets one at compile time through `settings`
(True/False) and at run time with `set_control(name, 1.0 / 0.0)`; it is never
a binding. These helpers keep the tests from depending on how the IR spells a
boolean default.
"""
from __future__ import annotations


def switch_default(ctl) -> bool:
    """The declared default of a `boolean` control, as a Python bool."""
    d = getattr(ctl, "default", ctl)
    d = getattr(d, "value", d)
    if isinstance(d, str):
        if d.lower() not in ("true", "false"):
            raise AssertionError(f"not a boolean default: {d!r}")
        return d.lower() == "true"
    if not isinstance(d, (bool, int, float)):
        raise AssertionError(f"not a boolean default: {d!r}")
    return bool(d)


def assert_switch(ir, name: str, default: bool, live: bool = True) -> None:
    """`name` is a `boolean` control (not a mode) with this default and liveness."""
    ctl = ir.controls[name]
    assert ctl.type_kind == "boolean", (name, ctl.type_kind)
    assert switch_default(ctl) is default, (name, ctl.default)
    assert bool(ctl.live_tunable) is live, (name, ctl.live_tunable)


def on_off(value: str) -> bool:
    """An old mode choice ("on"/"off") as the switch setting it became."""
    return {"on": True, "off": False}[value]


_SKIP_FIELDS = {"primitive", "stream_type", "loc", "dims", "dimensions"}


def leaves(expr) -> set:
    """Every control reference (`control/<name>`) and literal under an IR expression.

    Walks dataclass fields generically, so it does not depend on how the
    compiler spells a run-time choice (`sw ? a : b`) in the IR.
    """
    import dataclasses

    out: set = set()

    def walk(e):
        if e is None:
            return
        if isinstance(e, (list, tuple)):
            for x in e:
                walk(x)
            return
        if isinstance(e, (str, int, float, bool)):
            out.add(e)
            return
        if dataclasses.is_dataclass(e):
            for f in dataclasses.fields(e):
                if f.name not in _SKIP_FIELDS:
                    walk(getattr(e, f.name))

    walk(expr)
    return out


def arg(call, name: str):
    """The expression passed as argument `name` of an IR call."""
    return next(a for a in call.args if a.name == name).value


# Every former on/off mode in the library, now a `boolean` switch.
SWITCHES = frozenset({"artifact_guard", "eye_guard", "drowsy_guard", "chime",
                      "delta_guard", "slow_guard", "fast_guard"})


def split(choices: dict | None, settings: dict | None = None) -> dict:
    """Resolver keyword arguments for a mix of mode choices and switch positions.

    `choices` may name modes ("baseline", "adaptive", ...) and switches, the
    latter as "on"/"off" or a bool; switches go to `settings` (merged with
    `settings`), everything else to `bindings`. Returns {"bindings": ...,
    "settings": ...} with None for an empty side.
    """
    choices = dict(choices or {})
    sw = {k: (on_off(v) if isinstance(v, str) else bool(v)) for k, v in choices.items() if k in SWITCHES}
    b = {k: v for k, v in choices.items() if k not in SWITCHES}
    st = {**(settings or {}), **sw}
    return {"bindings": b or None, "settings": st or None}
