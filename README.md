# Family Bell

A **Home Assistant custom integration** that brings back the spirit of Google Family Bell: **scheduled spoken reminders** on your HA-managed **media players**, with **switches, buttons, and modes** designed to surface cleanly through **HomeKit Bridge** into Apple Home.

All scheduling, logic, and delivery stay in Home Assistant. Apple Home is a **lightweight remote** (Siri, scenes, automations) — not a replacement for HA.

---

## Phase 1 — Product + technical architecture

### Integration structure

| Area | Role |
|------|------|
| `models.py` | `Bell`, `BellSchedule`, `BellRuntime`, `GlobalState` — serializable domain objects |
| `storage.py` | JSON `Store` (`.storage/family_bell`) for bells + global state + merged options |
| `schedule_util.py` | Next-fire calculation with `zoneinfo`, DST, exception dates |
| `conditions.py` | Rule types (`not_vacation`, `not_quiet_hours`, `school_day`, templates, …) |
| `delivery.py` | Pipeline: optional chime → `tts.speak` → optional volume restore |
| `engine.py` | `async_track_point_in_time` per bell, debounce, logging, pause/skip/snooze |
| `coordinator.py` | `DataUpdateCoordinator` refreshes entity-facing snapshots |
| Platforms | `switch`, `sensor`, `binary_sensor`, `button`, `select` |
| `config_flow.py` / options | Initial entry + defaults (media player, TTS, chime URL, quiet window, timezone) |

### Entity model (HomeKit-oriented)

Expose to Apple Home (via Bridge) selectively:

- **`switch.family_bell_all_bells`** — master enable  
- **`switch.family_bell_vacation_mode`**, **`switch.family_bell_quiet_hours`**, **`switch.family_bell_school_day`** — household context  
- **`switch.family_bell_<group_slug>`** — one switch per **group** name (e.g. “School Morning”)  
- **`switch.family_bell_<bell_title_slug>`** — per-bell enable (title-based slug + stable `bell_id` in attributes)  
- **`select.family_bell_household_mode`** — single control: normal / vacation / school_day / quiet_override  
- **`button.family_bell_skip_next`**, **`button.family_bell_test_announcement`** — family-friendly actions  

Keep **internal / optional** in HomeKit:

- **`sensor.family_bell_next_ring`**, **`sensor.family_bell_last_event`** — diagnostics / dashboard  
- **`binary_sensor.family_bell_bells_paused`** — pause-all indicator  

**Siri-friendly naming:** use short group titles (“School Morning”, “Bedtime”) so bridged switch names read well in Apple Home.

### Services

| Service | Purpose |
|---------|---------|
| `family_bell.create_bell` / `update_bell` / `delete_bell` | CRUD (reloads config entry to register new entities) |
| `family_bell.trigger_now` | Fire now (optional `bell_id`) |
| `family_bell.skip_next` | Skip next occurrence |
| `family_bell.snooze` | Snooze one bell |
| `family_bell.pause_bell` / `pause_all` / `resume_all` | Pause controls |
| `family_bell.test_announcement` | One-off TTS test |

Optional `config_entry_id` on every service when multiple Family Bell entries exist.

### Scheduling strategy

- Each enabled bell gets a **single** `async_track_point_in_time` to its next UTC fire time.  
- After fire (or skip), next time is recomputed from `BellSchedule` + timezone + exception dates.  
- **Restart-safe:** storage reloads; engine reschedules on startup.  
- **Debounce:** short window prevents duplicate fires for the same bell.

### Delivery abstraction

`delivery.async_deliver_bell` is the single backend:

1. Validate `media_player` state  
2. Render `message` as a Jinja template (limited)  
3. Optional volume set  
4. Optional pre-chime `play_media`  
5. `tts.speak` (requires **TTS entity** in options)  
6. Restore volume / mute snapshot best-effort  

Future backends (e.g. notify, alternate TTS) can replace or wrap this function.

### Apple Home / HomeKit strategy

1. Add **HomeKit Bridge** in HA; include only the Family Bell entities you want in Apple Home.  
2. Prefer **group switches** and **household mode** for scenes: “Good night” → quiet + bedtime group off.  
3. Do **not** expect HomePod-native scheduling; HA remains the source of truth.  
4. Use **per-bell switches** only for bells you truly need in Siri — keeps Home uncluttered.

---

## Phase 2 — Repository layout

```text
custom_components/family_bell/   # integration package
examples/family_bell_routines.yaml
lovelace/family_bell_dashboard.yaml
tests/test_schedule_util.py
pyproject.toml
README.md
```

---

## Phase 3 — Backend (implemented)

Install by copying `custom_components/family_bell` into your HA `config` directory, restart, then **Settings → Devices & services → Add integration → Family Bell**.

Configure **options** for default `media_player`, **TTS entity**, optional default chime `media_content_id`, quiet hours window, and timezone override.

---

## Phase 4 — Lovelace / admin UI

HA has no built-in “app shell” for arbitrary CRUD. This integration uses:

1. **Options flow** for global delivery settings  
2. **Services** for bell CRUD and advanced actions (Developer Tools or scripts)  
3. **Entities** as the day-to-day UI (dashboard)  
4. Example view: `lovelace/family_bell_dashboard.yaml`

For a richer editor, pair with **Blueprint/script** patterns or a future small custom card; the **service API** is stable for that.

---

## Phase 5 — Example routines

See `examples/family_bell_routines.yaml` for commented `create_bell` payloads (school morning, homework, bedtime, trash night) and pause-until examples.

**Condition `type` values** (in `conditions` list):

- `not_vacation`, `not_quiet_hours`, `weekdays_only`, `school_day`, `home_occupied`, `house_not_away`, `not_manual_skip`, `media_idle_or_high_priority`, `template`, `state`

Each rule may include `params` (e.g. `entity_id` for `state` or `house_not_away`).

---

## Phase 6 — Install, usage, extension

### Requirements

- Home Assistant with a **`media_player`** target and a **`tts.*`** entity supporting **`tts.speak`**.  
- Python **3.11+** recommended (matches current HA); schedule code uses `zoneinfo`.

### Quick start

1. Copy integration into `config/custom_components/family_bell/`.  
2. Restart HA.  
3. Add integration; set options (TTS entity is **required** for spoken delivery).  
4. Call `family_bell.create_bell` from **Developer Tools → Services** (see examples).  
5. Add entities to a dashboard (`lovelace/family_bell_dashboard.yaml`).  
6. In HomeKit Bridge, expose selected switches/buttons/select.

### Tests (offline)

```bash
pip install pytest
pytest tests/
```

### Future enhancements

- Subentries or UI flow steps for bell CRUD without full reload  
- Pluggable delivery providers (notify, REST, multi-room sync)  
- Stronger “quiet hours” policy object (`QuietHoursPolicy`) separate from options  
- Blueprints for presets (School Morning, Bedtime, …)  
- Optional custom Lovelace card for timeline + editor  

---

## Non-goals (honest limits)

- No direct unsupported HomePod scheduling APIs.  
- No cloud dependency or telemetry in this integration.  
- TTS quality and latency depend on your HA TTS engine and network speakers.

---

## License

Use and modify for your household. Provide your own `manifest.json` `documentation` / `issue_tracker` URLs for public distribution.
