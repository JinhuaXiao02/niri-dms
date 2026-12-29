pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io
import qs.Services

Singleton {
    id: root
    property var state: ({})
    property string problem: ""
    property string operation: ""
    property string queued: ""
    property int visiblePanels: 0
    readonly property bool watching: visiblePanels > 0 || PopoutService.islandControlCenterOpen || (PopoutService.controlCenterPopout?.shouldBeVisible ?? false)
    readonly property bool busy: (operation !== "" && operation !== "status") || queued !== "" || !!state.pending
    readonly property bool available: !!state.available
    readonly property bool running: !!state.running
    readonly property bool confirming: confirmation.running
    readonly property string summary: {
        if (busy) return "正在切换…";
        if (confirming) return "再次点击确认关闭";
        if (problem && state.available === undefined) return "读取失败";
        if (state.available === undefined) return "正在检查…";
        if (!available) return "未安装 Lamco";
        if (state.socket && !running) return "按需启动";
        if (state.failed) return "服务异常";
        if (!running) return "已关闭";
        if (!state.listening) return "未检测到监听";
        return state.clients > 0 ? state.clients + " 个连接" : "已开启";
    }

    function request(action) {
        if (worker.running || operation) {
            if (action !== "status" && operation === "status") queued = action;
            return;
        }
        const dir = PluginService.getPluginPath("remoteDesktop");
        if (!dir) return;
        operation = action;
        worker.command = ["python3", "-I", dir + "/rdp.py", action];
        worker.running = true;
    }

    function toggle() {
        if (busy) return;
        if (!available || state.socket) {
            ToastService.showWarning("远程桌面", state.socket ? "已启用按需启动，请先检查 Lamco socket" : "请检查 Lamco RDP 用户服务");
            request("status");
            return;
        }
        const action = running ? (confirming ? "confirm-stop" : "stop") : "start";
        confirmation.stop();
        request(action);
    }

    function finish(result) {
        const action = operation;
        operation = "";
        problem = result.error || result.warning || "";
        if (result.available !== undefined) state = result;
        if (!running) confirmation.stop();
        if (result.confirm) {
            confirmation.restart();
            ToastService.showWarning("关闭可能中断远程连接", "请在 8 秒内再次点击确认");
        } else if (action !== "status") {
            if (problem) ToastService.showError("远程桌面", problem);
            else ToastService.showInfo("远程桌面", action === "enable" || action === "disable"
                ? (state.autostart ? "已开启登录自启" : "已取消登录自启") : (running ? "服务已启动" : "服务已停止"));
        }
        const next = queued;
        queued = "";
        if (next) Qt.callLater(() => root.request(next));
        else if (action !== "status") settle.restart();
    }

    onWatchingChanged: {
        if (watching) request("status");
        else confirmation.stop();
    }
    Component.onCompleted: request("status")
    Timer {
        id: confirmation
        interval: 8000
    }
    Timer {
        id: settle
        interval: 800
        onTriggered: root.request("status")
    }
    Timer {
        interval: 4000
        running: root.watching
        repeat: true
        onTriggered: root.request("status")
    }
    Process {
        id: worker
        stdout: StdioCollector { id: output }
        onExited: code => {
            let result;
            try {
                result = JSON.parse(output.text);
            } catch (_) {
                result = {error: "无法读取服务状态，请检查 Python 3 和 systemd"};
            }
            root.finish(result);
        }
    }
}
