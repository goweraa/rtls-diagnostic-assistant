from datetime import datetime
from rich.console import Console
from rich.prompt import Prompt, Confirm
from rich.panel import Panel
from rich.table import Table
from models import SymptomReport, SymptomType, Scope, DeviceType, PORTAL_LIGHT_LED_STATES

console = Console()

SYMPTOM_MENU = {
    "1": SymptomType.NOT_SEEN,
    "2": SymptomType.BEACON_LOST,
    "3": SymptomType.WRONG_LOCATION,
    "4": SymptomType.DELAYED,
    "5": SymptomType.PORTAL_LIGHT_OFFLINE,
    "6": SymptomType.LOW_BATTERY,
    "7": SymptomType.INTERMITTENT,
}

DEVICE_MENU = {
    "1": DeviceType.SMART_BADGE,
    "2": DeviceType.NANO_TAG,
    "3": DeviceType.ASSET_TAG,
    "4": DeviceType.PORTAL_LIGHT,
    "5": DeviceType.ANCHOR_BEACON,
}

SCOPE_MENU = {
    "1": Scope.SINGLE_DEVICE,
    "2": Scope.ZONE,
    "3": Scope.SYSTEMIC,
}

# Kontakt.io-specific recent change triggers
COMMON_CHANGES = [
    "New medical equipment installed nearby",
    "Construction or physical changes to the space",
    "Network / firewall / VLAN change",
    "Portal Light physically moved or reinstalled",
    "Kio Cloud firmware update applied (Portal Light auto-reboots after updates)",
    "Large number of devices deployed at once (battery age cohort)",
    "Deployment Status changed in Kio Cloud Device Health",
    "Other",
]

LED_LABELS = {
    "1": "Green (solid)",
    "2": "Red (solid)",
    "3": "Orange / Amber",
    "4": "Blue (blinking)",
    "5": "Unknown / not checked",
}


