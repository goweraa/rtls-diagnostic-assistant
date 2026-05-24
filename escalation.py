"""
Escalation package generator.

Produces a structured output from a completed DiagnosticSession:
  - Terminal display (rich) with colour-coded diagnostic summary
  - JSON file saved to sessions/ directory
  - Plain-text version for pasting into Zendesk / Jira
"""

import json
import os
from datetime import datetime

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table

from models import DiagnosticSession, Layer

console = Console()

# ---------------------------------------------------------------------------
# Per-layer: next steps and logs to collect
# ---------------------------------------------------------------------------

_NEXT_STEPS: dict[Layer, list[str]] = {
    Layer.DEVICE: [
        "Confirm Deployment Status = 'Deployed' in Kio Cloud Device Health — alerts do not fire until this is set.",
        "Check the 'Last Seen' timestamp in Device Health. Record the exact time gap.",
        "Test the device in a known-good area within 5 metres of a Portal Light showing a Green LED.",
        "If still 'Not Seen': check battery level in Device Health. Replace device if below threshold.",
        "If battery is fine and device is still silent: hardware fault likely — arrange replacement.",
        "Note: battery consumption doubles when telemetry (sensor data) is enabled on the device.",
    ],
    Layer.PORTAL_LIGHT: [
        "LED Red (solid): Wi-Fi credentials are wrong or network is unavailable. "
        "Update credentials in Kio Cloud Panel → push to device.",
        "LED Orange / Amber: Pending config conflict. "
        "Clear the stale Wi-Fi config in Kio Cloud Panel → re-push.",
        "LED Blue (blinking): Connectivity or operational issue. "
        "Check network and review device state in Kio Cloud Panel.",
        "Portal Light offline in Kio Cloud: power cycle the device. "
        "If still offline after 5 minutes, escalate to Network layer checks.",
        "Recent firmware update: allow 5 minutes for the automatic reboot to complete, "
        "then recheck 'Last Seen' in Device Health.",
        "Verify Portal Light placement — coverage radius is up to 30 metres. "
        "Obstructions (metal ceilings, lead walls) reduce effective range significantly.",
    ],
    Layer.NETWORK: [
        "Confirm with the customer's IT team whether any firewall, VLAN, or Wi-Fi changes "
        "were made in the last 48 hours.",
        "Verify that the site's firewall allows outbound traffic to Kontakt.io / Kio Cloud "
        "server domains (required for Portal Light uplink).",
        "If Wi-Fi credentials changed: update the Wi-Fi config for all affected Portal Lights "
        "in Kio Cloud Panel and push.",
        "If multiple Portal Lights are affected: check the site's router and switch uptime, "
        "internet connection status, and DHCP lease availability.",
        "Portal Light requires a stable Wi-Fi connection — check signal strength at the "
        "device's physical location.",
    ],
    Layer.KIO_CLOUD: [
        "Verify the device's Deployment Status = 'Deployed' and it is assigned to the "
        "correct floor plan in Kio Cloud.",
        "Confirm the device appears in the Kio Cloud Device Health module and that no "
        "duplicate device entries exist.",
        "If multiple sites are affected: raise a platform incident with Kontakt.io support "
        "immediately. Provide site list and issue start timestamp.",
        "Check the Kontakt.io status page for any announced platform incidents.",
        "If the issue is API-related: verify the customer's API key is valid and has not "
        "expired (Kio Cloud → user icon → Security tab).",
    ],
    Layer.APPLICATION: [
        "Test the Kio Cloud Location and Occupancy API directly using the customer's API key "
        "to confirm whether the underlying data is correct.",
        "Verify the integration is pointed at the correct Kio Cloud API base URL: "
        "apps.cloud.us.kontakt.io",
        "Check the API key in use — confirm it has the correct permissions in Kio Cloud "
        "(user icon → Security tab).",
        "If the issue affects only one user: check user permissions in Kio Cloud and ask "
        "the user to clear browser or application cache.",
        "If all users are affected: collect error messages from the integration logs and "
        "escalate to Kontakt.io integration support.",
    ],
}

