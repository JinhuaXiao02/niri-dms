import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.Common
import qs.Services
import "../js/Config.js" as Config

// Layer-shell overlay that stacks the plugin's notifications in the top-right
// corner of the focused screen, just below the bar.
PanelWindow {
    id: root

    required property var service

    WlrLayershell.namespace: "dms:plugin:displayOutput:notice"
    WlrLayershell.layer: WlrLayershell.Overlay
    WlrLayershell.exclusiveZone: -1
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    color: "transparent"

    screen: {
        const name = CompositorService.getFocusedScreenName ? CompositorService.getFocusedScreenName() : "";
        return Quickshell.screens.find(s => s.name === name) || Quickshell.screens[0];
    }

    anchors {
        top: true
        right: true
    }
    margins {
        top: Theme.barHeight + Theme.spacingS
        right: Theme.spacingM
    }

    implicitWidth: Config.notice.width
    implicitHeight: Math.max(1, stack.implicitHeight)

    Column {
        id: stack
        width: Config.notice.width
        spacing: Theme.spacingS

        Repeater {
            model: root.service.notices
            delegate: NoticeCard {
                required property var modelData
                notice: modelData
                onDismissed: id => root.service.dismissNotice(id)
            }
        }
    }
}
