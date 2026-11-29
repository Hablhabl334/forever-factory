"""Spanish engine entry point — La Prueba de Fuerza.

Renders the next episode from bank-es/ with the Wire-Strength v5
renderer (copied into engine/src and localised: Kokoro voice em_alex,
lang 'es', all hardcoded on-screen/spoken strings in Spanish).

Dry-run by default: it uploads ONLY if the three YouTube secrets are
present in the environment (same contract as the English main.py).
In production the forever-factory orchestrator owns scheduling,
quota and the publish grid; this entry renders (and, standalone,
uploads) one episode per run. NO AI/LLM calls anywhere.
"""
import glob, json, os, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))
from render5 import render5

state_p = os.path.join(ROOT, "state.json")
state = json.load(open(state_p)) if os.path.exists(state_p) else {"published": [], "done_scripts": []}
scripts = sorted(glob.glob(os.path.join(ROOT, "bank-es", "[0-9]*.json")))
todo = [s for s in scripts if os.path.basename(s) not in state["done_scripts"]]
if not todo:
    print("BANK EMPTY: no unrendered scripts left. Refill bank-es/ at build time.")
    sys.exit(0)
script_path = todo[0]
raw_meta = json.load(open(script_path))

_cfg_path = os.path.join(ROOT, "channel.json")
_cfg = json.load(open(_cfg_path)) if os.path.exists(_cfg_path) else {}
_channel_name = _cfg.get("name", "")

def _subst(o):
    if isinstance(o, str):
        return o.replace("{channel}", _channel_name)
    if isinstance(o, list):
        return [_subst(x) for x in o]
    if isinstance(o, dict):
        return {k: _subst(v) for k, v in o.items()}
    return o

meta = _subst(raw_meta)
resolved_path = os.path.join(ROOT, "out", "_resolved.json")
os.makedirs(os.path.dirname(resolved_path), exist_ok=True)
json.dump(meta, open(resolved_path, "w"), indent=2)
out = os.path.join(ROOT, "out", "video.mp4")

if all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")):
    from upload import access_token
    access_token()
    print("pre-flight: YouTube token exchange OK")

render5(resolved_path, out)

try:
    import render5 as _r5mus
    if getattr(_r5mus, "LAST_MUSIC", None):
        meta["_music"] = list(_r5mus.LAST_MUSIC)
        print("music credit:", meta["_music"])
except Exception as e:
    print("music credit skipped:", e)
try:
    from thumbs import make_thumbnail
    make_thumbnail(meta, os.path.join(ROOT, "out", "thumbnail.jpg"))
    print("thumbnail composed")
except Exception as e:
    print("thumbnail skipped (upload proceeds without it):", e)
try:
    import render5 as _r5ch
    _lc = getattr(_r5ch, "LAST_CHAPTERS", None) or []
    if len(_lc) >= 3:
        meta["_chapters"] = [(float(_s), str(_l).title()) for _s, _l in _lc]
        print(f"chapters ready: {len(meta['_chapters'])} from renderer timeline")
except Exception as e:
    print("chapters skipped:", e)

entry = {"script": os.path.basename(script_path), "title": meta["title"],
         "category": meta.get("category", ""), "video_id": None, "views": None, "days_live": 0}
try:
    import render5 as _r5mod
    entry["art"] = list(_r5mod.LAST_USED)
except Exception:
    entry["art"] = []
try:
    import thumbs as _thmod
    entry["thumb"] = _thmod.LAST_THUMB
except Exception:
    entry["thumb"] = None

if all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")):
    from upload import upload
    entry["video_id"] = upload(out, meta, os.path.join(ROOT, "out", "thumbnail.jpg"))
    print("uploaded:", entry["video_id"])
    # Mirror the publish into the FACTORY ledger (data/state.json) —
    # the file tools/gate.py reads to decide RUN/SKIP. Without this
    # stamp the gate can never see a completed day and every extra
    # trigger (GitHub cron retries, the cron-job.org pinger) would
    # publish ANOTHER episode. Only reachable after a successful
    # upload: a failed upload raises above, and the dry-run branch
    # below never comes near this. A failure HERE must not fail the
    # run (the video IS public) — warn loudly instead; the worst
    # case is the pre-fix behaviour (gate stays chatty), never a
    # lost publish. See engine/src/factory_ledger.py + GO-LIVE.md.
    try:
        from factory_ledger import record_publish
        _fac = record_publish(ROOT, script_name=os.path.basename(script_path),
                              title=meta["title"], video_id=entry["video_id"])
        print("factory ledger: day marked produced — slots",
              _fac["slot_today"], "+", _fac["slot_next"],
              "booked, last_run_ts stamped (gate can SKIP repeat triggers)")
    except Exception as e:
        print("factory ledger WARNING: published but data/state.json "
              "was NOT marked:", e)
else:
    print("DRY RUN: no YouTube secrets present, video rendered only.")
state["published"].append(entry)
state["done_scripts"].append(os.path.basename(script_path))
json.dump(state, open(state_p, "w"), indent=2)
print("done:", entry["script"], "-", entry["title"])
