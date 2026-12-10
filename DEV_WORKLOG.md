# DEV_WORKLOG.md — read this first (for any Claude session continuing this work)

Keep this file updated after every change. Newest entries at the bottom of "Log".

## Ground rules (set by the user)
- **Work ONLY in `/home/keerthana/thrisha/Night_light_developer`** (dev clone, git branch `dev`).
- **NEVER change `/home/keerthana/thrisha/NightLight_Live`** (production, serves port 8099). Read-only checks only, and only if needed.
- Before every action, check it cannot affect production (containers, port 8099, subnet 10.202.0.0/24, live NAS data).
- Do not commit / push / merge unless the user asks. Explain the plan first and wait for "accept" before changing code.
- Release flow: commit on `dev` → push `origin dev` → PR/merge `dev` into `main` → `git pull` in production. Untracked files (`.env`, `data/`, `outputs/`, `logs/`) do NOT travel via git.
- Repo: `https://github.com/DatawhizThrisha/nightlight_satellite.git` (branches `dev`, `main`).
- User-visible pronouns/identity: don't assume; keep personal details out of external requests.

## Environment facts
| | Production | Dev |
|---|---|---|
| Folder | `/home/keerthana/thrisha/NightLight_Live` | `/home/keerthana/thrisha/Night_light_developer` |
| Compose | `docker-compose.yml` | `docker-compose.split.yml` + `docker-compose.dev.yml` |
| Project / containers | `nightlight-split` / `nightlight-split-{backend,frontend}` | `nightlight-dev` / `nightlight-dev-{backend,frontend}` |
| Port | 8099 | **8199** |
| Subnet | 10.202.0.0/24 | 10.203.0.0/24 |
| Data | live NAS `.../Common_Team/Night_Light_data` (read-write) | live NAS **read-only** + private sandbox `.../Common_Team/Night_Light_split_sandbox` |
| Scheduler | on | OFF (`JPSS_NO_SCHEDULER=1`) |

- NOTE (observed 2026-12-09): `NightLight_Live` is currently checked out on branch `dev` (not `main`), git status clean. Worth confirming with the user which branch production should track before the first release.
- NAS root: `/mnt/satellite_nets_2/Medium_Satellite_Image/Common_Team/`.
- Start dev stack: `docker compose -f docker-compose.split.yml -f docker-compose.dev.yml up -d --build` (run in the dev folder). Stop: same with `down`.
- Health: `curl localhost:8199/health`. Frontend only rebuild: add `frontend` at the end of the `up` command.
- Dev `.env` untouched (split compose does not mount it, so `token_configured:false`; scheduler is off anyway).
- `dev/make_sandbox.sh` rebuilds the sandbox (reads live NAS, writes only the sandbox). The sandbox is a stale snapshot: `pngs_bright` has 38 files vs 44 on live NAS (missing e.g. 2026-12-08).

## Log

