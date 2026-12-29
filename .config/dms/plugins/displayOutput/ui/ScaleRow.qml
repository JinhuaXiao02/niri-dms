import QtQuick
import qs.Common
import qs.Widgets
import qs.DCommon.Widgets
import "../js/Config.js" as Config
import "../js/Modes.js" as Modes

// Output scale as a full-width stepper: [ −     1.25×     + ]
SettingRow {
    id: root

    required property var mon

    signal stepRequested(int direction)

    label: Config.text.rows.scale

    Rectangle {
        width: parent.width
        height: Theme.buttonHeightXS
        anchors.verticalCenter: parent.verticalCenter
        radius: height / 2
        color: Theme.surfaceContainerHighest

        DActionButton {
            anchors.left: parent.left
            anchors.leftMargin: Theme.spacingXXS
            anchors.verticalCenter: parent.verticalCenter
            iconName: "remove"
            iconSize: 16
            enabled: root.mon.scale > Config.scale.min + 0.001
            opacity: enabled ? 1 : 0.4
            onClicked: root.stepRequested(-1)
        }

        StyledText {
            anchors.centerIn: parent
            text: Modes.scaleText(root.mon.scale)
            font.pixelSize: Theme.fontSizeSmall
            font.weight: Font.Medium
            color: Theme.surfaceText
        }

        DActionButton {
            anchors.right: parent.right
            anchors.rightMargin: Theme.spacingXXS
            anchors.verticalCenter: parent.verticalCenter
            iconName: "add"
            iconSize: 16
            enabled: root.mon.scale < Config.scale.max - 0.001
            opacity: enabled ? 1 : 0.4
            onClicked: root.stepRequested(1)
        }
    }
}
