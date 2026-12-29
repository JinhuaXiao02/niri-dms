import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.Common
import qs.Widgets
import qs.DCommon.Widgets
import "../js/Config.js" as Config

// Big number + name in the bottom-left corner of every screen, numbered like
// the arrangement canvas.
Scope {
    id: root

    required property var service

    Variants {
        model: Quickshell.screens

        PanelWindow {
            id: win
            required property var modelData
            readonly property var lit: root.service.monitors.filter(m => m.enabled && !m.mirrorOf)
            readonly property int number: lit.findIndex(m => m.name === modelData.name) + 1
            readonly property var mon: root.service.find(modelData.name)

            screen: modelData
            WlrLayershell.namespace: "dms:plugin:displayOutput:identify"
            WlrLayershell.layer: WlrLayershell.Overlay
            WlrLayershell.exclusiveZone: -1
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            color: "transparent"
            anchors {
                left: true
                bottom: true
            }
            margins {
                left: 32
                bottom: 32
            }
            implicitWidth: card.width
            implicitHeight: card.height

            Rectangle {
                id: card
                width: row.implicitWidth + 48
                height: Theme.fontSizeDisplayLarge * 2
                radius: Theme.cornerRadius * 1.5
                color: Theme.surfaceContainer
                border.width: 1
                border.color: Theme.outlineVariant

                Row {
                    id: row
                    anchors.centerIn: parent
                    spacing: Theme.spacingXL

                    StyledText {
                        anchors.verticalCenter: parent.verticalCenter
                        text: win.number > 0 ? String(win.number) : "–"
                        font.pixelSize: Theme.fontSizeDisplayLarge
                        font.weight: Font.DemiBold
                        color: Theme.primary
                    }
                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: Theme.spacingXXS
                        StyledText {
                            text: win.mon ? win.mon.label : win.modelData.name
                            font.pixelSize: Theme.fontSizeLarge
                            font.weight: Font.Medium
                            color: Theme.surfaceText
                        }
                        StyledText {
                            text: win.modelData.name + (win.mon ? " · " + win.mon.width + "×" + win.mon.height : "")
                            font.pixelSize: Theme.fontSizeSmall
                            color: Theme.surfaceVariantText
                        }
                    }
                }
            }
        }
    }
}
