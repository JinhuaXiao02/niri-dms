import QtQuick
import qs.Common
import qs.DCommon.Widgets
import "../js/Config.js" as Config

// Output transform: 0-3 rotate 0/90/180/270°, 4-7 the same flipped.
SettingRow {
    id: root

    required property var mon
    property var tracker: null

    signal transformRequested(int transform)

    label: Config.text.rows.rotation

    DDropdown {
        width: parent.width
        anchors.verticalCenter: parent.verticalCenter
        dropdownWidth: width
        transientSurfaceTracker: root.tracker
        options: Config.text.rotations
        currentValue: Config.text.rotations[root.mon.transform] || Config.text.rotations[0]
        onValueChanged: value => {
            const t = Config.text.rotations.indexOf(value);
            if (t >= 0 && t !== root.mon.transform)
                root.transformRequested(t);
        }
    }
}
