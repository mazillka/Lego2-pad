---
phase: quick/260730-sgf
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - src/frickpad/glide.py
  - src/frickpad/tracker.py
  - src/frickpad/diag.py
  - src/frickpad/uinput.py
  - tests/test_glider.py
  - tests/test_grabwatcher.py
  - tests/test_migration.py
  - tests/test_modewatcher.py
  - tests/test_evdev.py
  - tests/test_tracker.py
  - tests/test_physics.py
  - tests/test_config.py
  - tests/test_config_perms.py
  - tests/test_gamescope.py
  - tests/test_reload.py
  - tests/test_plugin_backend.py
  - plugin/main.py
  - device/frickpad.service
  - plugin/plugin.json
  - plugin/package.json
  - plugin/src/index.tsx
  - plugin/src/panel-helpers.ts
  - plugin/tests/panel-helpers.test.ts
  - deploy.sh
  - deploy-plugin.sh
  - setup.md
  - device/VERIFY-phase-01.md
  - device/VERIFY-phase-02.md
  - device/VERIFY-phase-03.md
  - device/patch-inputplumber.py
  - device/MIGRATION-frickpad.md
  - docs/superpowers/plans/2026-07-30-ggglide-daemon.md
  - docs/superpowers/specs/2026-07-30-ggglide-daemon-design.md
  - docs/superpowers/specs/2026-07-30-decky-plugin-design.md
  - .claude/CLAUDE.md
  - .planning/PROJECT.md
autonomous: true
requirements: [QUICK-RENAME-01]

must_haves:
  truths:
    - "`python3 -m pytest -q` from the repo root reports 208 passed, zero collection errors, after the package directory rename (D-01, D-06)"
    - "`pnpm test` in plugin/ reports 38 passing, including the parity test that opens the real daemon source file by path (D-04, D-06)"
    - "`pnpm run build` in plugin/ succeeds and the QAM panel identifies itself as FrickPad (D-04, D-08)"
    - "The systemd unit the plugin backend drives and the unit file shipped in device/ carry the same name, so systemctl calls from the root-flagged backend hit a unit that exists (D-02)"
    - "A fresh run of deploy.sh + deploy-plugin.sh would install the daemon at ~/frickpad and the plugin at ~/homebrew/plugins/frickpad (D-03, D-05)"
    - "No occurrence of the old project name survives outside historical docs, the migration runbook, and the IOrot courtesy-credit lines (D-07, D-09)"
    - "An operator can retire the old unit, plugin dir, and config dir on the device from a written runbook without losing the hand-tuned config (D-09)"
  artifacts:
    - src/frickpad/ (8 modules, moved via git mv so history follows)
    - device/frickpad.service
    - device/MIGRATION-frickpad.md
    - plugin/plugin.json and plugin/package.json with name "frickpad"
  key_links:
    - "plugin/main.py UNIT constant <-> device/frickpad.service unit filename — a mismatch makes every toggle_service call target a nonexistent unit"
    - "plugin/main.py DEFAULT_CONFIG_PATH <-> device/frickpad.service ExecStart --config path — a mismatch means the panel edits a file the daemon never reads"
    - "plugin/tests/panel-helpers.test.ts glidePyPath <-> src/frickpad/glide.py — the test reads the real daemon file to prove field-for-field parity; a stale path breaks the only automated daemon/frontend contract check"
    - "deploy-plugin.sh rsync destination <-> plugin.json name <-> ~/homebrew/logs/<name> staleness grep — all three must agree or the deploy staleness check silently reports NOT FOUND"
---

<objective>
Rename this project end to end from "ggglide" to "FrickPad": Python daemon package, systemd unit, device config paths, Decky plugin identity and QAM display name, deploy scripts, both test suites, and the operator docs. Ship a written device-migration runbook so the next deploy can cut the device over without losing the hand-tuned config.

Purpose: the project name is changing; every identifier that encodes the old name (module path, unit name, plugin dir, log dir, env vars, on-device config dir) has to move together or the daemon, the root-flagged plugin backend, and the deploy scripts stop agreeing with each other.

Output: a repo that builds, typechecks, and passes both test suites under the new name, plus `device/MIGRATION-frickpad.md` describing the one-time device cutover.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/STATE.md
@.claude/CLAUDE.md

