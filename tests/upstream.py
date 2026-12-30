"""Check the documented DMS plugin hooks used here against a release, without executing it."""
import re
import sys
from urllib.request import urlopen

HOOKS = {
    "Modules/Plugins/PluginComponent.qml": (
        "setVisibilityOverride", "horizontalBarPill", "verticalBarPill", "widgetThickness",
        "ccWidgetPrimaryText", "ccWidgetSecondaryText", "ccWidgetIsActive",
        "ccWidgetToggled", "ccWidgetExpanded", "ccDetailHeight", "ccDetailContent",
    ),
    "Modules/Plugins/PluginSettings.qml": ("pluginId",),
    "Services/PluginService.qml": ("getPluginPath",),
    "Modules/Settings/DisplayConfig/DisplayConfigState.qml": (
        "getOutputIdentifier", "findConfigEntryByFingerprint", "writeMonitorsJson",
    ),
    "Modules/ControlCenter/Widgets/CcToggleRow.qml": ("SettingsToggleRow",),
}
tag = sys.argv[1]
if not re.fullmatch(r"v?[0-9]+(?:\.[0-9]+){1,2}", tag):
    sys.exit("Unexpected DMS release tag")
for name, fields in HOOKS.items():
    url = f"https://raw.githubusercontent.com/duxlabs-dev/dux-shell/{tag}/quickshell/{name}"
    with urlopen(url, timeout=30) as response:
        data = response.read().decode()
    for field in fields:
        if not re.search(r"\b" + field + r"\b", data):
            sys.exit(f"{tag} {name} missing {field}. Review the plugin before upgrading.")
    print(f"{tag}: {name} OK")