_LOGS_TO_COLLECT: dict[Layer, list[str]] = {
    Layer.DEVICE: [
        "Kio Cloud device identifier and device type (Smart Badge / Nano Tag / Asset Tag)",
        "Device firmware version (from Kio Cloud Device Management)",
        "'Last Seen' timestamp from Device Health at time of incident",
        "Battery level percentage from Device Health",
        "Floor plan name and zone/room assignment",
        "Deployment Status value (Deployed / Not Deployed)",
        "Screenshot of the Device Health entry for the affected device",
    ],
    Layer.PORTAL_LIGHT: [
        "Portal Light identifier and model (Portal Light 2 / Portal Light 2 IR)",
        "Portal Light LED colour at time of incident (ask on-site contact)",
        "'Last Seen' timestamp for the Portal Light in Kio Cloud",
        "Portal Light firmware version",
        "Count of devices the Portal Light was detecting before the incident",
        "Floor plan with Portal Light placement marked — identify coverage gap areas",
        "Screenshot of the Portal Light status in Kio Cloud Panel",
    ],
    Layer.NETWORK: [
        "Site network change log from the customer's IT team (last 48–72 hours)",
        "Firewall rules covering outbound traffic to Kontakt.io / Kio Cloud domains",
        "List and identifiers of all Portal Lights affected",
        "Wi-Fi SSID in use — confirm it matches what is configured in Kio Cloud Panel",
        "Router and switch uptime statistics",
    ],
    Layer.KIO_CLOUD: [
        "Kio Cloud account identifier / tenant identifier",
        "Device identifier(s) for all affected devices",
        "Screenshot of Deployment Status in Device Health",
        "Screenshot of device's floor plan and zone assignment in Kio Cloud",
        "Timestamp range of the issue (first affected → current)",
        "Any Kio Cloud Panel error messages or alerts visible",
    ],
    Layer.APPLICATION: [
        "Integration type (EMR, CMMS, custom application, or third-party platform)",
        "API endpoint URL in use (confirm against current Kio Cloud API docs)",
        "API key identifier — first 4 and last 4 characters only, never the full key",
        "Error messages and stack traces from the integration application logs",
        "Timestamp of the last successful API response",
        "API response body for a recent failed request (redact any patient data)",
    ],
}

_ESCALATION_TARGET: dict[Layer, str] = {
    Layer.DEVICE: "Resolve in-session or dispatch on-site contact for device swap",
    Layer.PORTAL_LIGHT: "Resolve in-session (config fix) or dispatch on-site for hardware swap",
    Layer.NETWORK: "Engage customer's IT team; loop in Kontakt.io Tier 2 if unresolved",
    Layer.KIO_CLOUD: "Escalate to Kontakt.io Tier 2 / Engineering with full session log",
    Layer.APPLICATION: "Escalate to Kontakt.io integration support with API logs",
}


# ---------------------------------------------------------------------------
# Package builder
# ---------------------------------------------------------------------------

