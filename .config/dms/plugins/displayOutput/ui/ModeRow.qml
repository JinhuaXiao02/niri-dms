import QtQuick
import qs.Common
import qs.DCommon.Widgets
import "../js/Config.js" as Config
import "../js/Modes.js" as Modes

// Resolution + refresh rate.
SettingRow {
    id: root

    required property var mon
    property var tracker: null

    signal resolutionRequested(int width, int height)
    signal modeRequested(int width, int height, real refresh)

    readonly property var resolutions: Modes.resolutions(mon)
    readonly property var rates: Modes.rates(mon, mon.width, mon.height)

    label: Config.text.rows.mode

    Row {
        width: parent.width
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.spacingS

        DDropdown {
            width: (parent.width - parent.spacing) * Config.ui.resolutionShare
            dropdownWidth: width
            transientSurfaceTracker: root.tracker
            options: root.resolutions.map(r => r.text)
            currentValue: root.mon.width + "x" + root.mon.height
            onValueChanged: value => {
                const r = root.resolutions.find(x => x.text === value);
                if (r && (r.width !== root.mon.width || r.height !== root.mon.height))
                    root.resolutionRequested(r.width, r.height);
            }
        }

        DDropdown {
            width: (parent.width - parent.spacing) * (1 - Config.ui.resolutionShare)
            dropdownWidth: width
            transientSurfaceTracker: root.tracker
            options: root.rates.map(r => Modes.rateText(r))
            currentValue: Modes.rateText(Modes.closest(root.rates, root.mon.refresh) ?? root.mon.refresh)
            onValueChanged: value => {
                const r = root.rates.find(x => Modes.rateText(x) === value);
                if (r !== undefined && Math.abs(r - root.mon.refresh) >= 0.01)
                    root.modeRequested(root.mon.width, root.mon.height, r);
            }
        }
    }
}
