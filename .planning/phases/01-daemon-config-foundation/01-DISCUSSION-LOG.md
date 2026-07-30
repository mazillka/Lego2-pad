# Phase 1: Daemon config foundation - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-07-30
**Phase:** 1-Daemon config foundation
**Areas discussed:** Preset schema shape, Migration destination, Auto-mode vs manual, Curve baseline feel, SIGHUP failure handling

---

## Preset schema shape

| Option | Description | Selected |
|--------|-------------|----------|
| Physics only | Preset = 6 physics params; tick/device_filter/tap-click/grab global | |
| Physics + behavior toggles | Behavior flags also switch with the preset | ✓ |
| Everything per-preset | Whole config swaps per preset | |

| Option | Description | Selected |
|--------|-------------|----------|
| Fixed IDs + label | custom1..3 keys + editable display label field | ✓ |
| Fixed IDs only | custom1..3, no labels | |

| Option | Description | Selected |
|--------|-------------|----------|
| tap-click only | Per-preset: physics + tap_click_in_gamescope; grab stays global | ✓ |
| tap-click + grab | Both toggles per-preset | |

**User's choice:** Physics + tap_click_in_gamescope per preset; fixed IDs with labels; grab_in_gamescope stays global.

---

## Migration destination

| Option | Description | Selected |
|--------|-------------|----------|
| custom1 + active | v1 values → custom1 ("Migrated"), becomes active; default stays clean | ✓ |
| Into default | Tuned values become the default preset | |
| All slots seeded | v1 values copied into all 3 custom slots | |

| Option | Description | Selected |
|--------|-------------|----------|
| config.example.json | Shipped example values + curve baseline as immutable default | ✓ |
| Your device tuning | Snapshot Legion Go 2 tuning as default | |

**User's choice:** Migrate to custom1 (active); default = shipped example values.

---

## Auto-mode vs manual

| Option | Description | Selected |
|--------|-------------|----------|
| Mode wins | Every transition applies that mode's preset; manual choice stateless | ✓ |
| Manual sticks | Manual pins preset until re-enable/reboot | |

| Option | Description | Selected |
|--------|-------------|----------|
| Yes, 'none' allowed | Assignment = preset id or null (leave preset alone) | ✓ |
| Always assigned | Both modes must point at a preset | |

**User's choice:** Stateless mode-wins; null assignments allowed as the opt-out.

---

## Curve baseline feel

| Option | Description | Selected |
|--------|-------------|----------|
| 0=linear, 1=expo | curve=1.0 reproduces today's exponential; default ships 1.0 | ✓ |
| 0=expo, 1=linear | Opposite dial direction | |

| Option | Description | Selected |
|--------|-------------|----------|
| Match expo distance | Distance always equals today's exponential total | |
| You decide | Planner picks cleanest distance-preserving formulation | ✓ |

**User's choice:** 0=linear/1=expo with 1.0 default; distance math at Claude's discretion.

---

## SIGHUP failure handling

| Option | Description | Selected |
|--------|-------------|----------|
| Keep old, log | All-or-nothing reload; invalid config keeps current in-memory config | ✓ |
| Clamp & apply | Clamp out-of-range values, reject only unparseable JSON | |
| Fall back to default | Invalid config → switch to default preset | |

| Option | Description | Selected |
|--------|-------------|----------|
| Fill from defaults | Missing keys defaulted, unknown keys ignored with log line | ✓ |
| Strict schema | Incomplete config = invalid | |

| Option | Description | Selected |
|--------|-------------|----------|
| Next flick | Atomic swap; in-flight glide finishes under old params | ✓ |
| Immediate for globals | Globals apply instantly, physics next flick | |

**User's choice:** Keep-old-and-log, defaults-filling loader, next-flick application.

## Claude's Discretion

- Distance-preservation math for curve (constant glide distance across curve range)
- Per-parameter validity bounds
- v1 backup file during migration (recommended)
- Exact config v2 JSON layout within decided constraints

## Deferred Ideas

None — discussion stayed within phase scope.