def generate_escalation_package(session: DiagnosticSession) -> dict:
    report = session.report
    suspected = session.suspected_layer

    layers_checked = [r.layer.value for r in session.layer_results]
    layers_ruled_out = [r.layer.value for r in session.layer_results if not r.suspected]
    evidence = [e for r in session.layer_results for e in r.evidence]
    ruled_out_facts = [f for r in session.layer_results for f in r.ruled_out]

    next_steps = _NEXT_STEPS.get(suspected, [
        "No single layer isolated. Collect all available logs and escalate to Kontakt.io Tier 2.",
        "Include this session log, device identifiers, site name, and issue timestamps.",
    ]) if suspected else [
        "No single layer isolated. Collect all available logs and escalate to Kontakt.io Tier 2.",
        "Include this session log, device identifiers, site name, and issue timestamps.",
    ]

    logs = _LOGS_TO_COLLECT.get(suspected, [
        "All device identifiers and types involved",
        "All Portal Light identifiers and their LED states",
        "Full network change log from customer IT team",
        "Kio Cloud account identifier and affected floor plans",
        "Timestamp range of the incident",
    ]) if suspected else []

    escalation_target = _ESCALATION_TARGET.get(suspected,
        "Escalate to Kontakt.io Tier 2 with full session log"
    ) if suspected else "Escalate to Kontakt.io Tier 2 with full session log"

    return {
        "ticket": {
            "customer": report.customer_name,
            "site": report.site_name,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "symptom": report.symptom_type.value,
            "device_type": report.device_type.value,
            "scope": report.scope.value,
            "affected_area_or_device": report.affected_device_id or report.affected_area,
            "portal_light_led": report.portal_light_led or "Not recorded",
        },
        "diagnostic": {
            "layers_checked": layers_checked,
            "layers_ruled_out": layers_ruled_out,
            "suspected_layer": suspected.value if suspected else "Not isolated",
            "evidence": evidence,
            "ruled_out_facts": ruled_out_facts,
            "recent_changes_reported": report.recent_changes,
        },
        "action": {
            "recommended_next_steps": next_steps,
            "logs_to_collect": logs,
            "escalation_target": escalation_target,
        },
    }


# ---------------------------------------------------------------------------
# Terminal display
# ---------------------------------------------------------------------------

def display_escalation_package(package: dict) -> None:
    t = package["ticket"]
    d = package["diagnostic"]
    a = package["action"]

    console.print()
    console.print(Rule("[bold cyan]Escalation Package[/bold cyan]"))

    # Header
    header = Table(show_header=False, box=None, padding=(0, 2))
    header.add_row("[bold]Customer[/bold]", t["customer"])
    header.add_row("[bold]Site[/bold]", t["site"])
    header.add_row("[bold]Generated[/bold]", t["generated_at"])
    header.add_row("[bold]Symptom[/bold]", t["symptom"])
    header.add_row("[bold]Device Type[/bold]", t["device_type"])
    header.add_row("[bold]Scope[/bold]", t["scope"])
    if t["affected_area_or_device"]:
        header.add_row("[bold]Affected[/bold]", t["affected_area_or_device"])
    if t["portal_light_led"] != "Not recorded":
        header.add_row("[bold]Portal Light LED[/bold]", t["portal_light_led"])
    console.print(Panel(header, title="Ticket", border_style="cyan"))

    # Diagnostic summary table
    console.print()
    diag_table = Table(title="Diagnostic Summary", border_style="cyan")
    diag_table.add_column("Layer", style="bold")
    diag_table.add_column("Result")

    all_checked = {r.layer: r for r in []}  # placeholder
    checked_names = d["layers_checked"]
    ruled_out_names = d["layers_ruled_out"]
    suspected_name = d["suspected_layer"]

    for layer in Layer:
        if layer.value not in checked_names:
            diag_table.add_row(layer.value, "[dim]Not checked[/dim]")
        elif layer.value == suspected_name:
            diag_table.add_row(layer.value, "[bold red]⚠ SUSPECTED FAULT LAYER[/bold red]")
        elif layer.value in ruled_out_names:
            diag_table.add_row(layer.value, "[green]✓ Ruled out[/green]")
        else:
            diag_table.add_row(layer.value, "[yellow]Checked[/yellow]")

    console.print(diag_table)

    # Evidence
    if d["evidence"]:
        console.print()
        console.print(Rule("[bold]Evidence Collected[/bold]"))
        for item in d["evidence"]:
            console.print(f"  [red]•[/red] {item}")

    # Ruled out facts
    if d["ruled_out_facts"]:
        console.print()
        console.print(Rule("[bold]Confirmed Healthy[/bold]"))
        for item in d["ruled_out_facts"]:
            console.print(f"  [green]•[/green] {item}")

    # Recent changes
    if d["recent_changes_reported"]:
        console.print()
        console.print(Rule("[bold]Recent Changes Reported[/bold]"))
        for item in d["recent_changes_reported"]:
            console.print(f"  [yellow]•[/yellow] {item}")

    # Next steps
    console.print()
    console.print(Rule("[bold]Recommended Next Steps[/bold]"))
    for i, step in enumerate(a["recommended_next_steps"], 1):
        console.print(f"  [cyan]{i}.[/cyan] {step}")

    # Logs to collect
    if a["logs_to_collect"]:
        console.print()
        console.print(Rule("[bold]Logs and Data to Collect[/bold]"))
        for item in a["logs_to_collect"]:
            console.print(f"  [dim]□[/dim] {item}")

    # Escalation target
    console.print()
    console.print(Panel(
        f"[bold]{a['escalation_target']}[/bold]",
        title="Escalation Target",
        border_style="red" if "Tier 2" in a["escalation_target"] or "Engineering" in a["escalation_target"] else "yellow",
    ))


