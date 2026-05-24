#!/usr/bin/env python3
"""
Pre-scripted demo: no user input required.

Scenario: Multiple Smart Badges showing 'Not Seen' in the Operating Room Suite
at St. Mary's Regional Hospital. A Kio Cloud firmware update was applied yesterday.
The Portal Light LED in the affected area is Orange (pending config conflict).

Run: python demo.py
"""

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

from models import (
    DeviceType,
    DiagnosticSession,
    Layer,
    LayerResult,
    Scope,
    SymptomReport,
    SymptomType,
)
from intake import display_report_summary
from escalation import (
    display_escalation_package,
    generate_escalation_package,
    save_escalation_package,
)

console = Console()


def run_demo() -> None:
    console.print(Panel(
        "[bold cyan]RTLS Diagnostic Assistant — Demo Mode[/bold cyan]\n"
        "[dim]Pre-scripted scenario. No input required.[/dim]\n\n"
        "Scenario: Multiple Smart Badges 'Not Seen' in Operating Room Suite\n"
        "Site: St. Mary's Regional Hospital — Main Building\n"
        "Kio Cloud firmware update applied yesterday.\n"
        "Portal Light LED in affected area: Orange / Amber.",
        title="Demo",
        border_style="cyan",
    ))

    # --- Build symptom report ---
    report = SymptomReport(
        symptom_type=SymptomType.NOT_SEEN,
        scope=Scope.ZONE,
        device_type=DeviceType.SMART_BADGE,
        affected_area="Operating Room Suite, 3rd floor",
        portal_light_led="Orange / Amber",
        recent_changes=[
            "Kio Cloud firmware update applied (Portal Light auto-reboots after updates)",
        ],
        customer_name="St. Mary's Regional Hospital",
        site_name="Main Building",
        reported_at="2026-05-26 08:15",
    )

    display_report_summary(report)

    # --- Simulate diagnostic tree ---
    console.print()
    console.print(Panel(
        "[bold]Running diagnostic across 3 layers[/bold]\n"
        "[dim]Scope: zone — Symptom: Device 'Not Seen' in Kio Cloud / Device Health[/dim]",
        border_style="cyan",
    ))

    console.print()
    console.print(Rule("[bold cyan]Layer 1 of 3[/bold cyan] — [dim]Portal Light (Gateway)[/dim]"))

    steps = [
        ("? Portal Light LED is Orange / Amber — already recorded at intake.", False),
        ("⚠ Portal Light LED is Orange — pending config conflict.", True),
        ("→ A Wi-Fi config was pushed from Kio Cloud Panel while the Portal Light had no\n"
         "  internet connection. After reconnecting it downloaded the stale config and\n"
         "  dropped the link. Fix: clear pending config in Kio Cloud Panel → re-push.", False),
        ("→ Fault layer isolated — skipping: Network / Wi-Fi Uplink, "
         "Kio Cloud (Backend Ingestion), Application / Dashboard Layer", False),
    ]

    for text, is_suspect in steps:
        if is_suspect:
            console.print(f"  [bold red]{text}[/bold red]")
        elif text.startswith("?"):
            console.print(f"  [yellow]{text}[/yellow]")
        else:
            console.print(f"  [dim]{text}[/dim]")

    # --- Build session with results ---
    session = DiagnosticSession(report=report)
    session.layer_results = [
        LayerResult(
            layer=Layer.PORTAL_LIGHT,
            suspected=True,
            evidence=[
                "Portal Light LED is Orange — pending config conflict",
                "Recent firmware update — Portal Light may have rebooted and not yet stabilised",
            ],
            ruled_out=[],
            notes="Orange LED confirmed. Config conflict following firmware update reboot.",
        ),
    ]
    session.suspected_layer = Layer.PORTAL_LIGHT

    # --- Escalation package ---
    package = generate_escalation_package(session)
    display_escalation_package(package)

    console.print()
    console.print("[dim]Demo complete. In a live session this package would be saved to disk.[/dim]")


if __name__ == "__main__":
    run_demo()
