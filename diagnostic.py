"""
Diagnostic decision tree for Kontakt.io RTLS issues.

Walk order is determined by scope and symptom type:
  SINGLE_DEVICE  → DEVICE → PORTAL_LIGHT → NETWORK → KIO_CLOUD → APPLICATION
  ZONE           → PORTAL_LIGHT → NETWORK → KIO_CLOUD → APPLICATION
  SYSTEMIC       → NETWORK → KIO_CLOUD → APPLICATION

Certain symptoms short-circuit the tree:
  LOW_BATTERY         → DEVICE confirmed immediately
  PORTAL_LIGHT_OFFLINE → start at PORTAL_LIGHT
  DELAYED             → start at NETWORK
"""

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.rule import Rule

from models import (
    DiagnosticSession,
    Layer,
    LayerResult,
    PORTAL_LIGHT_LED_STATES,
    Scope,
    SymptomType,
)

console = Console()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _section(title: str, layer: Layer) -> None:
    console.print()
    console.print(Rule(f"[bold cyan]{title}[/bold cyan] — [dim]{layer.value}[/dim]"))


def _ask(question: str) -> bool:
    return Confirm.ask(f"  [yellow]?[/yellow] {question}")


def _note(text: str) -> None:
    console.print(f"  [dim]→ {text}[/dim]")


def _suspect(text: str) -> None:
    console.print(f"  [bold red]⚠ {text}[/bold red]")


def _clear(text: str) -> None:
    console.print(f"  [green]✓ {text}[/green]")


# ---------------------------------------------------------------------------
# Per-layer checks
# ---------------------------------------------------------------------------

def _check_device_layer(session: DiagnosticSession) -> LayerResult:
    result = LayerResult(layer=Layer.DEVICE)
    report = session.report
    _section("Layer 1 — Device Check", Layer.DEVICE)

    # Fast path: low battery symptom
    if report.symptom_type == SymptomType.LOW_BATTERY:
        result.suspected = True
        result.evidence.append("Symptom is a Low Battery alert from Kio Cloud Device Health")
        _suspect("Low Battery alert — device layer confirmed.")
        _note("Check battery level in Device Health. Replace or recharge the device.")
        _note("Note: battery consumption doubles when telemetry (sensor data) is enabled.")
        return result

    # Check 1: Deployment Status in Kio Cloud
    _note("Device Health alert rules only fire when Deployment Status = 'Deployed'.")
    deployed = _ask("Is the device's Deployment Status set to 'Deployed' in Kio Cloud Device Health?")
    if not deployed:
        result.suspected = True
        result.evidence.append("Deployment Status is not set to 'Deployed' in Kio Cloud")
        _suspect("Device Health alerts will not fire until Deployment Status = 'Deployed'.")
        _note("Fix: open Kio Cloud → Device Health → locate device → set Deployment Status to 'Deployed'.")
        _note("Alert activation takes up to 15 minutes after the status change.")
        return result
    result.ruled_out.append("Deployment Status confirmed 'Deployed'")
    _clear("Deployment Status is 'Deployed'.")

    # Check 2: Last Seen timestamp
    last_seen_recent = _ask("Does the 'Last Seen' timestamp in Device Health show a reading within the last 10 minutes?")
    if not last_seen_recent:
        result.suspected = True
        result.evidence.append("'Last Seen' timestamp is stale (> 10 minutes)")
        _suspect("Device has not reported recently — device or coverage issue.")
    else:
        result.ruled_out.append("'Last Seen' timestamp is current")
        _clear("Device is reporting recently — device hardware is likely fine.")

    # Check 3: Physical / RF environment
    if result.suspected or report.scope == Scope.SINGLE_DEVICE:
        metal_env = _ask("Could the device be in a radio-frequency-blocking environment? (inside a metal cart, behind a lead wall, under a stainless-steel table)")
        if metal_env:
            result.suspected = True
            result.evidence.append("Device may be in a radio-frequency-blocking environment (metal obstruction)")
            _suspect("Metal obstructions block Bluetooth Low Energy signals.")
            _note("Test: move the device to an open area near a Portal Light and check 'Last Seen' again.")

    # Check 4: Known-good area test
    if result.suspected:
        tested_in_coverage = _ask("Has the device been tested in a known-good area (within 5 metres of a Portal Light)?")
        if tested_in_coverage:
            still_not_seen = _ask("Is the device still 'Not Seen' even in the known-good area?")
            if still_not_seen:
                result.evidence.append("Device remains 'Not Seen' even in known-good coverage area — hardware fault likely")
                _suspect("Hardware fault likely — the device may need replacement.")
                _note("Check advertising interval and battery in Kio Cloud. Consider replacing the device.")
            else:
                result.ruled_out.append("Device reads correctly in known-good area — coverage or placement issue, not hardware")
                result.suspected = False
                _clear("Device is healthy — issue is coverage, not hardware. Move focus to Portal Light layer.")

    if not result.suspected and not result.evidence:
        result.ruled_out.append("Device layer appears healthy")
        _clear("Device layer ruled out.")

    return result


