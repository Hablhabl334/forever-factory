# engine/ — La Prueba de Fuerza (Spanish Strength engine)

The Spanish content engine that replaces the love-psychology brain of
this factory. It is the English Wire-Strength system (The Strength
Test) copied in and localised — same renderer, same Ren art, same
test-first bank format — speaking Spanish end to end.

## Layout

- `strength_main.py` — entry point. Renders the next unrendered
  episode from `bank-es/`; uploads ONLY if the 3 YouTube secrets are
  in the environment (same dry-run contract as the English main.py).
- `src/` — renderer stack copied from Wire-Strength (`render.py`,
  `render2.py`, `render3.py`, `render5.py`, `thumbs.py`,
  `metadata.py`, `learn.py`, `upload.py`), with these ES changes:
  - Kokoro voice default `em_alex` (Spanish, male), `lang="es"`.
  - Kokoro model files default to this repo's vendored copies
    (`../assets/voice_kokoro/kokoro-v1.0.int8.onnx` +
    `voices-v1.0.bin`) — no downloads, the shipped machine is
    self-contained. `WS_KOKORO_MODEL` / `WS_KOKORO_VOICES` /
    `WS_KOKORO_VOICE` / `WS_KOKORO_LANG` override.
  - Edge-TTS fallback voice `es-ES-AlvaroNeural`.
  - Every hardcoded spoken/displayed English string in render5 /
    render2 localised (roadmap lines, tease, end card, safety card,
    SUSCRÍBETE pill, TRABAJO/DESCANSO/RONDA timer, route rows…).
  - `end_segment` reads the next episode from `bank-es/`.
- `bank-es/001–003.json` — the first three English bank episodes
  (the balance-test trilogy) translated into natural Spanish: same
  structure, timings, beats, art references and numbers; titles in
  the skinny-guy identity formula style of the English published
  titles ("Chicos delgados vs. chicos grandes: …", "Los grandes
  fallan … (es puro nervio)", "Por qué los chicos delgados vencen…").
- `channel.json` — Spanish channel identity (single source of truth;
  bank scripts use the `{channel}` token, resolved at render time).
- `assets/` — Ren pose library + anatomy plates + anchors/citations/
  manifest + CC BY music beds (Kevin MacLeod, credited automatically
  by the upload metadata, exactly like the English channel).
- `state.json` — engine-local render ledger (published/done_scripts).

## Voice

Kokoro-82M vendored in this repo ships three Spanish voices:
`ef_dora` (F), `em_alex` (M), `em_santa` (M, novelty). The channel
uses **em_alex** — Ren is male and the English narrator is male.
`em_santa` must never be used. Base speed 1.05 mirrors the English
engine's locked setting.

## Production wiring (when Bestie/Habl green-light go-live)

1. `daily-factory.yml` production step calls
   `python engine/strength_main.py` (with the repo's 3 secrets in
   env) instead of the love orchestrator's story pipeline. The
   factory's gate/watchdog/verify machinery is unchanged.
2. BEFORE re-enabling any workflow: sync `tools/gate.py`'s frozen
   grid with channel.yaml (long 15:00 Cairo, no shorts in phase 1)
   and pause/delete the cron-job.org pinger's old love-grid jobs if
   they would double-fire.
3. Uploads in phase 1 go through `engine/src/upload.py` (simple
   immediate publish). Migrating the render into
   `src/orchestrator.py` + `src/youtube.py` (publishAt grid booking,
   quota ledger, resume) is the phase-1.5 hardening step — the
   machinery is kept intact for exactly that.
4. Shorts = phase 2 (English Shorts bolt-on design applies).

## Hard rules honoured

- Code-only: no LLM/AI API calls anywhere in the render path.
- No zoom/pan anywhere (camera static; owner law).
- Workflows stay DISABLED until a local Spanish proof passes the
  narration check and Habl approves the push.
