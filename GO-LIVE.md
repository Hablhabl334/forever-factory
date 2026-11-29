# GO-LIVE — La Prueba de Fuerza (Spanish engine)

Prepared 2026-11-28 on branch `go-live-wiring`; updated 2026-11-29
with the factory-ledger fix (the structural gap is closed — see
below) and the `compute_publish_at` restoration (a critical missing
module — see the publish-timing section). **Nothing in this
document has been executed.** Both workflows are still DISABLED on
GitHub; this branch only rewires local files so go-live becomes a
short, ordered, reversible procedure.

## What the wiring change does

| File | Change |
|---|---|
| `.github/workflows/daily-factory.yml` | Production step now runs `python engine/strength_main.py` (was `python main.py`, the love orchestrator). Same 3 secrets (`YT_CLIENT_ID` / `YT_CLIENT_SECRET` / `YT_REFRESH_TOKEN`). The `OPENROUTER_API_KEY` env is **removed** — the Spanish engine is code-only, no LLM layer. `dry_run` dispatches now run the engine with the secrets scrubbed from env (its contract: no secrets → render only, never upload). `backfill_only` / `rename_only` are explicit no-ops (love-pipeline modes with no engine equivalent). Memory-commit step additionally stages `engine/state.json`. Cron reduced to **one** daily slot, 10:11 UTC (≈13:11 Cairo), and `engine/requirements.txt` is installed alongside the root set. |
| `tools/gate.py` | Frozen grid synced to channel.yaml phase 1: `GRID_SHORT = ()`, `GRID_LONG = ("15:00",)`. |
| `engine/strength_main.py` | After a successful upload only, it now calls `factory_ledger.record_publish(...)` (below). A failed upload raises before the call; the dry-run branch never reaches it. A ledger-write failure warns but does not fail the run (the upload DID happen — the video is on YouTube, private with its publishAt booked). |
| `engine/src/factory_ledger.py` | **NEW (2026-11-29, the ledger fix).** Mirrors a successful publish into `data/state.json` in the old pipeline's exact format (see the gap section). Stdlib only; re-implements `src/ledger.py`'s save contract (validate → promote to `.bak` → atomic tmp+replace) without importing the love-pipeline stack. The workflow's memory-commit step already stages `data/state.json` + `.bak`, so no workflow change was needed for it. |
| `engine/src/compute_publish_at.py` | **RESTORED (2026-11-29, critical).** `upload.py` imports `compute_publish_at` but the module was never copied over with the engine — a secrets-present production run would have crashed at `strength_main`'s pre-flight import, before rendering. (Dry runs never import `upload`, which is why every earlier proof missed it.) Restored byte-identical in code to the English reference (`wire-strength/src/compute_publish_at.py`); only the header names this channel. The workflow's production step now also sets `PUBLISH_MODE: 'next-day'` explicitly, mirroring the English workflow. See the publish-timing section below. |

## The structural gap — CLOSED 2026-11-29 (the ledger fix)

The factory's safety machinery — the gate's 20h window, its
grid-hole detection, publish verification, crash-resume — all reads
**`data/state.json`**, the love orchestrator's ledger
(`last_run_ts`, booked `slots`, episode records). The phase-1
Spanish engine originally **never wrote that file** (its own ledger
is `engine/state.json`), so the gate always answered RUN and every
extra trigger would have published another episode.

**The fix:** after — and only after — a successful upload,
`strength_main.py` calls `engine/src/factory_ledger.py`'s
`record_publish()`, which writes exactly the fields the old
pipeline wrote (`src/orchestrator.py` end-of-cycle +
`_remember_slot`):

