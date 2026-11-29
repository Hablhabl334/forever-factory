"""Factory-ledger mirror for the phase-1 Spanish engine.

The forever-factory's safety machinery (tools/gate.py, the watchdog)
reads ONE file to decide whether today is already produced:
``data/state.json`` — the old love pipeline's ledger. The old
pipeline (src/orchestrator.py + src/ledger.py) maintained it like
this after every successful cycle:

  * ``last_run``     — the cycle's date (ISO), and
  * ``last_run_ts``  — ``int(time.time())`` at end of cycle
    (orchestrator, end of ``run()``: the gate's 20h window reads
    exactly this field), and
  * ``slots``        — ``{"long": [...], "short": [...]}`` of booked
    publishAt instants as ISO strings in the channel timezone
    (``youtube.next_slot()`` → ``_remember_slot()``: appended on a
    successful upload, pruned to the last 2 days), and
  * ``episodes``     — one record per episode, flipped to
    ``status: "done"`` only when complete (an ``in_progress`` record
    makes the gate RUN a resume — a finished publish must never
    leave one behind).

The phase-1 Spanish engine originally wrote only its own ledger
(``engine/state.json``), so the gate could never see a completed day
and answered RUN to every trigger — an evening cron-job.org pinger
fire would have published a second episode. This module closes
that gap: after — and ONLY after — a successful upload,
``strength_main.py`` calls :func:`record_publish`, which mirrors
the completion into ``data/state.json`` in exactly the old format.

Which slots get booked, and why two: the gate's hole logic flags
any grid slot that is still in the future, unbooked, and before the
next 22:00 Cairo cycle point. At the pinger's 22:00 fire, TOMORROW's
15:00 slot is exactly such a slot — the old evening cycle handled
this by always booking the next day's grid (its 22:00 ``next_slot``
lands tomorrow). So a publish books today's 15:00 slot AND
tomorrow's. Tomorrow's own production is not blocked by the
booking: by the time its 13:11 cron fires, the 20h window has
elapsed, and the gate RUNs on window expiry regardless of holes.

Stdlib only, and deliberately NOT importing the factory's
``src/ledger.py`` (that package pulls the whole love-pipeline
config stack). The save below re-implements ledger.save()'s
contract: current file validated then promoted to ``.bak``,
atomic tmp+replace write, a parseable ``.bak`` always left behind —
because tools/gate.py falls back to the ``.bak`` if the main file
is ever corrupted, and a stale ``.bak`` would resurrect yesterday's
stamp.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

CAIRO = ZoneInfo("Africa/Cairo")
# Frozen copy of channel.yaml `schedule` (long_slots ["15:00"],
# timezone Africa/Cairo) — the same values tools/gate.py froze as
# GRID_LONG / GRID_TZ. The engine publishes one long a day; there
# are no Short slots in phase 1.
LONG_SLOT_HHMM = "15:00"
_PRUNE_DAYS = 2  # _remember_slot's horizon: slots older than 2 days are dead grid


def _slot_iso(day) -> str:
    """Today's/tomorrow's grid instant, formatted exactly like
    youtube.next_slot() formatted the old bookings:
    '2026-11-29T15:00:00+02:00' (zone offset from the tz database,
    so Egypt's DST flip is handled)."""
    hh, mm = map(int, LONG_SLOT_HHMM.split(":"))
    return datetime(day.year, day.month, day.day, hh, mm,
                    tzinfo=CAIRO).isoformat()


def _load(state_path: Path, bak_path: Path) -> dict:
    """ledger.load()'s recovery ladder, minus the factory config:
    state.json -> state.json.bak -> {} (the caller re-adds the keys
    it owns via setdefault; every other key is preserved as-is)."""
    for path in (state_path, bak_path):
        if not path.exists():
            continue
        try:
            state = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if isinstance(state, dict):
            return state
    return {}


def _save(state: dict, state_path: Path, bak_path: Path) -> None:
    """ledger.save()'s write contract (see module docstring)."""
    state_path.parent.mkdir(parents=True, exist_ok=True)
    if state_path.exists():
        try:
            current = state_path.read_text()
            json.loads(current)          # validates before promoting
            bak_path.write_text(current)
        except (json.JSONDecodeError, OSError):
            pass  # current file already bad — keep the older .bak
    tmp = state_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1))
    tmp.replace(state_path)
    try:
        json.loads(bak_path.read_text())
    except Exception:
        bak_path.write_text(json.dumps(state, indent=1))


