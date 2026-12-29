import QtQuick
import qs.Common
import qs.Widgets
import qs.DCommon.Widgets
import "../js/Config.js" as Config
import "../js/Modes.js" as Modes

// Icon tile, name, one-line status and the power toggle of one monitor.
Item {
    id: root

    required property var mon
    property bool canDisable: true

    signal powerRequested(bool on)

    implicitHeight: Theme.buttonHeightS

    Rectangle {
        id: tile
        width: Theme.iconSize + Theme.spacingM
        height: width
        radius: Theme.cornerRadiusS
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        color: Theme.surfaceContainerHighest

        DIcon {
            anchors.centerIn: parent
            name: root.mon.internal ? "laptop" : "monitor"
            size: Theme.iconSizeMedium
            color: root.mon.enabled ? Theme.primary : Theme.surfaceVariantText
        }
    }

    Column {
        anchors.left: tile.right
        anchors.leftMargin: Theme.spacingM
        anchors.right: power.left
        anchors.rightMargin: Theme.spacingM
        anchors.verticalCenter: parent.verticalCenter
        spacing: 1

        StyledText {
            width: parent.width
            text: root.mon.label
            font.pixelSize: Theme.fontSizeMedium
            font.weight: Font.Medium
            color: root.mon.enabled ? Theme.surfaceText : Theme.surfaceVariantText
            elide: Text.ElideRight
            wrapMode: Text.NoWrap
            maximumLineCount: 1
        }
        StyledText {
            width: parent.width
            text: Modes.summary(root.mon, Config.text)
            font.pixelSize: Theme.fontSizeSmall - 1
            color: Theme.surfaceVariantText
            elide: Text.ElideRight
            wrapMode: Text.NoWrap
            maximumLineCount: 1
        }
    }

    DToggle {
        id: power
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        checked: root.mon.enabled
        enabled: !root.mon.enabled || root.canDisable
        opacity: enabled ? 1 : 0.45
        onToggled: on => root.powerRequested(on)
    }
}