- `last_run_ts = int(time.time())` and `last_run` = the Cairo date
  (the gate's 20h window reads `last_run_ts`);
- `slots.long` gains **today's and tomorrow's** `15:00` Cairo
  instants (ISO, tz-aware — the format `youtube.next_slot()` used
  to produce), pruned to the last 2 days. Tomorrow's booking is
  load-bearing: at any trigger after 22:00, the gate's hole logic
  looks at *tomorrow's* 15:00 slot, and the old evening cycle
  survived its own pinger precisely because it always booked the
  next day's grid. Tomorrow's production is not blocked by it —
  by its 13:11 cron, the 20h window has elapsed and the gate RUNs
  on window expiry regardless of holes;
- an episode record appended with `status: "done"` (never
  `in_progress` — that would make the gate RUN a resume), the
  video id in `ids.long`, tagged `source: "spanish-engine"`.

Proven locally in a scratch copy with a stubbed upload (the real
ledgers were never touched): gate vs unmarked state → `RUN (1 grid
hole: today 15:00)`; after the stub publish → `SKIP (last cycle
0.0h ago)`; simulated 22:00 / 22:25 pinger fires → no holes, SKIP;
failed-upload and dry-run paths → `data/state.json` byte-identical,
gate still RUNs (no false stamp).

## Publish timing — the true design (corrected 2026-11-29)

Earlier drafts of this document (and of the workflow header)
claimed the engine "publishes immediately". **That was wrong.**
The engine was copied from the English uploader, whose design is:

- Each run uploads its episode as **Private** with a booked
  `publishAt` (`engine/src/upload.py` → `compute_publish_at()`).
- `PUBLISH_MODE=next-day` (LOCKED, set explicitly in the workflow,
  mirroring the English one): **publishAt = tomorrow's 13:00 UTC =
  15:00 Africa/Cairo**, guaranteed ≥30 min in the future.
- So the pipeline runs **a day ahead**: the episode produced on
  day N goes public on day N+1 at 15:00 Cairo. The daily cadence
  is unchanged; there is a one-day pipeline lag, exactly like the
  English channel. The factory ledger's booked slots (today's +
  tomorrow's 15:00 Cairo instants) line up with this: tomorrow's
  booked slot IS the publishAt instant of today's upload.
- Proven 2026-11-29 in a stubbed secrets-present harness (mocked
  network, fake credentials): the flow reached the upload call
  with `privacyStatus: "private"` and
  `publishAt: "2026-11-30T13:00:00Z"` for a simulated run on
  2026-11-29 — tomorrow 15:00 Cairo, exact. The full pre-flight
  import chain (`upload` → `metadata`, `compute_publish_at`;
  `factory_ledger`; `thumbs`; `render5`) now completes cleanly.

**One inherited caveat (documented, deliberately NOT "fixed"):**
13:00 UTC equals 15:00 Cairo only outside Egypt's DST months; in
summer (EEST, UTC+3) it lands at 16:00 Cairo. This is the locked
English reference's own behaviour (its constant is 13:00 UTC) and
the Spanish module is kept byte-identical to it — diverging would
desync the twins. If a summer 16:00 publish ever matters, change
BOTH channels together, deliberately.

What phase 1 still does NOT have (unchanged, accepted):

1. **No crash-resume.** A run that dies mid-render loses the day
   (the single slot won't retry). The failure Issue still fires
   (the engine's exit code fails the workflow step). (The
   workflow's verify step does exist and alerts on videos still
   not public past its 2-day grace window — with publishAt
   booking, that grace is measured against the booked slot.)
2. `gate.py`'s `CYCLE_HOUR = 22` still encodes the old evening-cycle
   model. Left untouched deliberately: with one slot + watchdog off
   it is not load-bearing. Revisit in phase 1.5.

**Phase 1.5 (optional hardening, already scoped in
engine/README-ES.md):** fold the render into `src/orchestrator.py`
+ `src/youtube.py` for quota ledgering, crash-resume and the
verify pass. No longer required for safe gating — the ledger fix
above covers that — and publishAt booking turned out to be
already present in the engine's own uploader (this section).

## The cron-job.org pinger — verdict: HARMLESS once the ledger fix is in

Facts: the pinger fires **19:00 + 19:25 UTC** and dispatches
`daily-factory` via the GitHub API (that's a `workflow_dispatch`;
with the workflow's `gated` input defaulting to true, the gate
treats it like a schedule event).

- **While workflows are disabled** (today): its dispatches fail
  against a disabled workflow. Harmless noise, nothing uploads.
- **After go-live, with the ledger fix merged:** its 22:00 Cairo
  fires reach a gate that can finally say "already produced
  today" — today's publish booked today's + tomorrow's 15:00
  slots and stamped `last_run_ts` hours earlier, so both fires
  answer **SKIP** and cost ~15 seconds of runner time. It even
  becomes a weak backup: if a day's production somehow never
  landed, the evening fire heals it (window elapsed + a real
  hole → RUN).
- **Pausing it is now OPTIONAL cleanup, not a prerequisite.**
  Reasons one might still pause it (Habl's cron-job.org login,
  whenever convenient): two pointless dispatches a day, and its
  original evening-cycle purpose is gone. Nothing in the
  checklist below waits on it.

## Ordered go-live checklist

Prerequisites (channel side, separate track):
- [ ] Rebrand applied in Studio (name La Prueba de Fuerza, handle
      @LaPruebaDeFuerza, Ren avatar, Spanish banner, ES description)
      and all love-psychology videos set to Private.
- [ ] Bank depth decided: bank-es/ holds **6 episodes** (1–6, on
      `spanish-engine`; this branch's merge brings them together)
      — at 1/day the machine starves on day 7 (`BANK EMPTY` exit,
      no upload, green run — silent starvation). The bulk bank
      stays parked until the English bank update (Habl's order);
      go-live with 6 is a conscious, dated decision, not a default.

Code side:
- [ ] 1. **Merge and push:** merge `go-live-wiring` →
      `spanish-engine`, then `spanish-engine` → `main`, and push.
      This order matters: the gate and build jobs check out
      `ref: main`, and the watchdog dispatches `--ref main` —
      workflows only ever run what's on `main`. (The ledger fix
      rides this same merge — it is on `go-live-wiring`.)
- [ ] 2. **Re-enable ONLY `daily-factory`** (Actions tab →
      daily-factory → Enable workflow). **Leave `watchdog`
      DISABLED** — kept as phase-1 discipline (its hourly
      heartbeats are no longer dangerous now that the gate can
      SKIP, but they buy nothing while one cron slot + the
      pinger's evening fires already cover the day).
      channel-check / verify-token / reconsent were never disabled
      and need nothing.
- [ ] 3. **First run — dry:** Actions → daily-factory → Run
      workflow, tick `dry_run`. Expect: gate bypassed, engine
      renders episode 1, log ends with the DRY RUN line, **no**
      upload, and a memory commit that includes `engine/state.json`
      showing the episode as rendered/done. A dry run writes
      NOTHING to `data/state.json` (the ledger fix only fires
      after a real upload — verified in the local proof). ⚠️ Note:
      a dry run still marks the episode done in the engine ledger
      — the first real run will publish episode **2**. If that's
      not acceptable, reset `engine/state.json` to
      `{"published": [], "done_scripts": []}` in a follow-up commit
      before step 4. (The local proof video of episode 1 already
      exists, so going straight to step 4 is also defensible —
      decide once, consciously.)
- [ ] 4. **First real run:** Run workflow again, `dry_run`
      unticked, `gated` left at its default (true). Watch the run
      live: token pre-flight OK → render → upload → factory-ledger
      stamp → memory commit (which must include BOTH
      `engine/state.json` and `data/state.json`). Then confirm in
      YouTube Studio: the video exists with Spanish
      title/description and thumbnail attached — as **Private /
      Scheduled**, NOT public: its publishAt is **tomorrow 15:00
      Cairo** (the pipeline runs a day ahead; see the
      publish-timing section). It goes public on its own at that
      instant; check the channel page after 15:00 Cairo the next
      day to see it live.
- [ ] 5. **First scheduled day:** let the 10:11 UTC slot fire on
      its own. Verify: exactly ONE episode produced that day,
      memory commit landed on `main`, and the episode produced
      the day before went public at 15:00 Cairo. Bonus check the
      same evening: the pinger's 22:00 Cairo fire should show a
      gate **SKIP** in its run log — the ledger fix working live.
- [ ] 6. **Monitor for 3 days:** one episode/day, no failure
      Issues, `engine/state.json` growing by one entry/day,
      `data/state.json`'s `last_run_ts` advancing daily. Only
      after 3 clean days consider phase-1.5 work or re-enabling
      the watchdog.
- [ ] Optional cleanup (any time, Habl): pause/delete the
      cron-job.org pinger jobs. No longer a prerequisite — with
      the ledger fix they only ever draw a gate SKIP (see the
      verdict above).

## Rollback

- **Stop everything (seconds):** Actions → daily-factory →
  Disable workflow. That is the state the repo is in right now;
  nothing can fire.
- **Undo the wiring (minutes):** `git revert` the merge on `main`
  (or re-merge the pre-wiring `spanish-engine` state) and push.
  The love pipeline code is untouched by this branch and returns
  as production exactly as before — though its channel content
  is privated, so reverting is a stop-gap, not a resurrection.
- **Undo a bad publish:** set the video to Private in YouTube
  Studio. If the engine ledger already recorded it, also remove
  its entry from `engine/state.json` (`published` +
  `done_scripts`) in a small commit, or the episode number is
  skipped forever. The factory ledger's stamp in `data/state.json`
  can stay — it truthfully records that a production happened
  that day, and the gate skipping the rest of that day is the
  desired behaviour.
- **Ledger reset (start the bank over):** commit
  `engine/state.json` as `{"published": [], "done_scripts": []}`.

## Corrections to engine/README-ES.md found during wiring

1. Its step 1 says the factory's "gate/watchdog/verify machinery
   is unchanged" — true as code; as behaviour it only became true
   with the 2026-11-29 ledger fix, which makes the engine write
   the state that machinery reads (see the gap section above).
2. Its step 2 pinger warning was correct for the pre-fix wiring;
   since the ledger fix it is downgraded to optional cleanup —
   the gate now SKIPs the pinger's evening fires (see the verdict
   section above).
3. It doesn't mention that a workflow `dry_run` needs the secrets
   scrubbed from env (the engine keys upload purely on secret
   presence) — now handled in the workflow itself.
