import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.Common
import qs.Services
import qs.Widgets
import qs.DCommon.Widgets
import "../js/Config.js" as Config

// "Save changes?" on every screen (one of them may be
// unreadable after the change). Enter keeps, Esc reverts, the timer reverts.
Scope {
    id: root

    required property var service

    readonly property string focusedName: CompositorService.getFocusedScreenName ? CompositorService.getFocusedScreenName() : ""

    Variants {
        model: Quickshell.screens

        PanelWindow {
            id: win
            required property var modelData
            readonly property bool primary: modelData.name === root.focusedName || (!Quickshell.screens.some(s => s.name === root.focusedName) && modelData === Quickshell.screens[0])

            screen: modelData
            WlrLayershell.namespace: "dms:plugin:displayOutput:confirm"
            WlrLayershell.layer: WlrLayershell.Overlay
            WlrLayershell.exclusiveZone: -1
            WlrLayershell.keyboardFocus: primary ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
            color: "transparent"
            implicitWidth: Config.ui.confirmWidth + Theme.spacingL
            implicitHeight: card.implicitHeight + 24

            Rectangle {
                id: card
                anchors.centerIn: parent
                width: Config.ui.confirmWidth
                implicitHeight: body.implicitHeight + Theme.spacingL * 2
                radius: Theme.cornerRadius
                color: Theme.surfaceContainer
                border.width: 1
                border.color: Theme.outlineVariant
                focus: win.primary
                Keys.onReturnPressed: root.service.keepChanges()
                Keys.onEnterPressed: root.service.keepChanges()
                Keys.onEscapePressed: root.service.revertChanges()

                Column {
                    id: body
                    x: Theme.spacingL
                    y: Theme.spacingL
                    width: card.width - Theme.spacingL * 2
                    spacing: Theme.spacingM

                    Row {
                        spacing: Theme.spacingM
                        width: parent.width

                        Rectangle {
                            width: Theme.buttonHeightS
                            height: Theme.buttonHeightS
                            radius: width / 2
                            color: Qt.rgba(Theme.primary.r, Theme.primary.g, Theme.primary.b, 0.14)
                            DIcon {
                                anchors.centerIn: parent
                                name: "desktop_windows"
                                size: Theme.iconSize
                                color: Theme.primary
                            }
                        }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: Theme.spacingXXS
                            StyledText {
                                text: Config.text.confirm.title
                                font.pixelSize: Theme.fontSizeMedium + 1
                                font.weight: Font.Medium
                                color: Theme.surfaceText
                            }
                            StyledText {
                                text: Config.text.confirm.body(root.service.pendingConfirm ? root.service.pendingConfirm.remaining : 0)
                                font.pixelSize: Theme.fontSizeSmall
                                font.features: { "tnum": 1 }
                                color: Theme.surfaceVariantText
                            }
                        }
                    }

                    Rectangle {
                        width: parent.width
                        height: Theme.spacingXXS
                        radius: height / 2
                        color: Theme.surfaceContainerHighest
                        Rectangle {
                            height: parent.height
                            radius: parent.radius
                            color: Theme.primary
                            width: parent.width * (root.service.pendingConfirm ? root.service.pendingConfirm.remaining : 0) / Config.timing.confirmSeconds
                            Behavior on width {
                                NumberAnimation {
                                    duration: 1000
                                }
                            }
                        }
                    }

                    Row {
                        anchors.right: parent.right
                        spacing: Theme.spacingS
                        DButton {
                            text: Config.text.confirm.revert
                            variant: "text"
                            onClicked: root.service.revertChanges()
                        }
                        DButton {
                            text: Config.text.confirm.keep
                            variant: "filled"
                            onClicked: root.service.keepChanges()
                        }
                    }
                }
            }
        }
    }
}
