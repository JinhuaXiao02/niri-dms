import QtQuick
import qs.Common
import qs.DCommon.Widgets
import "../js/Config.js" as Config

// Which output this one mirrors ("Off" = extend).
SettingRow {
    id: root

    required property var mon
    property var tracker: null
    property var sources: []

    signal mirrorRequested(string source)

    readonly property var options: {
        const list = [Config.text.mirrorNone].concat(sources);
        if (mon.mirrorOf && list.indexOf(mon.mirrorOf) < 0)
            list.push(mon.mirrorOf);
        return list;
    }

    label: Config.text.rows.mirror

    DDropdown {
        width: parent.width
        anchors.verticalCenter: parent.verticalCenter
        dropdownWidth: width
        transientSurfaceTracker: root.tracker
        options: root.options
        currentValue: root.mon.mirrorOf || Config.text.mirrorNone
        onValueChanged: value => root.mirrorRequested(value === Config.text.mirrorNone ? "" : value)
    }
}