@src/ggglide/glide.py
@plugin/main.py
@plugin/src/index.tsx
@deploy-plugin.sh
@setup.md
</context>

<scope_decisions>

The user's rename scope, keyed for traceability:

| ID | Decision |
|----|----------|
| D-01 | Python daemon package `src/ggglide/` -> `src/frickpad/` (module imports, entry points, logger names) |
| D-02 | systemd unit `ggglide.service` -> `frickpad.service` (unit file, systemctl references in daemon docs, plugin backend `plugin/main.py` which manages the unit, deploy scripts) |
| D-03 | Config paths: any old-name-bearing config file paths and directories |
| D-04 | Decky plugin identifiers: `plugin/plugin.json` name, `plugin/package.json` name, QAM display name in `plugin/src/*.ts*`, device plugin dir `~/homebrew/plugins/<name>` and log path `~/homebrew/logs/<name>` |
| D-05 | Deploy scripts: `deploy.sh`, `deploy-plugin.sh` |
| D-06 | Tests: `tests/` and `plugin/tests/` references |
| D-07 | Docs: `setup.md` / `docs/` mentions; KEEP a courtesy credit to the original idea source IOrot/ggglide — the upstream project keeps its name, only OUR project renames |
| D-08 | Naming convention: display name **FrickPad**; lowercase **frickpad** for package names, unit name, file paths, env-var stems where lowercase/uppercase-stem is conventional |
| D-09 | Cover the LOCAL repo rename plus deploy-script updates so the NEXT deploy installs under the new names; document the device-side transition but execute nothing over SSH; leave `.planning/phases/` archives untouched |

## Explicit non-goals (do NOT rename these)

- `glide.py`, `glide_steps`, `Glider`, `GLIDE_HOST`, `flick_velocity` — these are module/function/physics names and a deploy-host env var, not the project name. Leave every one of them exactly as-is.
- Config document **keys** — verified against `config.example.json`: not one key encodes the project name. There is no config-schema migration in this task.
- `.planning/phases/**` and `.planning/research/**` — workflow history, frozen (D-09).
- `.planning/STATE.md` "Accumulated Context" decision log — history, frozen.
- Dependency versions. No package is added, removed, or upgraded.

<!-- planner-discipline-allow: ggglide -->
The literal old name necessarily appears throughout this plan's prose — it is the subject of the task. The repo-wide negative gate in Task 3 excludes `.planning/`, where this plan file lives, so the plan cannot invalidate its own gate.

</scope_decisions>

<multi_source_coverage_audit>

| Source | Item | Covered by |
|--------|------|-----------|
| GOAL | Repo builds and tests green under the new name | Task 1 verify, Task 2 verify |
| CONTEXT D-01 | Python package rename | Task 1 |
| CONTEXT D-02 | systemd unit rename (unit file + plugin backend + deploy + docs) | Task 1 (unit file, `plugin/main.py`), Task 2 (deploy scripts), Task 3 (docs) |
| CONTEXT D-03 | Config paths | Task 1 (`DEFAULT_CONFIG_PATH`, unit `ExecStart --config`), Task 2 (deploy dir), Task 3 (docs + migration `mv`) |
| CONTEXT D-04 | Decky plugin identity + display name + device dirs | Task 2 |
| CONTEXT D-05 | Deploy scripts | Task 2 |
| CONTEXT D-06 | Both test suites | Task 1 (pytest), Task 2 (plugin tests) |
| CONTEXT D-07 | Docs + IOrot credit retained | Task 3 |
| CONTEXT D-08 | Naming convention applied | Task 1/2/3 mapping table |
| CONTEXT D-09 | Migration documented, not executed; history frozen | Task 3 |

No MISSING items. No RESEARCH.md or REQUIREMENTS.md applies (quick task, no research phase).

</multi_source_coverage_audit>

<naming_mapping>

Apply these three substitutions. They are **not** uniform across files — check the column before sweeping.

| Pattern | Replacement | Applies to |
|---------|-------------|------------|
| `ggglide` | `frickpad` | Everything **except** `plugin/src/index.tsx` and prose/headings that name the project to a human |
| `ggglide` | `FrickPad` | `plugin/src/index.tsx` (every hit there is a user-visible display string), plus doc headings and prose naming the project |
| `GGGLIDE` | `FRICKPAD` | Env-var stems: `GGGLIDE_LOG_CMD` -> `FRICKPAD_LOG_CMD`, `GGGLIDE_CONFIG_PATH` -> `FRICKPAD_CONFIG_PATH` |