def record_publish(engine_root, *, script_name: str, title: str,
                   video_id: str, now: datetime | None = None) -> dict:
    """Mirror ONE successful publish into the factory ledger.

    Call ONLY after the upload has returned a video id. A dry run
    (no secrets) and a failed upload must never call this — the
    gate trusts this file, and a false stamp would skip a day that
    was never produced (the exact failure src/ledger.py's dry-run
    read-only guard exists to prevent).

    ``engine_root`` is the engine/ directory; the factory ledger is
    at <repo>/data/state.json. Returns a small summary dict for the
    caller's log line.
    """
    if not video_id:
        raise ValueError("record_publish requires a real video_id — "
                         "a publish that produced no id is not a publish")
    repo_root = Path(engine_root).resolve().parent
    state_path = repo_root / "data" / "state.json"
    bak_path = repo_root / "data" / "state.json.bak"

    now_cairo = now or datetime.now(tz=CAIRO)
    if now_cairo.tzinfo is None:
        now_cairo = now_cairo.replace(tzinfo=CAIRO)
    now_cairo = now_cairo.astimezone(CAIRO)
    today = now_cairo.date()

    state = _load(state_path, bak_path)
    state.setdefault("version", 1)
    state.setdefault("episodes", [])
    state.setdefault("quota", {"date": None, "units_used": 0})

    # ── booked slots (orchestrator._remember_slot's contract) ──
    horizon = datetime.now(timezone.utc) - timedelta(days=_PRUNE_DAYS)

    def _aware(s):
        try:
            d = datetime.fromisoformat(s)
        except (ValueError, TypeError):
            return None
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

    slots = state.setdefault("slots", {"long": [], "short": []})
    kept = [s for s in slots.setdefault("long", [])
            if (d := _aware(s)) is not None and d >= horizon]
    booked = []
    for day in (today, today + timedelta(days=1)):
        slot = _slot_iso(day)
        if slot not in kept:
            kept.append(slot)
        booked.append(slot)
    slots["long"] = kept
    slots.setdefault("short", [])

    # ── the episode record (register_story/mark_uploaded's shape,
    #    born complete: status "done", never "in_progress") ──
    try:
        engine_n = int(Path(script_name).stem)
    except ValueError:
        engine_n = None
    factory_n = max([e.get("n", 0) for e in state["episodes"]],
                    default=0) + 1
    state["episodes"].append({
        "n": factory_n,
        "title": title,
        "date": today.isoformat(),
        "status": "done",
        "source": "spanish-engine",
        "engine_episode": engine_n,
        "script": script_name,
        "ids": {"long": video_id, "shorts": [], "thumbnail": None},
    })

    # ── the cycle stamp (orchestrator end-of-run, verbatim fields) ──
    state["last_run"] = today.isoformat()
    state["last_run_ts"] = int(now_cairo.timestamp()) \
        if now is not None else int(time.time())
    stats = state.setdefault("stats", {"videos_published": 0,
                                       "days_active": 0})
    if state.get("_last_days_active") != state["last_run"]:
        stats["days_active"] = int(stats.get("days_active", 0)) + 1
    state["_last_days_active"] = state["last_run"]

    _save(state, state_path, bak_path)
    return {"slot_today": booked[0], "slot_next": booked[1],
            "last_run_ts": state["last_run_ts"], "factory_n": factory_n}