def _check_portal_light_layer(session: DiagnosticSession) -> LayerResult:
    result = LayerResult(layer=Layer.PORTAL_LIGHT)
    report = session.report
    _section("Layer 2 — Portal Light Check", Layer.PORTAL_LIGHT)

    # Check 1: LED state (may already be known from intake)
    led = report.portal_light_led
    if not led or led == "Unknown / not checked":
        _note("Ask the customer or on-site contact to physically check the Portal Light LED.")
        led_options = list(PORTAL_LIGHT_LED_STATES.keys()) + ["Unknown / not checked"]
        for i, state in enumerate(led_options, 1):
            meaning = PORTAL_LIGHT_LED_STATES.get(state, "Not recorded")
            console.print(f"  [cyan]{i}[/cyan]  {state} — [dim]{meaning}[/dim]")
        choice = Prompt.ask("  Portal Light LED state", choices=[str(i) for i in range(1, len(led_options) + 1)])
        led = led_options[int(choice) - 1]

    meaning = PORTAL_LIGHT_LED_STATES.get(led, "")
    if led == "Green (solid)":
        result.ruled_out.append("Portal Light LED is Green — connected and sending data to Kio Cloud")
        _clear("Portal Light LED is Green — hardware and connectivity are healthy.")
    elif led == "Red (solid)":
        result.suspected = True
        result.evidence.append("Portal Light LED is Red — cannot connect to Wi-Fi")
        _suspect("Portal Light cannot reach Wi-Fi. Check Wi-Fi credentials and network availability.")
        _note(meaning)
        return result
    elif led == "Orange / Amber":
        result.suspected = True
        result.evidence.append("Portal Light LED is Orange — pending config conflict")
        _suspect("Pending configuration conflict in Kio Cloud Panel.")
        _note(meaning)
        _note("Fix: Kio Cloud Panel → locate device → clear pending Wi-Fi config → re-push.")
        return result
    elif led == "Blue (blinking)":
        result.suspected = True
        result.evidence.append("Portal Light LED is Blue (blinking) — connectivity or operational issue")
        _suspect("Connectivity or operational issue on the Portal Light.")
        _note(meaning)
    else:
        _note("LED state not confirmed — proceeding with software checks.")

    # Check 2: Online status in Kio Cloud
    online_in_kio = _ask("Does Kio Cloud show the Portal Light as online?")
    if not online_in_kio:
        result.suspected = True
        result.evidence.append("Portal Light is offline in Kio Cloud")
        _suspect("Portal Light is offline — check network uplink (move to Network layer).")
    else:
        result.ruled_out.append("Portal Light shows online in Kio Cloud")
        _clear("Portal Light is online in Kio Cloud.")

    # Check 3: Is it detecting other devices in the same area?
    if not result.suspected:
        other_devices_ok = _ask("Is the Portal Light detecting other devices in the same area normally?")
        if other_devices_ok:
            result.ruled_out.append("Portal Light is detecting other devices normally — not a gateway hardware issue")
            result.suspected = False
            _clear("Portal Light is working. Issue is likely at the Device layer (coverage or device-specific).")
        else:
            result.suspected = True
            result.evidence.append("Portal Light is not detecting any devices in its area")
            _suspect("Portal Light may have a hardware or placement issue.")

    # Check 4: Recent firmware update?
    if _ask("Has a Kio Cloud firmware update been applied recently? (Portal Lights auto-reboot after firmware updates)"):
        result.evidence.append("Recent firmware update — Portal Light may have rebooted and not yet stabilised")
        _note("Portal Lights automatically reboot after firmware updates. Allow 5 minutes for the device to stabilise, then recheck 'Last Seen' in Device Health.")

    if not result.suspected:
        result.ruled_out.append("Portal Light layer appears healthy")
        _clear("Portal Light layer ruled out.")

    return result


