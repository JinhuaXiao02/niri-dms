import QtQuick
import Quickshell
import qs.Common
import qs.Services
import qs.DCommon.Widgets
import qs.Modules.ControlCenter.Widgets

Column {
    id: root
    spacing: Theme.spacingS
    readonly property var info: RdpService.state
    readonly property bool usable: RdpService.available && !RdpService.busy
    property bool registered: false
    function register(active) {
        if (registered === active) return;
        registered = active;
        RdpService.visiblePanels += active ? 1 : -1;
    }
    Component.onCompleted: register(visible)
    onVisibleChanged: register(visible)
    Component.onDestruction: register(false)

    CcToggleRow {
        width: parent.width
        iconName: "desktop_windows"
        iconColor: RdpService.running ? Theme.primary : Theme.surfaceText
        text: "远程桌面"
        description: "Lamco RDP  ·  " + RdpService.summary
        checked: RdpService.running
        enabled: root.usable && !root.info.socket
        onToggled: RdpService.toggle()
    }
    CcToggleRow {
        width: parent.width
        iconName: "power_settings_new"
        text: "登录后自动启动"
        description: "仅影响下次登录，不改变当前服务状态"
        checked: !!root.info.autostart
        enabled: root.usable && !root.info.socket
        onToggled: value => RdpService.request(value ? "enable" : "disable")
    }
    StyledText {
        width: parent.width
        visible: text.length > 0
        text: RdpService.problem || (root.info.socket ? "已启用按需启动，请先检查 Lamco socket。"
             : root.info.available === false ? "未找到 Lamco RDP 用户服务，请安装原生版 lamco-rdp-server。"
             : RdpService.confirming ? "关闭可能断开当前连接。请再次点击确认。" : "")
        color: Theme.error
        font.pixelSize: Theme.fontSizeSmall
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
    }
    Row {
        width: parent.width
        spacing: Theme.spacingS
        StyledText {
            width: parent.width - reload.width - parent.spacing
            anchors.verticalCenter: parent.verticalCenter
            font.pixelSize: Theme.fontSizeSmall
            font.weight: Font.Medium
            color: Theme.surfaceVariantText
            text: root.info.listening ? "连接地址  ·  " + (root.info.listen.startsWith("*:") ? "监听所有接口" : root.info.listen)
                : RdpService.running ? "监听地址  ·  " + (root.info.listen || "暂不可用") : "服务未开启"
            elide: Text.ElideRight
        }
        DActionButton {
            id: reload
            iconName: "refresh"
            iconSize: Theme.iconSizeSmall
            buttonSize: Theme.buttonHeightXS
            iconColor: Theme.surfaceVariantText
            tooltipText: "刷新状态"
            onClicked: RdpService.request("status")
        }
    }
    Repeater {
        model: root.info.endpoints || []
        delegate: CcListRow {
            id: endpoint
            required property var modelData
            width: root.width
            iconName: modelData.label === "Tailscale" ? "device_hub" : "lan"
            title: modelData.value
            subtitle: modelData.label
            clickable: true
            function copyAddress() {
                Quickshell.clipboardText = modelData.value;
                ToastService.showInfo("已复制连接地址", modelData.label);
            }
            onClicked: copyAddress()
            DActionButton {
                anchors.verticalCenter: parent.verticalCenter
                buttonSize: Theme.buttonHeightXS
                iconName: "content_copy"
                iconSize: Theme.iconSizeSmall
                iconColor: Theme.surfaceText
                tooltipText: "复制连接地址"
                onClicked: endpoint.copyAddress()
            }
        }
    }
}