def collect_symptom_report() -> SymptomReport:
    console.print(Panel(
        "[bold cyan]RTLS Diagnostic Assistant[/bold cyan]\n"
        "Guided triage for Bluetooth Low Energy / Real-Time Location System issues.\n"
        "[dim]Data path: Smart Badge / Asset Tag → Portal Light → Wi-Fi → Kio Cloud → Application[/dim]",
        title="Kontakt.io Support",
        border_style="cyan",
    ))

    # Customer context
    console.print("\n[bold]Step 1 of 4 — Customer & Site[/bold]")
    customer = Prompt.ask("Customer name")
    site = Prompt.ask("Site name / location")

    # Symptom type
    console.print("\n[bold]Step 2 of 4 — Symptom[/bold]")
    console.print("[dim]Symptom types aligned with Kio Cloud Device Health alert states[/dim]")
    table = Table(show_header=False, box=None, padding=(0, 2))
    for key, val in SYMPTOM_MENU.items():
        table.add_row(f"[cyan]{key}[/cyan]", val.value)
    console.print(table)

    symptom_choice = Prompt.ask("Select symptom", choices=list(SYMPTOM_MENU.keys()))
    symptom_type = SYMPTOM_MENU[symptom_choice]

    # Device type
    console.print("\n[bold]Step 3 of 4 — Affected Device Type[/bold]")
    device_table = Table(show_header=False, box=None, padding=(0, 2))
    for key, val in DEVICE_MENU.items():
        device_table.add_row(f"[cyan]{key}[/cyan]", val.value)
    console.print(device_table)

    device_choice = Prompt.ask("Select device type", choices=list(DEVICE_MENU.keys()))
    device_type = DEVICE_MENU[device_choice]

    # Scope
    console.print("\n[bold]Step 4 of 4 — Scope[/bold]")
    scope_table = Table(show_header=False, box=None, padding=(0, 2))
    scope_table.add_row("[cyan]1[/cyan]", "Single device")
    scope_table.add_row("[cyan]2[/cyan]", "Multiple devices in one area / zone")
    scope_table.add_row("[cyan]3[/cyan]", "Systemic — affecting the whole site")
    console.print(scope_table)

    scope_choice = Prompt.ask("Select scope", choices=["1", "2", "3"])
    scope = SCOPE_MENU[scope_choice]

    # Device ID or area
    device_id = ""
    affected_area = ""
    if scope == Scope.SINGLE_DEVICE:
        device_id = Prompt.ask("Kio Cloud device identifier (or 'unknown')")
    else:
        affected_area = Prompt.ask(
            "Describe the affected area (e.g. 'Post-anesthesia care unit, 2nd floor west wing')"
        )

    # Portal Light LED state (only ask when relevant)
    portal_light_led = ""
    if symptom_type in (SymptomType.PORTAL_LIGHT_OFFLINE, SymptomType.NOT_SEEN,
                        SymptomType.BEACON_LOST, SymptomType.INTERMITTENT):
        console.print("\n[bold]Portal Light LED status[/bold]")
        console.print("[dim]Ask the customer or on-site contact to check the Portal Light LED[/dim]")
        led_table = Table(show_header=False, box=None, padding=(0, 2))
        for key, label in LED_LABELS.items():
            meaning = PORTAL_LIGHT_LED_STATES.get(label, "")
            display = f"{label}" + (f" — [dim]{meaning[:60]}...[/dim]" if len(meaning) > 60 else f" — [dim]{meaning}[/dim]")
            led_table.add_row(f"[cyan]{key}[/cyan]", display)
        console.print(led_table)
        led_choice = Prompt.ask("Select Portal Light LED state", choices=list(LED_LABELS.keys()))
        portal_light_led = LED_LABELS[led_choice]

    # Recent changes
    console.print("\n[bold]Recent changes (last 48 hours)[/bold]")
    console.print("[dim]Select all that apply — press Enter to skip[/dim]")
    recent_changes = []

    changes_table = Table(show_header=False, box=None, padding=(0, 2))
    for i, change in enumerate(COMMON_CHANGES, 1):
        changes_table.add_row(f"[cyan]{i}[/cyan]", change)
    console.print(changes_table)

    raw = Prompt.ask(
        "Enter numbers separated by commas (e.g. 1,3) or press Enter to skip",
        default=""
    )
    if raw.strip():
        for part in raw.split(","):
            part = part.strip()
            if part.isdigit():
                idx = int(part) - 1
                if 0 <= idx < len(COMMON_CHANGES):
                    change = COMMON_CHANGES[idx]
                    if change == "Other":
                        other = Prompt.ask("Describe the change")
                        recent_changes.append(other)
                    else:
                        recent_changes.append(change)

    return SymptomReport(
        symptom_type=symptom_type,
        scope=scope,
        device_type=device_type,
        affected_area=affected_area,
        affected_device_id=device_id,
        portal_light_led=portal_light_led,
        recent_changes=recent_changes,
        customer_name=customer,
        site_name=site,
        reported_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
    )


def display_report_summary(report: SymptomReport) -> None:
    table = Table(title="Symptom Report Summary", border_style="cyan")
    table.add_column("Field", style="bold")
    table.add_column("Value")

    table.add_row("Customer", report.customer_name)
    table.add_row("Site", report.site_name)
    table.add_row("Reported At", report.reported_at)
    table.add_row("Symptom", report.symptom_type.value)
    table.add_row("Device Type", report.device_type.value)

    scope_label = {
        "single_device": "Single device",
        "zone": "Zone / area",
        "systemic": "Systemic (whole site)",
    }[report.scope.value]
    table.add_row("Scope", scope_label)

    if report.affected_device_id:
        table.add_row("Device ID (Kio Cloud)", report.affected_device_id)
    if report.affected_area:
        table.add_row("Affected Area", report.affected_area)
    if report.portal_light_led:
        meaning = PORTAL_LIGHT_LED_STATES.get(report.portal_light_led, "")
        table.add_row("Portal Light LED", f"{report.portal_light_led}\n[dim]{meaning}[/dim]")
    if report.recent_changes:
        table.add_row("Recent Changes", "\n".join(f"• {c}" for c in report.recent_changes))
    else:
        table.add_row("Recent Changes", "[dim]None reported[/dim]")

    console.print()
    console.print(table)