def _check_network_layer(session: DiagnosticSession) -> LayerResult:
    result = LayerResult(layer=Layer.NETWORK)
    report = session.report
    _section("Layer 3 — Network / Wi-Fi Uplink Check", Layer.NETWORK)

    # Check 1: Recent network changes
    if any("network" in c.lower() or "firewall" in c.lower() or "vlan" in c.lower()
           for c in report.recent_changes):
        result.suspected = True
        result.evidence.append("Recent network / firewall / VLAN change reported during intake")
        _suspect("A recent network change was flagged. This is the most likely cause.")
        _note("Portal Lights need access to specific Kontakt.io server domains.")
        _note("Verify that the site's firewall is not blocking outbound traffic to Kio Cloud endpoints.")

    # Check 2: Multiple Portal Lights affected
    multiple_affected = _ask("Are multiple Portal Lights at the site offline or reporting issues?")
    if multiple_affected:
        result.suspected = True
        result.evidence.append("Multiple Portal Lights affected — points to network-wide or uplink issue")
        _suspect("Multiple gateways affected — network-wide issue likely.")
        _note("Check: site router/switch uptime, internet connection, DHCP lease availability.")
    else:
        result.ruled_out.append("Only one Portal Light affected — network-wide outage ruled out")
        _clear("Only one Portal Light affected — network-wide outage unlikely.")

    # Check 3: Wi-Fi credential check
    wifi_changed = _ask("Have the site's Wi-Fi credentials (SSID or password) changed recently?")
    if wifi_changed:
        result.suspected = True
        result.evidence.append("Wi-Fi credentials changed — Portal Lights may have stale credentials")
        _suspect("Portal Lights will show Red LED and go offline if Wi-Fi credentials changed.")
        _note("Fix: update the Wi-Fi config in Kio Cloud Panel and push to affected Portal Lights.")

    if not result.suspected:
        result.ruled_out.append("No network-level issues identified")
        _clear("Network layer ruled out.")

    return result


def _check_kio_cloud_layer(session: DiagnosticSession) -> LayerResult:
    result = LayerResult(layer=Layer.KIO_CLOUD)
    _section("Layer 4 — Kio Cloud Check", Layer.KIO_CLOUD)

    # Check 1: Platform-wide issue
    other_sites = _ask("Is this issue affecting multiple customer sites? (Check Kontakt.io status page or contact support)")
    if other_sites:
        result.suspected = True
        result.evidence.append("Issue is affecting multiple sites — possible Kio Cloud platform outage")
        _suspect("Potential Kio Cloud platform issue.")
        _note("Escalate to Kontakt.io engineering immediately with site list and timestamps.")
        _note("Monitor Kontakt.io status page and notify the customer of the platform-level investigation.")
        return result
    result.ruled_out.append("Issue appears isolated to one site — platform-wide outage unlikely")
    _clear("Platform-wide outage ruled out.")

    # Check 2: Device registration and floor plan assignment
    registered = _ask("Is the device correctly registered and assigned to a floor plan in Kio Cloud?")
    if not registered:
        result.suspected = True
        result.evidence.append("Device not correctly registered or assigned to floor plan in Kio Cloud")
        _suspect("Device configuration in Kio Cloud is incomplete.")
        _note("Fix: Kio Cloud → Device Management → verify device is registered, assigned to the correct floor plan, and Deployment Status = 'Deployed'.")
    else:
        result.ruled_out.append("Device registration and floor plan assignment confirmed")
        _clear("Device registration confirmed.")

    # Check 3: API / Data Stream issue (for delayed or wrong location)
    if not result.suspected:
        result.ruled_out.append("Kio Cloud layer appears healthy")
        _clear("Kio Cloud layer ruled out.")

    return result