Baseline occurrence census (measured, excluding `node_modules`/`.git`/`.planning`): 277 lowercase, 13 uppercase, across 34 files.

Recommended mechanics: `git mv` for the directory (so history follows), then a scripted sweep over an explicit file list rather than hand edits — 277 sites is past the point where hand edits reliably catch string-literal couplings. On macOS `sed -i` needs an empty backup arg: `sed -i '' 's/ggglide/frickpad/g' <files>`. The two test suites are the gate that proves the sweep was complete.

</naming_mapping>

<tasks>

<task type="tracer">
  <name>Task 1: Rename the Python spine — package, systemd unit, plugin backend, both under a green pytest run</name>
  <precondition>`python3 -m pytest -q` currently passes from the repo root (measured baseline: 208 passed, Python 3.9.6, `pytest.ini` sets `pythonpath = src plugin`). If the baseline is already red, stop — this task's gate cannot distinguish a rename defect from a pre-existing failure.</precondition>
  <files>src/frickpad/glide.py, src/frickpad/tracker.py, src/frickpad/diag.py, src/frickpad/uinput.py, tests/test_glider.py, tests/test_grabwatcher.py, tests/test_migration.py, tests/test_modewatcher.py, tests/test_evdev.py, tests/test_tracker.py, tests/test_physics.py, tests/test_config.py, tests/test_config_perms.py, tests/test_gamescope.py, tests/test_reload.py, tests/test_plugin_backend.py, plugin/main.py, device/frickpad.service, device/patch-inputplumber.py</files>
  <action>
This is the tracer slice: it wires the new name through every runtime layer at once — Python module path, systemd unit, root-flagged plugin backend — and proves the whole spine with one real end-to-end gate (the full pytest suite, which includes a parity test that reads both the daemon source and the plugin backend source).

Rename the package directory with `git mv src/ggglide src/frickpad` so git records a rename rather than a delete+add. Then sweep the lowercase substitution across the files listed above (D-01, D-02, D-08). `src/frickpad/__init__.py` is empty and `evdev.py`, `gamescope.py`, `physics.py` have no hits — they move with the directory and need no edit.

The sites that a partial sweep misses are all **string literals coupled across file boundaries** — verify each of these pairs moved together, because each is asserted by a test:

- `logging.getLogger("ggglide")` in `glide.py` and `logging.getLogger("ggglide-plugin")` in `plugin/main.py` (D-01).
- Atomic-write temp prefixes: `.ggglide-migrate-` in `glide.py`'s `migrate_v1_to_v2`, and `.ggglide-plugin-` in `plugin/main.py` — the latter is asserted verbatim by two leftover-file checks in `tests/test_plugin_backend.py`.
- `monkeypatch.setattr("ggglide.glide.fcntl", ...)` — five string-target sites in `tests/test_grabwatcher.py`. String targets do not fail at import time; they fail at call time with a confusing AttributeError if missed.
- `plugin/main.py`'s `UNIT` constant and the timeout-message assertion in `tests/test_plugin_backend.py` that embeds `systemctl start <unit>`.
- `VirtualMouse.__init__`'s default `name` in `uinput.py` and the two assertions on that exact string in `tests/test_evdev.py`. This string is the uinput device name the compositor sees, so it is also what the KDE Flat-acceleration setting keys off — that consequence gets documented in Task 3, not fixed here.
- `ids=["ggglide.glide", "plugin.main"]` in `tests/test_config_perms.py`'s parametrize, plus that file's docstrings referencing both source paths.
- Argparse `description=` strings and the `python3 -m ggglide.<mod>` usage lines in the module docstrings of `glide.py` and `diag.py` (D-01).

