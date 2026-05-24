# RTLS Diagnostic Assistant

A command-line diagnostic tool for Bluetooth Low Energy / Real-Time Location System support issues on the **Kontakt.io** platform.

Given a symptom report, it walks through the Kontakt.io data path layer by layer, isolates the fault, and produces a structured escalation package — ready to act on or paste into Zendesk / Jira.

---

## Why I built this

In a Customer Technical Support role for a Bluetooth Low Energy / Real-Time Location System platform, the core skill is **diagnostic discipline under customer pressure**: isolating a fault to the right layer of the data path before escalating, and escalating with a package — not a question.

I built this tool to implement that methodology concretely against the Kontakt.io stack. The symptom types, device names, LED states, alert terminology, and recommended fixes are all grounded in Kontakt.io's actual product documentation (Portal Light, Kio Cloud, Device Health, Anchor Beacon 2, Smart Badge, and so on).

---

## How it works

The Kontakt.io data path has five layers:

```
Smart Badge / Asset Tag
        ↓  Bluetooth Low Energy broadcast
Portal Light (Gateway)
        ↓  Wi-Fi uplink
Network / Wi-Fi Uplink
        ↓
Kio Cloud (Backend Ingestion)
        ↓  REST API / Data Streams
Application / Dashboard Layer
```

The tool asks targeted questions at each layer and stops as soon as the fault is isolated. Walk order is determined by scope and symptom:

| Scope | Walk order |
|---|---|
| Single device | Device → Portal Light → Network → Kio Cloud → Application |
| Zone / area | Portal Light → Network → Kio Cloud → Application |
| Systemic | Network → Kio Cloud → Application |

Certain symptoms short-circuit the tree:
- **Low Battery alert** → Device layer confirmed immediately
- **Portal Light offline** → starts at Portal Light
- **Location delayed** → starts at Network

---

## Installation

```bash
git clone <repo-url>
cd rtls-diagnostic-assistant
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## Usage

### Interactive mode (live support session)

```bash
python main.py
```

Walks through:
1. Customer and site details
2. Symptom type (aligned to Kio Cloud Device Health alert states)
3. Device type (Smart Badge / Nano Tag / Asset Tag / Portal Light / Anchor Beacon 2)
4. Scope (single device / zone / systemic)
5. Portal Light LED state (Green / Red / Orange / Blue)
6. Recent changes in the last 48 hours

Then runs the diagnostic tree and outputs a structured escalation package. Optionally saves to `sessions/` as JSON and plain text.

### Demo mode (no input required)

```bash
python demo.py
```

Runs a pre-scripted scenario: multiple Smart Badges showing "Not Seen" in the Operating Room Suite following a Kio Cloud firmware update. Portal Light LED is Orange (pending config conflict). Demonstrates the full pipeline without interaction.

---

## Example output

```
╭─────────────────────────────────── Ticket ───────────────────────────────────╮
│   Customer            St. Mary's Regional Hospital                           │
│   Site                Main Building                                          │
│   Symptom             Device 'Not Seen' in Kio Cloud / Device Health         │
│   Device Type         Smart Badge (staff wearable)                           │
│   Scope               zone                                                   │
│   Affected            Operating Room Suite, 3rd floor                        │
│   Portal Light LED    Orange / Amber                                         │
╰──────────────────────────────────────────────────────────────────────────────╯

                    Diagnostic Summary
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Layer                         ┃ Result                  ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ Smart Badge / Asset Tag       │ Not checked             │
│ Portal Light (Gateway)        │ ⚠ SUSPECTED FAULT LAYER │
│ Network / Wi-Fi Uplink        │ Not checked             │
│ Kio Cloud (Backend Ingestion) │ Not checked             │
│ Application / Dashboard Layer │ Not checked             │
└───────────────────────────────┴─────────────────────────┘

Evidence Collected
  • Portal Light LED is Orange — pending config conflict
  • Recent firmware update — Portal Light may have rebooted and not yet stabilised

Recommended Next Steps
  1. LED Orange / Amber: Pending config conflict. Clear the stale Wi-Fi config
     in Kio Cloud Panel → re-push.
  2. Recent firmware update: allow 5 minutes for the automatic reboot to
     complete, then recheck 'Last Seen' in Device Health.
  ...

Logs and Data to Collect
  □ Portal Light identifier and model (Portal Light 2 / Portal Light 2 IR)
  □ 'Last Seen' timestamp for the Portal Light in Kio Cloud
  □ Portal Light firmware version
  ...

╭───────────────────────────── Escalation Target ──────────────────────────────╮
│ Resolve in-session (config fix) or dispatch on-site for hardware swap        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

---

## Project structure

```
rtls-diagnostic-assistant/
├── main.py          # Entry point — interactive mode
├── demo.py          # Pre-scripted demo — no input required
├── models.py        # Data classes and enums (Layer, SymptomType, DeviceType, etc.)
├── intake.py        # Symptom intake — guided question flow
├── diagnostic.py    # Decision tree — per-layer checks and walk-order logic
├── escalation.py    # Escalation package — terminal display and disk save
└── requirements.txt
```

---

## Tech stack

- **Python 3.12**
- **[Rich](https://github.com/Textualize/rich)** — terminal formatting (panels, tables, rules, colour)

---

## Terminology reference

All terminology follows Kontakt.io's official product documentation.

| Term | What it means |
|---|---|
| Portal Light | Kontakt.io's BLE-to-Wi-Fi gateway (current model: Portal Light 2) |
| Smart Badge | Wearable staff tag in ID card holder form factor with duress button |
| Nano Tag | Disposable wearable tag for patients |
| Asset Tag | BLE tag for equipment (infusion pumps, wheelchairs, etc.) |
| Anchor Beacon 2 | Wall/ceiling stationary BLE reference device for zone definition |
| Kio Cloud | Kontakt.io's cloud platform for device management and location data |
| Device Health | Kio Cloud module for monitoring device status and configuring alert rules |
| Last Seen | Timestamp field tracking when a device last reported data to Kio Cloud |
| Deployment Status | Must be set to "Deployed" in Device Health for alert rules to fire |
| Beacon Lost | Event emitted by a Portal Light when a tag exits its range |
| Telemetry Stream | Stream of device health data (battery, temperature, humidity, acceleration) |
| Presence Stream | Stream of proximity and zone dwell-time data |