def _check_application_layer(session: DiagnosticSession) -> LayerResult:
    result = LayerResult(layer=Layer.APPLICATION)
    _section("Layer 5 — Application / Dashboard Check", Layer.APPLICATION)

    # Check 1: Kio Cloud vs third-party integration
    only_in_integration = _ask("Is the issue only visible in a third-party integration (e.g. EMR, CMMS), and not in Kio Cloud directly?")
    if only_in_integration:
        result.suspected = True
        result.evidence.append("Issue only visible in third-party integration — not in Kio Cloud directly")
        _suspect("Application integration issue — Kio Cloud data appears correct.")
        _note("Check the customer's API key, endpoint configuration, and integration polling interval.")
        _note("Verify the Kio Cloud Location and Occupancy API is returning correct data independently.")
        return result
    result.ruled_out.append("Issue visible in Kio Cloud directly — not an integration-only problem")

    # Check 2: Single user vs all users
    single_user = _ask("Is the issue only affecting one user, or all users at the site?")
    if single_user:
        result.suspected = True
        result.evidence.append("Issue affects only one user — likely a permissions or browser/app cache issue")
        _suspect("Single-user issue.")
        _note("Check: user permissions in Kio Cloud, browser cache, or app version.")
    else:
        result.evidence.append("Issue affects all users — application or data layer problem confirmed")
        result.suspected = True
        _suspect("All users affected — escalate to Kontakt.io engineering with full session details.")

    return result


# ---------------------------------------------------------------------------
# Layer walk order
# ---------------------------------------------------------------------------

def _layers_to_check(session: DiagnosticSession) -> list:
    scope = session.report.scope
    symptom = session.report.symptom_type

    # Short-circuits
    if symptom == SymptomType.LOW_BATTERY:
        return [Layer.DEVICE]
    if symptom == SymptomType.PORTAL_LIGHT_OFFLINE:
        return [Layer.PORTAL_LIGHT, Layer.NETWORK, Layer.KIO_CLOUD]
    if symptom == SymptomType.DELAYED:
        return [Layer.NETWORK, Layer.KIO_CLOUD, Layer.APPLICATION]

    # Scope-based walk order
    if scope == Scope.SINGLE_DEVICE:
        return [Layer.DEVICE, Layer.PORTAL_LIGHT, Layer.NETWORK, Layer.KIO_CLOUD, Layer.APPLICATION]
    elif scope == Scope.ZONE:
        return [Layer.PORTAL_LIGHT, Layer.NETWORK, Layer.KIO_CLOUD, Layer.APPLICATION]
    else:  # SYSTEMIC
        return [Layer.NETWORK, Layer.KIO_CLOUD, Layer.APPLICATION]


LAYER_CHECKS = {
    Layer.DEVICE: _check_device_layer,
    Layer.PORTAL_LIGHT: _check_portal_light_layer,
    Layer.NETWORK: _check_network_layer,
    Layer.KIO_CLOUD: _check_kio_cloud_layer,
    Layer.APPLICATION: _check_application_layer,
}


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def run_diagnostic_tree(session: DiagnosticSession) -> DiagnosticSession:
    layers = _layers_to_check(session)
    total = len(layers)

    console.print()
    console.print(Panel(
        f"[bold]Running diagnostic across {total} layer(s)[/bold]\n"
        f"[dim]Scope: {session.report.scope.value} — "
        f"Symptom: {session.report.symptom_type.value}[/dim]",
        border_style="cyan",
    ))

    for i, layer in enumerate(layers, 1):
        console.print(f"\n[dim]Layer {i} of {total}[/dim]")
        result = LAYER_CHECKS[layer](session)
        session.layer_results.append(result)

        if result.suspected:
            session.suspected_layer = layer
            # Stop walking — we've isolated the fault layer
            skipped = layers[i:]
            if skipped:
                console.print()
                console.print(f"  [dim]Fault layer isolated — skipping: "
                               f"{', '.join(l.value for l in skipped)}[/dim]")
            break

    if not session.suspected_layer:
        console.print()
        console.print("[yellow]No single layer isolated. All checked layers appear healthy.[/yellow]")
        console.print("[dim]Consider escalating to Kontakt.io Tier 2 with the full session log.[/dim]")

    return session
