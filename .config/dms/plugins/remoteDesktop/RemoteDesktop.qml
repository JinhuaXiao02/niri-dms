import QtQuick
import qs.Modules.Plugins

PluginComponent {
    id: root
    ccWidgetIcon: "desktop_windows"
    ccWidgetPrimaryText: "远程桌面"
    ccWidgetSecondaryText: RdpService.summary
    ccWidgetIsActive: RdpService.running
    onCcWidgetToggled: RdpService.toggle()
    onCcWidgetExpanded: RdpService.request("status")
    ccDetailHeight: 200 + Math.min(3, RdpService.state.endpoints?.length ?? 0) * 72
        + (RdpService.problem || RdpService.confirming || RdpService.state.socket || !RdpService.available ? 48 : 0)
    ccDetailContent: Component {
        Flickable {
            contentWidth: width
            contentHeight: details.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            RdpPanel {
                id: details
                width: parent.width
            }
        }
    }
}
