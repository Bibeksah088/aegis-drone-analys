"""Default security, safety, pattern, and telemetry rules for AEGIS-Drone."""

from __future__ import annotations

from backend.models import AlertSeverity, RuleConfig


DEFAULT_RULES: list[RuleConfig] = [
    RuleConfig(
        rule_id="RULE_NIGHT_LOITERING",
        name="After-Hours Person Loitering",
        description=(
            "Triggers CRITICAL alert when a person lingers in a sensitive zone "
            "(Main Gate, North Perimeter, Loading Bay, Garage) during night hours (22:00–05:30) "
            "for >= threshold consecutive observations or explicit loitering behavior."
        ),
        enabled=True,
        severity=AlertSeverity.CRITICAL,
        category="SECURITY",
        threshold_value=2,
        threshold_unit="ticks",
    ),
    RuleConfig(
        rule_id="RULE_REPEAT_VEHICLE",
        name="Repeat Vehicle Re-Identification",
        description=(
            "Flags when the same identified vehicle (make/model/color) enters or is spotted "
            ">= threshold times within a patrol cycle across zones."
        ),
        enabled=True,
        severity=AlertSeverity.MEDIUM,
        category="PATTERN",
        threshold_value=2,
        threshold_unit="sightings",
    ),
    RuleConfig(
        rule_id="RULE_TAILGATING",
        name="Gate Tailgating / Piggybacking",
        description=(
            "Triggers HIGH alert when a second distinct vehicle enters the Main Gate "
            "within threshold minutes after an earlier vehicle entry."
        ),
        enabled=True,
        severity=AlertSeverity.HIGH,
        category="SECURITY",
        threshold_value=3,
        threshold_unit="minutes",
    ),
    RuleConfig(
        rule_id="RULE_AFTER_HOURS_INTRUSION",
        name="After-Hours Unauthorized Access / Tampering",
        description=(
            "Triggers HIGH/CRITICAL alert for forced doors, unverified groups, or "
            "perimeter breaches outside operating hours."
        ),
        enabled=True,
        severity=AlertSeverity.HIGH,
        category="SECURITY",
        threshold_value=1,
        threshold_unit="events",
    ),
    RuleConfig(
        rule_id="RULE_LOW_BATTERY_RTH",
        name="Drone Low Battery Safety RTH",
        description=(
            "Triggers safety alert when airborne drone battery drops at or below "
            "threshold % so dock handoff / RTH can be coordinated."
        ),
        enabled=True,
        severity=AlertSeverity.HIGH,
        category="SAFETY",
        threshold_value=20,
        threshold_unit="percent",
    ),
    RuleConfig(
        rule_id="RULE_TELEMETRY_DEGRADATION",
        name="RF Link / Telemetry Anomaly",
        description=(
            "Triggers telemetry alert when RF signal strength falls below -85 dBm "
            "or abnormal altitude/sensor drift occurs."
        ),
        enabled=True,
        severity=AlertSeverity.MEDIUM,
        category="TELEMETRY",
        threshold_value=-85,
        threshold_unit="dBm",
    ),
]


def get_default_rules() -> list[RuleConfig]:
    """Return a fresh copy of default rules."""
    return [rule.model_copy(deep=True) for rule in DEFAULT_RULES]
