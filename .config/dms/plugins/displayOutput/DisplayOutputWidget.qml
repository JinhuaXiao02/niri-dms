import QtQuick
import qs.Common
import qs.Services
import qs.Widgets
import qs.DCommon.Widgets
import qs.Modules.Plugins
import "js/Config.js" as Config
import "ui"

// Bar pill + popout. All logic lives in DisplayOutputService; cards live in ui/.
PluginComponent {
    id: root

    readonly property var svc: DisplayOutputService

    pluginId: Config.pluginId
    layerNamespacePlugin: Config.pluginId
    popoutWidth: Config.ui.popoutWidth
    // popoutHeight stays 0: DMS then sizes the popout to the content, which
    // grows with the monitor count and scrolls only past Config.ui.maxListHeight.

    Component.onCompleted: svc.registerWidget(root)
    Component.onDestruction: svc.unregisterWidget(root)

    // Popout content stays loaded between openings, so refresh each time it shows.
    onInteractionActiveChanged: {
        if (interactionActive) {
            svc.refresh();
            svc.scanDdc(false);
        }
    }

    horizontalBarPill: Component {
        Row {
            spacing: Theme.spacingXS
            DIcon {
                name: "desktop_windows"
                size: root.iconSize
                color: root.svc.activeCount > 1 ? (Theme.widgetActiveIconColor ?? Theme.primary) : Theme.widgetIconColor
                anchors.verticalCenter: parent.verticalCenter
            }
            StyledText {
                visible: root.svc.monitors.length > 1
                text: root.svc.activeCount + "/" + root.svc.monitors.length
                font.pixelSize: root.textSize
                color: root.svc.activeCount > 1 ? (Theme.widgetActiveTextColor ?? Theme.widgetTextColor) : Theme.widgetTextColor
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }

    verticalBarPill: Component {
        DIcon {
            name: "desktop_windows"
            size: root.iconSize
            color: root.svc.activeCount > 1 ? (Theme.widgetActiveIconColor ?? Theme.primary) : Theme.widgetIconColor
        }
    }

    popoutContent: Component {
        PopoutComponent {
            id: popout

            // Keeps a hover-opened popout open while a dropdown menu is up.
            readonly property var tracker: parentPopout?.transientSurfaceTracker ?? null

            // The stock header only stacks details under the title; ours puts the
            // compositor and display count beside it.
            headerText: ""
            detailsText: ""
            showCloseButton: false

            PopoutHeader {
                id: header
                // Highlighted only for a refresh the user asked for; background
                // re-reads (every few seconds while open) would make it blink.
                property bool manualRefresh: false
                width: popout.width
                compositor: Config.compositorNames[root.svc.backendId] || ""
                count: root.svc.monitors.length
                busy: manualRefresh
                onRefreshRequested: {
                    manualRefresh = true;
                    root.svc.refresh(() => manualRefresh = false);
                    root.svc.scanDdc(true);
                }
                // Opens DMS Settings on this plugin's page.
                onSettingsRequested: {
                    if (popout.closePopout)
                        popout.closePopout();
                    PopoutService.openSettingsWithTab("plugin:" + Config.pluginId);
                }
                onCloseRequested: {
                    if (popout.closePopout)
                        popout.closePopout();
                }
            }

            Item {
                width: 1
                height: Theme.spacingS
            }

            PresetBar {
                width: popout.width
                visible: Config.ui.showPresets && root.svc.monitors.length > 1
                current: root.svc.currentPreset
                available: ({
                        internal: root.svc.monitors.some(m => m.internal),
                        external: root.svc.monitors.some(m => !m.internal)
                    })
                onPresetRequested: id => root.svc.applyPreset(id)
            }

            Item {
                width: 1
                height: Theme.spacingS
                visible: Config.ui.showPresets && root.svc.monitors.length > 1
            }

            DFlickable {
                width: popout.width
                // Grow with the content; scroll only when the screen runs out of room.
                readonly property real room: root.parentScreen ? root.parentScreen.height - Config.ui.screenReserve : Config.ui.maxListHeight
                height: Math.min(list.implicitHeight, Math.max(Config.ui.maxListHeight, room))
                contentHeight: list.implicitHeight
                interactive: list.implicitHeight > height
                clip: true

                Column {
                    id: list
                    width: parent.width
                    spacing: Theme.spacingS

                    Loader {
                        width: list.width
                        active: Config.ui.showArrangement
                        visible: active && item && item.shown.length > 1
                        sourceComponent: ArrangementView {
                            monitors: root.svc.monitors
                            service: root.svc
                        }
                    }

                    Repeater {
                        model: root.svc.monitors
                        delegate: MonitorCard {
                            required property var modelData
                            width: list.width
                            mon: modelData
                            service: root.svc
                            tracker: popout.tracker
                        }
                    }

                    StyledText {
                        visible: root.svc.monitors.length === 0 && !root.svc.loading
                        width: parent.width
                        topPadding: Theme.spacingL
                        bottomPadding: Theme.spacingL
                        horizontalAlignment: Text.AlignHCenter
                        text: Config.text.noDisplays
                        color: Theme.surfaceVariantText
                    }
                }
            }
        }
    }
}
