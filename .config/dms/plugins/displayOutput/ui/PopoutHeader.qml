import QtQuick
import qs.Common
import qs.Widgets
import qs.DCommon.Widgets
import "../js/Config.js" as Config

// "Display Output | Hyprland          ⟳ ⚙ ✕"
//                  2 displays connected
Item {
    id: root

    property string compositor: ""
    property int count: 0
    property bool busy: false

    signal refreshRequested
    signal settingsRequested
    signal closeRequested

    implicitHeight: Theme.buttonHeightS + Theme.spacingS

    Row {
        anchors.left: parent.left
        anchors.leftMargin: Theme.spacingXS
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.spacingM

        StyledText {
            anchors.verticalCenter: parent.verticalCenter
            text: Config.text.title
            font.pixelSize: Theme.fontSizeLarge + 2
            font.weight: Font.Medium
            color: Theme.surfaceText
        }

        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: 1
            height: Theme.buttonHeightXXS
            color: Theme.outlineVariant
        }

        Column {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 0

            StyledText {
                text: root.compositor || Config.text.unsupported
                font.pixelSize: Theme.fontSizeSmall
                font.weight: Font.Medium
                color: Theme.surfaceText
            }
            StyledText {
                text: Config.text.connected(root.count)
                font.pixelSize: Theme.fontSizeSmall - 1
                color: Theme.surfaceVariantText
            }
        }
    }

    Row {
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.spacingXS

        DActionButton {
            iconName: "refresh"
            iconSize: 18
            iconColor: root.busy ? Theme.primary : Theme.surfaceVariantText
            tooltipText: Config.text.refresh
            onClicked: root.refreshRequested()
        }
        DActionButton {
            iconName: "settings"
            iconSize: 18
            iconColor: Theme.surfaceVariantText
            tooltipText: Config.text.settings
            onClicked: root.settingsRequested()
        }
        DActionButton {
            iconName: "close"
            iconSize: 18
            iconColor: Theme.surfaceVariantText
            tooltipText: Config.text.close
            onClicked: root.closeRequested()
        }
    }
}