### 2026-12-09 — dev environment created (DONE)
- Copied production folder → `Night_light_developer` (`cp -a`, includes its own `.git`, on branch `dev`). Production untouched.
- Added `docker-compose.dev.yml` (untracked/new): overrides project name, container names, image names, subnet so dev can never collide with / recreate production containers. (Plain `docker-compose.split.yml` alone reuses production's project name `nightlight-split` and subnet — do NOT run it without the dev override.)
- Dev stack built and healthy on :8199; production verified still up and healthy on :8099.

### 2026-12-09 — Task: DNB layer background transparent instead of black (IN PROGRESS)
Goal (user): the DNB layer background must be transparent so the dark OSM basemap shows through and only night-lit pixels are drawn.

Findings:
1. Frontend added a black rectangle (`#000`, opacity 0.92) under DNB images: `frontend/app.js` ~line 2658 (`dnb-black-base`, main DNB layer) and ~2709 (`updateRawDnbLayer`, raw DNB layer).
2. `/api/v1/intensity/dnb/{date}.png` (`service/jpss_live/api.py` ~line 4048) serves, in order: `outputs/pngs_bright/{date}.png` → legacy `pngs/mercator` → `pngs_fallback/{date}.png` → renders a fallback on the fly.
   - `pngs_bright` (made by `jpss_live/dnb_render.py colorize`) and `pngs_raw` (via `tools/build_raw_dnb_layers.py`, same `colorize`) are ALREADY transparent where unlit (live 2026-12-08 pngs_bright: 94% alpha 0).
   - The on-the-fly **fallback** renderer (`api.py` ~lines 4150-4200, "Black Marble" colour ramp, `a[smooth_mask] = 255`) paints an OPAQUE dark navy background (2026-12-08 fallback: 80% opaque, mean RGB ≈ 27,31,56). Its swath edges appear as diagonal dark bands.
3. In dev the sandbox lacks `pngs_bright/2026-12-08.png`, so dev served the opaque fallback → user's screenshot still showed a navy background. (A cached copy was written to `Night_Light_split_sandbox/outputs/pngs_fallback/2026-12-08.png` by a test request; sandbox only.)

Done so far (dev folder only, NOT committed):
- `frontend/app.js`: removed both black backdrop rectangles (and their `dnbBackdrop` pane setup); raw layer cache key `?v=raw1` → `?v=raw2-transparent`. Dev frontend rebuilt.

DONE 2026-12-09 (user said go; dev folder + sandbox only, NOT committed, production untouched):
- Fix 1: refreshed sandbox. `dev/make_sandbox.sh` aborted on a harmless rsync race (live log file `data/logs/jpss_ui.jsonl` changed mid-copy; `set -e` stopped it before the outputs step), so the outputs rsync was run manually with the script's exact command (no --delete). Sandbox `pngs_bright` now 44 files (= live). Stale sandbox `pngs_fallback/2026-12-08.png` deleted.
  Tip: if make_sandbox.sh hits that log race again, re-run it or run the outputs rsync + mkdir lines by hand.
- Fix 2: `service/jpss_live/api.py` fallback renderer (~line 4150): alpha is now `clip((log1p(radiance)-0.45)/(1.4-0.45),0,1)*255` (0 for dim background, opaque by ~3 nW) instead of flat 255; still 0 outside `smooth_mask`. Backend rebuilt in dev.
- Verified (dev :8199): 2026-12-08 served from `pngs_bright` = 94% transparent. Fallback tested by temporarily moving the sandbox bright file aside (restored afterwards, fallback cache deleted): 77% transparent, no near-opaque navy background (before the fix: 80% opaque).
- Still to do: user to visually confirm in browser (hard refresh). Then, only if asked: commit on `dev`.
- Deploy note: after this reaches production, old opaque files in production `outputs/pngs_fallback/` stay cached until deleted (ask the user first; production change).

(Original proposal, kept for reference)
Proposed next:
1. Refresh sandbox: re-run `dev/make_sandbox.sh` (reads live NAS, writes only the sandbox; no production impact) and delete the stale `pngs_fallback/2026-12-08.png` in the sandbox. Then dev uses the same transparent `pngs_bright` as production.
2. Make the fallback renderer in `api.py` transparent too: alpha ramps with brightness (0 for dim background) instead of flat 255. Code change in dev folder only; reaches production ONLY after merge to main + pull there. After deploy, delete stale opaque `outputs/pngs_fallback/*.png` caches (in production this is a deliberate separate step — ask the user first).
3. Re-test in browser at http://<host>:8199 (hard refresh Ctrl+Shift+R): DNB Layer + raw DNB on, OSM Dark visible, only lights drawn.

Not touched / out of scope unless asked: AOI timeline black backdrop (`aoiTl.backdrop`), `raw_dnb._colorize` (used for AOI frames), `frontend/economic_boom.js` (still lists `dnbBackdrop` in a hide-panes list; harmless).

### Production impact checklist (verified 2026-12-09)
- `NightLight_Live`: git clean, `frontend/app.js` mtime unchanged (2026-12-08), containers `nightlight-split-*` up 29h healthy, `localhost:8099` → 200.
- Everything above only touched the dev folder, the dev containers, and the sandbox folder.

### 2026-12-10 download crash fix (dev folder only, NOT committed, production untouched)
- Cause: `fotress_store/downloader.py` `fetch_named` crashed with FileNotFoundError (got.is_file() then got.stat()/replace on a staged file that vanished on the NAS). The primary downloader died and the scheduler fell back to the old downloader (download/download.py) for that cycle (seen 2026-12-09 06:01, 08:02, 10:04), delaying nights.
- Fix: the staged-file move is wrapped in try/except OSError (logs a [WARN], file is retried next cycle).
- NOT fixed here (out of scope, asked to fix only the download): night_needs_processing mtime loop, zombies, status feedback.

### 2026-12-10 zombies + scheduler log (dev folder only, NOT committed, production untouched)
- Remote `origin/dev` == local HEAD 887433a: no extra fixes there.
- Zombies: 5 `<defunct>` python3.12 in production, all children of the API (PID 7). `api.py` `/pattern/run` Popen'd a detached job and never waited -> zombie. Fix: daemon reaper thread (`process.wait()`); the two `stop()` methods now `wait(timeout=5)` after kill.
- Log: `AutoPipelineManager.toggle` logged "scheduler set to ENABLED" on every call even when unchanged -> now only on a real change. Stage loop prints "[PROCESS] still running (PID, N min elapsed, no new output yet)" every 5 min (HEARTBEAT_SECONDS) when a stage is silent.
- tests: service/tests/test_auto_pipeline_reliability.py 8 passed.
- Production zombies/process 48631 NOT touched (production). Zombies go away only when the production API restarts; ask the user first.

### 2026-12-10 endless re-process loop fix (dev folder only, NOT committed, production untouched)
- Cause: `night_needs_processing` compared raw-file mtimes with the nightly raster. The downloader re-verifies/re-touches files already on the NAS, so every finished night looked "late" -> `process_new_data.py --force` again (2026-12-08 ran 3x+).
- Fix (`service/jpss_live/auto_pipeline.py`): `_mark_done` records `processed_n_dnb`/`processed_n_geo` (also once as baseline for nights processed before this existed, when a raster exists). With a baseline, late DNB/geo granules are detected by COUNT (cloud masks keep their own `processed_n_cld` rule); mtimes are no longer used. Without a baseline the old mtime rule runs once (so the next cycle of 2026-12-08 reprocesses one last time, then records the baseline and the loop ends).
- Test added: `test_touched_raw_files_do_not_re_process_a_night_with_a_recorded_baseline`. test_fotress_daily_cycle.py all pass; test_auto_pipeline_reliability.py is flaky on ORIGINAL code too (1 random failure per run, different test each time) - not caused by this change.
- Deploy (user's flow): commit on `dev` -> PR dev->main -> `git pull` in NightLight_Live -> rebuild/restart `nightlight-split-backend` (this also clears the zombies, but kills any running stage).

### 2026-12-10 config-flip audit (dev folder; committed on `dev`, NOT pushed)
- Production symptom: scheduler `enabled` flips to false ~10-30 s after being turned on, with no toggle request; the file reverts to an old snapshot (state of 11:16:25). Not the test stack, not night-satellite-*, not the nightlight-live.timer (only `docker compose up -d`), not stale memory (restart did not help). Writer unknown.
- `auto_pipeline.py`: `[CONFIG-AUDIT]` log lines: (a) every `enabled` change this process writes (pid, thread, call stack), (b) `enabled` changed in the file by ANOTHER writer (this process did not write it; file mtime/owner uid). `_update_config` no longer saves defaults over a config that could not be read.
- test: `test_config_audit_names_a_foreign_writer_and_an_unreadable_file_is_never_overwritten`.
- After deploy: when it flips again, grep `auto_pipeline.log` for `CONFIG-AUDIT`. "ANOTHER writer" => the writer is outside this process (other machine/container); the pid/uid/mtime help to find it.

### 2026-12-10 processing step-6 crash + dashboard live status (dev folder only, NOT committed, production untouched)
- Production symptom: `process_new_data.py` step 6 died with FileNotFoundError renaming `pngs_bright/2026-12-09.tmp.png` (CIFS). Scheduler retried the whole script: step 1 (NAS rescan, 20-30 min, silent) ran again; `pngs_bright/2026-12-09.png` stayed MISSING (the web copy was lost, step 4 was skipped by the checkpoint, step 6 only looks at files that exist in pngs_bright). Dashboard just said "Running" with a stale `last_status` ("STOPPED ... 2026-12-08").
- Root causes: (1) make_web_pngs decided "already halved" from the `_full` original (always >= 6000 px) so EVERY run re-halved ALL files (big write/rename window on CIFS) and a re-rendered night never replaced its stale `_full` original; fixed temp name, plain rename. (2) Resume did not rebuild a lost PNG and always rescanned the NAS.
- Fixes: `tools/make_web_pngs.py` (decide from the web file; unique `<name>.<pid>.tmp.png`; `safe_replace` = retry 6x then copy+delete; removes stale tmp > 1 h; rebuilds a missing web copy from `_full`; a re-rendered full-size night replaces its `_full` original). `tools/build_filter_masks.py` uses the same safe writer. `tools/process_new_data.py`: when the checkpoint says step 3 is done it reuses `data/manifest.csv` (no 20-30 min rescan), and step 4 re-runs if a night's bright PNG is missing.
- Dashboard: `AutoPipelineManager.stage_detail()` parses `[step n/6]` lines, tracks attempt n/N and time since last output; exposed as `stage_detail` in `/api/v1/auto-pipeline/status` and as `next_run.detail` in `/api/v1/pipeline-health`. UI (`app.js` Daily ingestion stage line, `pipeline_health.js` Next-run KPI) shows e.g. "Processing · night 9 Dec · attempt 2/3 (an earlier attempt failed) · step 1/6: rescanning raw archive · no output for 7 min". `last_status` is now set to `RUNNING: night X` at cycle start (shown "Running now"), so an old STOPPED/ERROR text no longer lingers.
- Tests: new `test_make_web_pngs_rebuilds_missing_web_copy_skips_halved_and_survives_a_flaky_rename`; test_auto_pipeline_reliability + test_fotress_daily_cycle: 21 passed. Dev stack rebuilt (:8199 healthy); sandbox 2026-12-08 web PNG deleted and rebuilt by the new code (3100x2627, no tmp left). Live stage_detail not exercised end-to-end (dev scheduler is OFF); only the unit test + status shape (`stage_detail: {}` when idle).
- Production repair still needed AFTER deploy (ask user first): `outputs/pngs_bright/2026-12-09.png` is missing and `2026-12-09.tmp.png` leftovers exist in pngs_bright and pngs_bright_full; re-running `python tools/make_web_pngs.py` (new version) in the production backend container rebuilds it from `pngs_bright_full/2026-12-09.png` and cleans the tmp files (>1 h old).
- Deploy: commit on `dev` -> PR dev->main -> `git pull` in NightLight_Live -> rebuild `nightlight-split-backend`/frontend (restart kills a running stage).

### 2026-12-10 prod browser still showed the black DNB backdrop (committed on dev)
- Cause: same code/images on 8099 and 8199 (md5 of app.js and merged.png identical), but index.html still loaded `app.js?v=restyle-11` - the version string was not bumped when the backdrop was removed on 2026-12-09, so browsers that had cached it kept the old app.js (black rectangle at 0.92 opacity under the DNB layer hides the basemap; dev on a new origin had no cache).
- Fix: app.js ?v=restyle-12, pipeline_health.js ?v=restyle-7, nginx `location ~* \.(js|css)$ { Cache-Control: no-cache }`. RULE: bump the ?v= of any changed script/css in index.html.

### 2026-12-10 new India boundary (dev folder + 8199 only, committed? NO - uncommitted; production untouched). NOTE: the API reads a SECOND copy, service/assets/india_boundary_web.geojson (identical to the frontend one before); the build script now writes both.
- User supplied `/home/keerthana/thrisha/india-boundary.geojson` (20 MB, 867k points, 36 state features, CRS84, props `st_name`; 2 features have no name, 1 invalid geometry; names have typos e.g. Aasam/Sikkam/Tamil Naidu; ~6 deg2 larger than the old file = disputed territory included).
- Everything (map, `/api/aoi/countries*`, `_india_boundary_shapes`, AOI tools) reads `frontend/assets/india_boundary_web.geojson`, so that file was REPLACED (old one in git history). Too heavy to ship raw -> `tools/build_india_boundary_web.py <src> [tol]` simplifies (0.002 deg ~200 m, topology kept, make_valid, 5-decimal coords): 1.27 MB, 36 features, props st_name/STATE/country. Differs from the full file by 0.127 of 296.6 deg2.
- `app.js` boundary URL got `?v=2026-12-10`, app.js ?v=restyle-13 (cache bust).
- Not touched: `india_boundary 3.geojson` (57 MB, unused), `neighboring_countries.geojson`, `world-administrative-boundaries.geojson`.