Config-path and unit coupling (D-02, D-03): in `plugin/main.py` set `CONFIG_PATH_ENV` to `FRICKPAD_CONFIG_PATH` (uppercase stem per D-08) and `DEFAULT_CONFIG_PATH` to `/home/deck/frickpad/config.json`. Rename the unit file with `git mv device/ggglide.service device/frickpad.service` and update its `Description`, `ExecStart` (both the `-m frickpad.glide` module and the `--config /home/deck/frickpad/config.json` path), `WorkingDirectory`, and `Environment=PYTHONPATH` to `/home/deck/frickpad`. The `ExecStart --config` path and `plugin/main.py`'s `DEFAULT_CONFIG_PATH` must name the same file — if they diverge the QAM panel writes a config the daemon never reads, and the failure is silent.

`device/patch-inputplumber.py` has one prose mention in its module docstring; update it.

Leave `glide.py` / `glide_steps` / `Glider` alone — module and physics names, not the project name.
  </action>
  <verify>
    <automated>python3 -m pytest -q 2>&1 | tail -3</automated>
    <automated>test ! -d src/ggglide && test -d src/frickpad && test -f device/frickpad.service && test ! -f device/ggglide.service</automated>
    <automated>grep -rIn -i ggglide src tests plugin/main.py device/frickpad.service device/patch-inputplumber.py; test $? -eq 1</automated>
  </verify>
  <done>pytest reports `208 passed` with zero collection errors. `src/ggglide/` no longer exists and `git status` shows the eight modules as renames, not delete+add. `device/frickpad.service`'s `ExecStart --config` path and `plugin/main.py`'s `DEFAULT_CONFIG_PATH` are byte-identical strings. No occurrence of the old name survives in `src/`, `tests/`, `plugin/main.py`, or `device/`'s two touched files.</done>
</task>

