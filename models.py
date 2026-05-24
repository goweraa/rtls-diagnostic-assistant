from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Layer(Enum):
    # Data path: Smart Badge / Asset Tag → Portal Light → Network → Kio Cloud → Application
    DEVICE = "Smart Badge / Asset Tag"
    PORTAL_LIGHT = "Portal Light (Gateway)"
    NETWORK = "Network / Wi-Fi Uplink"
    KIO_CLOUD = "Kio Cloud (Backend Ingestion)"
    APPLICATION = "Application / Dashboard Layer"


class Scope(Enum):
    SINGLE_DEVICE = "single_device"
    ZONE = "zone"
    SYSTEMIC = "systemic"


class DeviceType(Enum):
    SMART_BADGE = "Smart Badge (staff wearable)"
    NANO_TAG = "Nano Tag (patient / disposable)"
    ASSET_TAG = "Asset Tag (equipment)"
    PORTAL_LIGHT = "Portal Light (gateway)"
    ANCHOR_BEACON = "Anchor Beacon 2 (fixed reference)"


# Symptom types aligned with Kio Cloud Device Health alert states
class SymptomType(Enum):
    NOT_SEEN = "Device 'Not Seen' in Kio Cloud / Device Health"
    BEACON_LOST = "Gateway reporting 'Beacon Lost' events"
    WRONG_LOCATION = "Device showing wrong location / zone"
    DELAYED = "Location updates delayed (> expected interval)"
    PORTAL_LIGHT_OFFLINE = "Portal Light offline or not reporting"
    LOW_BATTERY = "Low battery alert from Device Health"
    INTERMITTENT = "Intermittent drops / unstable readings"


# Portal Light LED states (source: Kontakt.io support KB)
PORTAL_LIGHT_LED_STATES = {
    "Green (solid)": "Normal — connected to Wi-Fi, scanning BLE, sending data to Kio Cloud",
    "Red (solid)": "Cannot connect to Wi-Fi — check credentials or network availability",
    "Orange / Amber": "Pending config conflict — a Wi-Fi config was pushed from the Panel "
                      "while offline; after reconnection the stale config downloaded. "
                      "Fix: clear pending config in Kio Cloud Panel and re-push.",
    "Blue (blinking)": "Connectivity or operational issue — check network and Kio Cloud Panel",
}


@dataclass
class LayerResult:
    layer: Layer
    suspected: bool = False
    evidence: list = field(default_factory=list)
    ruled_out: list = field(default_factory=list)
    notes: str = ""


@dataclass
class SymptomReport:
    symptom_type: SymptomType
    scope: Scope
    device_type: DeviceType = DeviceType.SMART_BADGE
    affected_area: str = ""
    affected_device_id: str = ""        # Kio Cloud device identifier
    portal_light_led: str = ""          # LED colour reported by customer
    recent_changes: list = field(default_factory=list)
    customer_name: str = ""
    site_name: str = ""
    reported_at: str = ""


@dataclass
class DiagnosticSession:
    report: SymptomReport
    layer_results: list = field(default_factory=list)
    suspected_layer: Optional[Layer] = None
    resolved: bool = False
    resolution_notes: str = ""