# ---------------------------------------------------------------------------
# Save to disk
# ---------------------------------------------------------------------------

def save_escalation_package(package: dict, base_dir: str = ".") -> str:
    sessions_dir = os.path.join(base_dir, "sessions")
    os.makedirs(sessions_dir, exist_ok=True)

    customer_slug = package["ticket"]["customer"].lower().replace(" ", "_")[:20]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    base_name = f"escalation_{customer_slug}_{timestamp}"

    # JSON
    json_path = os.path.join(sessions_dir, f"{base_name}.json")
    with open(json_path, "w") as f:
        json.dump(package, f, indent=2)

    # Plain text for Zendesk / Jira
    txt_path = os.path.join(sessions_dir, f"{base_name}.txt")
    with open(txt_path, "w") as f:
        t = package["ticket"]
        d = package["diagnostic"]
        a = package["action"]

        f.write("ESCALATION PACKAGE — Kontakt.io RTLS Diagnostic\n")
        f.write("=" * 60 + "\n\n")
        f.write(f"Customer:      {t['customer']}\n")
        f.write(f"Site:          {t['site']}\n")
        f.write(f"Generated:     {t['generated_at']}\n")
        f.write(f"Symptom:       {t['symptom']}\n")
        f.write(f"Device Type:   {t['device_type']}\n")
        f.write(f"Scope:         {t['scope']}\n")
        if t["affected_area_or_device"]:
            f.write(f"Affected:      {t['affected_area_or_device']}\n")
        if t["portal_light_led"] != "Not recorded":
            f.write(f"Portal Light LED: {t['portal_light_led']}\n")

        f.write("\n--- DIAGNOSTIC SUMMARY ---\n")
        f.write(f"Suspected layer: {d['suspected_layer']}\n")
        f.write(f"Layers checked:  {', '.join(d['layers_checked'])}\n")
        f.write(f"Layers ruled out: {', '.join(d['layers_ruled_out']) or 'None'}\n")

        if d["evidence"]:
            f.write("\nEvidence:\n")
            for item in d["evidence"]:
                f.write(f"  - {item}\n")

        if d["ruled_out_facts"]:
            f.write("\nConfirmed healthy:\n")
            for item in d["ruled_out_facts"]:
                f.write(f"  - {item}\n")

        if d["recent_changes_reported"]:
            f.write("\nRecent changes reported:\n")
            for item in d["recent_changes_reported"]:
                f.write(f"  - {item}\n")

        f.write("\n--- RECOMMENDED NEXT STEPS ---\n")
        for i, step in enumerate(a["recommended_next_steps"], 1):
            f.write(f"{i}. {step}\n")

        if a["logs_to_collect"]:
            f.write("\n--- LOGS AND DATA TO COLLECT ---\n")
            for item in a["logs_to_collect"]:
                f.write(f"[ ] {item}\n")

        f.write(f"\n--- ESCALATION TARGET ---\n{a['escalation_target']}\n")

    return json_path, txt_path
