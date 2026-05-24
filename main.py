#!/usr/bin/env python3
import os
from rich.console import Console
from rich.prompt import Confirm
from models import DiagnosticSession
from intake import collect_symptom_report, display_report_summary
from diagnostic import run_diagnostic_tree
from escalation import generate_escalation_package, display_escalation_package, save_escalation_package

console = Console()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def main():
    try:
        report = collect_symptom_report()
        display_report_summary(report)

        console.print()
        if not Confirm.ask("[bold]Proceed to diagnostic?[/bold]", default=True):
            console.print("[dim]Session cancelled.[/dim]")
            return

        session = DiagnosticSession(report=report)
        session = run_diagnostic_tree(session)

        package = generate_escalation_package(session)
        display_escalation_package(package)

        console.print()
        if Confirm.ask("Save escalation package to disk?", default=True):
            json_path, txt_path = save_escalation_package(package, BASE_DIR)
            console.print(f"  [green]✓[/green] JSON: {json_path}")
            console.print(f"  [green]✓[/green] Plain text: {txt_path}")

    except KeyboardInterrupt:
        console.print("\n[dim]Session interrupted.[/dim]")


if __name__ == "__main__":
    main()