<task type="auto">
  <name>Task 2: Rename the Decky plugin identity, QAM display name, and both deploy scripts</name>
  <precondition>`plugin/node_modules` exists and pnpm 9 is on PATH (measured: pnpm 9.15.0, node v22.22.2) — `pnpm typecheck`/`test`/`build` cannot run otherwise, and this task has no other gate.</precondition>
  <reversibility rating="costly">Changing `plugin.json`/`package.json` `name` orphans the plugin already installed at `~/homebrew/plugins/ggglide` on the live device: Decky will register the next deploy as a separate plugin rather than an upgrade. Recovery is a manual device-side cleanup (Task 3's runbook), not a git revert.</reversibility>
  <files>plugin/plugin.json, plugin/package.json, plugin/src/index.tsx, plugin/src/panel-helpers.ts, plugin/tests/panel-helpers.test.ts, deploy.sh, deploy-plugin.sh</files>
  <action>
Plugin identity (D-04, D-08): set `name` to `"frickpad"` — lowercase — in both `plugin/plugin.json` and `plugin/package.json`. Lowercase is load-bearing here, not cosmetic: Decky derives the on-device log directory `~/homebrew/logs/<name>` from this value, and `deploy-plugin.sh`'s staleness check greps exactly that path. A mixed-case name would leave the deploy script grepping a directory that does not exist and reporting `NOT FOUND` on every otherwise-successful deploy. Also update `plugin.json`'s `publish.description` prose to name FrickPad. Do not touch `flags`, `api_version`, `version`, `type`, or any dependency entry.

Frontend display strings (D-04, D-08): in `plugin/src/index.tsx` every one of the twelve hits is user-visible — eight `toaster.toast({ title: ... })` calls, the `<PanelSection title=...>` header, and `definePlugin`'s `name` plus its `titleView` `<div>` text. All twelve take the **display** spelling FrickPad, not the lowercase form. This is the one file where the lowercase sweep from Task 1 must not be applied.

`plugin/src/panel-helpers.ts`'s six hits are all comments citing the daemon source path — those take the lowercase form (`src/frickpad/glide.py`), since they name a filesystem path.

`plugin/tests/panel-helpers.test.ts` has one hit and it is load-bearing, not a comment: `glidePyPath` is a `path.join` that opens the real daemon source to prove the frontend's preset defaults match the daemon's `DEFAULT_PRESET` field for field. Point it at `src/frickpad/glide.py`. If this is missed the test throws on a missing file rather than failing an assertion, so read the failure message carefully.

`deploy.sh` (D-05): the rsync destination becomes `"$HOST:frickpad/"`, and the two echoed helper commands become `cd frickpad && sudo PYTHONPATH=. python3 -m frickpad.diag` / `... -m frickpad.glide`. Leave `GLIDE_HOST` alone — it names the deploy host, not the project.

`deploy-plugin.sh` (D-05, D-04): four `homebrew/plugins/ggglide` sites (the `MKDIR_ARGS` array, the `RSYNC_ARGS` destination, the chown-remediation hint echoed on rsync failure, and the final "Deployed to" echo) become `frickpad`; the `~/homebrew/logs/ggglide/*.log` candidate log command becomes `frickpad`; and all six `GGGLIDE_LOG_CMD` sites become `FRICKPAD_LOG_CMD` (usage comment, dry-run notice, the `-n` guard, the `TRIED` entry, the `eval`, and the two closing hint echoes). Leave `GLIDE_HOST` alone here too.

After editing, run `pnpm run build` in `plugin/` so `dist/` is regenerated under the new display name — a stale `dist/` would deploy the old name regardless of the source edits, and Task 3's repo-wide gate deliberately covers `dist/` to catch exactly that.
  </action>
  <verify>
    <automated>cd plugin && pnpm typecheck && pnpm test 2>&1 | tail -8</automated>
    <automated>cd plugin && pnpm run build</automated>
    <automated>git diff --quiet plugin/pnpm-lock.yaml</automated>
    <automated>bash -n deploy.sh && bash -n deploy-plugin.sh && grep -q 'homebrew/plugins/frickpad' deploy-plugin.sh && grep -q 'homebrew/logs/frickpad' deploy-plugin.sh && grep -q 'FRICKPAD_LOG_CMD' deploy-plugin.sh && grep -q 'frickpad.diag' deploy.sh && grep -q 'frickpad.glide' deploy.sh</automated>
    <automated>grep -rIn -i ggglide plugin/src plugin/tests plugin/plugin.json plugin/package.json deploy.sh deploy-plugin.sh; test $? -eq 1</automated>
  </verify>
  <done>`pnpm test` reports 38 pass / 0 fail, `pnpm typecheck` is clean, `pnpm run build` succeeds. `plugin/pnpm-lock.yaml` is unmodified (no dependency drift). Both deploy scripts parse under `bash -n` and reference the new plugin dir, log dir, and env var. `plugin.json` and `package.json` both carry `"name": "frickpad"`; every user-visible string in `index.tsx` reads FrickPad.</done>
</task>

<task type="auto">
  <name>Task 3: Update operator docs, write the device migration runbook, keep the IOrot credit</name>
  <files>setup.md, device/VERIFY-phase-01.md, device/VERIFY-phase-02.md, device/VERIFY-phase-03.md, device/MIGRATION-frickpad.md, docs/superpowers/plans/2026-07-30-ggglide-daemon.md, docs/superpowers/specs/2026-07-30-ggglide-daemon-design.md, docs/superpowers/specs/2026-07-30-decky-plugin-design.md, .claude/CLAUDE.md, .planning/PROJECT.md</files>
  <action>
`setup.md` is this repo's primary operator doc (there is no README.md) — 14 hits (D-07). The H1 heading takes the display spelling FrickPad; everything else there is a path, unit name, module invocation, or env var and takes the lowercase/uppercase-stem form: the `cd frickpad && ... -m frickpad.diag|glide` commands, the `scp deck@<IP>:frickpad/swipe.bin` line, the `device/frickpad.service` install block with `systemctl enable --now frickpad`, the kwriteconfig `--group "frickpad virtual mouse"` line, `~/homebrew/plugins/frickpad/`, the chown remediation hint, and both `FRICKPAD_LOG_CMD` mentions.

Add the courtesy credit (D-07) as a short line near the top of `setup.md`: the idea is a port of [ggglide](https://github.com/IOrot/ggglide) (AutoHotkey, Windows); the upstream project keeps its name and all code here is original. Keep the token `IOrot` on that same line — the repo-wide gate below whitelists credit lines by matching `IOrot`, so a credit split across two lines would fail the gate.

`device/VERIFY-phase-0{1,2,3}.md` (34 hits) are re-runnable device checklists, not frozen history — a stale unit name in them makes every `systemctl`/`journalctl` command in them wrong on the next run. Sweep them to lowercase `frickpad`, including the `/home/deck/frickpad/config.json` paths and `FRICKPAD_LOG_CMD` in phase-02.

`docs/superpowers/**` (3 files, 92 hits) are **date-stamped point-in-time snapshots**, and `.planning/PROJECT.md` plus `.planning/research/FEATURES.md` reference two of them by exact path — paths this task cannot fix, because D-09 freezes `.planning/`. So do not rewrite their bodies and do not rename the files. Instead prepend one italic banner line to each: this project was renamed to FrickPad on 2026-07-30; occurrences of the former name in this document refer to this project under that name, except the IOrot link, which points at the unrelated upstream. This preserves the `[ggglide](https://github.com/IOrot/ggglide)` credit already living in the daemon-design spec (D-07) at zero risk.

`.claude/CLAUDE.md` (4 hits) is current-state project instruction, so update it: the `## Project` heading and description take FrickPad; keep the existing "Порт идеи IOrot/ggglide (Windows AutoHotkey)" clause intact on its line; update the `~/homebrew/plugins/frickpad` mention in the stack notes and the `ggglide.service` mention in the constraints.

`.planning/PROJECT.md` — minimal only, per D-09: the H1 and the one description line (keeping the IOrot clause on that line). Leave line 30's milestone checklist and every `.planning/STATE.md` decision-log entry alone; those are history.

Then write `device/MIGRATION-frickpad.md` — the one-time device cutover for `deck@192.168.50.76`, to be run by hand at the next deploy (D-09). **Execute nothing over SSH in this task.** The runbook must state, in this order and marked as an ordering requirement rather than a suggestion:

1. Stop and disable the old unit and remove it from `/etc/systemd/system/`, then `systemctl daemon-reload` — before anything enables the new unit. Two daemons live at once both grab the same touchpad evdev node and both create a uinput mouse; the symptom is doubled or fighting cursor motion, not a clean error.
2. `mv ~/ggglide ~/frickpad` — a **move**, not a fresh deploy. The hand-tuned `config.json` lives in that directory and `deploy.sh` runs without `--delete`, so a fresh deploy would leave the old directory orphaned and start the daemon on defaults. Note that the config document itself needs no edit: no config key encodes the project name.
3. `rm -rf ~/homebrew/plugins/ggglide ~/homebrew/logs/ggglide` — the old plugin dir still holds a root-flagged backend pointing at a unit that no longer exists, and Decky will otherwise show both plugins.
4. Redeploy: `./deploy.sh`, then install the unit (`sudo cp device/frickpad.service /etc/systemd/system/ && sudo systemctl enable --now frickpad`), then `./deploy-plugin.sh`.
5. Re-apply the KDE Flat pointer-acceleration profile — the uinput device name changed, so the existing `kcminputrc` entry keyed on the old device name no longer matches and acceleration silently reverts to the default curve. Include the `kwriteconfig6 ... --group "frickpad virtual mouse" --key PointerAccelerationProfile 1` command plus the `qdbus6 ... reconfigure` follow-up, and add a pointer to this runbook from `setup.md`'s deploy section (without repeating the old name on that pointer line).
  </action>
  <verify>
    <automated>test -f device/MIGRATION-frickpad.md &amp;&amp; grep -qi iorot setup.md &amp;&amp; grep -q 'frickpad virtual mouse' setup.md &amp;&amp; grep -q 'systemctl enable --now frickpad' setup.md</automated>
    <automated>grep -rIn -i ggglide . --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=.planning --exclude-dir=.pytest_cache --exclude-dir=superpowers --exclude=MIGRATION-frickpad.md | grep -v -i iorot; test $? -eq 1</automated>
    <automated>head -5 docs/superpowers/specs/2026-07-30-ggglide-daemon-design.md | grep -qi frickpad &amp;&amp; grep -q 'github.com/IOrot/ggglide' docs/superpowers/specs/2026-07-30-ggglide-daemon-design.md</automated>
    <human-check>Read `device/MIGRATION-frickpad.md` start to finish and confirm each step is copy-pasteable against `deck@192.168.50.76` and that the ordering rationale in steps 1-3 is stated, not implied. Nothing in this task contacts the device; the cutover happens manually at the next deploy.</human-check>
  </verify>
  <done>`device/MIGRATION-frickpad.md` exists and covers all five steps in the stated order with rationale for the ordering. The repo-wide grep finds no surviving old-name occurrence outside `docs/superpowers/`, the migration runbook, `.planning/`, and lines carrying the IOrot credit. The three superpowers docs each open with a rename banner and the daemon-design spec still links the upstream IOrot repo. `setup.md`'s H1 and `.claude/CLAUDE.md`'s Project section name FrickPad while keeping their IOrot credit clauses.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| Decky plugin backend -> systemd / filesystem | The backend runs with the `root` flag and issues `systemctl` against a unit name and writes a config file at a path, both of which this rename moves |
| Mac deploy scripts -> device over ssh/rsync | Deploy scripts write into `~/frickpad` and `~/homebrew/plugins/frickpad` on the device as `deck` |
| Repo -> package registry | `pnpm install` runs during Task 2's build |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-QR-01 | Tampering | `plugin/main.py` `UNIT` vs `device/frickpad.service` | high | mitigate | Both are changed inside Task 1 and pinned by that task's negative grep plus the `test -f device/frickpad.service` assertion; a root-flagged backend calling `systemctl` on a nonexistent unit would report failure on every toggle |
| T-QR-02 | Denial of Service | Old and new daemon both running on the device | high | mitigate | Migration runbook step 1 disables and removes the old unit *before* step 4 enables the new one, with the doubled-touchpad-grab symptom spelled out so the ordering is not treated as optional |
| T-QR-03 | Tampering (silent config loss) | `~/ggglide/config.json` vs `~/frickpad/config.json` | medium | mitigate | Runbook step 2 uses `mv` on the whole directory rather than a fresh deploy; `deploy.sh` carries no `--delete`, so nothing is destroyed if the operator deviates. Task 1 asserts the unit's `--config` path and the backend's `DEFAULT_CONFIG_PATH` name the same file |
| T-QR-04 | Spoofing | Stale `~/homebrew/plugins/ggglide` left registered in Decky | medium | mitigate | Runbook step 3 removes the old plugin and log dirs; noted in Task 2's `reversibility` block as the cost of the `plugin.json` name change |
| T-QR-05 | Tampering (supply chain) | `pnpm install` during Task 2 | medium | mitigate | Zero dependency changes — `git diff --quiet plugin/pnpm-lock.yaml` is an automated gate. No package is installed, so the Package Legitimacy Gate is not triggered and no audit table is required |
| T-QR-06 | Elevation of Privilege | `FRICKPAD_CONFIG_PATH` env override on a root-flagged backend | low | accept | Only the variable's *name* changes; the D-25 default-path behavior and its validation are untouched by this task, and the override remains operator-supplied on a single-owner device |
</threat_model>

<verification>
Run from the repo root after all three tasks:

1. `python3 -m pytest -q` -> `208 passed` (baseline parity, D-01/D-06)
2. `cd plugin && pnpm typecheck && pnpm test && pnpm run build` -> 38 pass, clean build (D-04/D-06)
3. `git diff --quiet plugin/pnpm-lock.yaml` -> no dependency drift
4. Repo-wide old-name gate (D-07/D-09):
   `grep -rIn -i ggglide . --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=.planning --exclude-dir=.pytest_cache --exclude-dir=superpowers --exclude=MIGRATION-frickpad.md | grep -v -i iorot; test $? -eq 1`
5. `git status` shows `src/ggglide/* -> src/frickpad/*` and `device/ggglide.service -> device/frickpad.service` as renames
6. `.planning/phases/` is untouched: `git status --porcelain .planning/phases` is empty (D-09)
</verification>

<success_criteria>
- Both test suites green at their measured baselines (208 pytest, 38 plugin) with no test deleted or skipped to get there
- The plugin frontend builds and the QAM panel titles itself FrickPad
- Daemon module path, systemd unit, on-device config dir, plugin dir, log dir, and both env-var stems all carry the new name and agree with each other
- Deploy scripts would install under the new names on the next run; nothing was executed against the device
- `device/MIGRATION-frickpad.md` documents the cutover including the config-preserving `mv` and the KDE pointer-profile re-apply
- The IOrot/ggglide courtesy credit survives in `setup.md`, `.claude/CLAUDE.md`, and the daemon-design spec
- `.planning/phases/` and the STATE.md decision log are byte-identical to before
</success_criteria>

<output>
Create `.planning/quick/260730-sgf-full-rename-of-the-project-from-ggglide-/260730-sgf-SUMMARY.md` when done.
</output>
