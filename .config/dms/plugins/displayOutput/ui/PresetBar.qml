import QtQuick
import qs.Common
import qs.Widgets
import qs.DCommon.Widgets
import "../js/Config.js" as Config

// Segmented quick layouts: Built-in only | Extend | Mirror | External only.
Rectangle {
    id: root

    property string current: ""
    property var available: ({})   // id -> bool

    signal presetRequested(string id)

    implicitHeight: Theme.buttonHeightM
    radius: Theme.cornerRadius
    color: Theme.surfaceContainerHigh

    Row {
        id: segs
        anchors.fill: parent
        anchors.margins: Theme.spacingXS
        spacing: Theme.spacingXS

        Repeater {
            model: Config.ui.presets
            delegate: Rectangle {
                id: seg
                required property string modelData
                readonly property var info: Config.text.presets[modelData]
                readonly property bool active: root.current === modelData
                readonly property bool usable: root.available[modelData] !== false

                width: (segs.width - segs.spacing * (Config.ui.presets.length - 1)) / Config.ui.presets.length
                height: segs.height
                radius: Theme.cornerRadius - 4
                color: active ? Theme.primary : (area.containsMouse && usable ? Theme.surfaceContainerHighest : "transparent")
                opacity: usable ? 1 : 0.4

                Behavior on color {
                    ColorAnimation {
                        duration: Theme.shortDuration
                    }
                }

                Column {
                    anchors.centerIn: parent
                    spacing: Theme.spacingXXS

                    DIcon {
                        anchors.horizontalCenter: parent.horizontalCenter
                        name: seg.info.icon
                        size: Theme.iconSizeMedium
                        color: seg.active ? Theme.primaryText : Theme.surfaceText
                    }
                    StyledText {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: seg.info.label
                        font.pixelSize: Theme.fontSizeSmall - 1
                        font.weight: seg.active ? Font.Medium : Font.Normal
                        color: seg.active ? Theme.primaryText : Theme.surfaceVariantText
                    }
                }

                MouseArea {
                    id: area
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: seg.usable
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.presetRequested(seg.modelData)
                }
            }
        }
    }
}
