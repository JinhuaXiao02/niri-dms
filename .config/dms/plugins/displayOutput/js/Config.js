.pragma library

// Central place for everything meant to be tuned. Nothing here touches the system.

var pluginId = "displayOutput";

var ui = {
    popoutWidth: 420,
    // Width of the "Save changes?" dialog.
    confirmWidth: 400,
    // The list grows with the number of monitors and only scrolls past this height.
    maxListHeight: 640,
    // Space kept free for the bar, header and preset bar when the list grows to
    // the screen height.
    screenReserve: 300,
    // Width of the label column inside a card ("Mode", "Scale", ...).
    labelWidth: 84,
    rowHeight: 36,
    // Share of the mode row given to the resolution dropdown (the rest is refresh rate).
    resolutionShare: 0.58,
    // Rows of a monitor card, top to bottom. Remove or reorder entries to customise.
    // Known rows: mode, scale, rotation, mirror, brightness, contrast.
    cardRows: ["mode", "scale", "rotation", "mirror", "brightness", "contrast"],
    // Sections above the monitor cards: quick layouts and drag-to-arrange
    // (with Identify). Set to false for a cards-only popout.
    showPresets: true,
    showArrangement: true,
    // Height of the drag-to-arrange canvas.
    arrangementHeight: 132,
    // Quick layout buttons at the top of the popout, in order.
    presets: ["internal", "extend", "mirror", "external"]
};

var scale = {
    min: 0.5,
    max: 3.0,
    step: 0.25
};

var timing = {
    // Wait after a change before re-reading outputs, so the compositor has applied it.
    refreshDelayMs: 500,
    // After a hotplug, wait for the output to settle (and for DMS to apply its profile).
    hotplugDelayMs: 1200,
    // A freshly plugged monitor needs a moment before it answers DDC/CI.
    ddcRescanDelayMs: 3000,
    // While the popout is open, re-read outputs this often to stay in sync.
    openPollMs: 3000,
    // Slider moves are coalesced; only the last value inside this window is sent.
    ddcDebounceMs: 250,
    // "Save changes?" countdown before reverting.
    confirmSeconds: 15,
    // How long the Identify overlay stays up.
    identifyMs: 3000,
    // After the setup becomes normal again, wait this long before moving
    // workspaces home (outputs and DMS profiles settle first).
    workspaceRestoreDelayMs: 900,
    // After turning an output on, check the kernel lit it (see checkSignal).
    signalCheckDelayMs: 1500,
    signalRetries: 2,
    // Longest wait for a newly enabled output before turning others off.
    waitLitMs: 9000,
    // Re-send the rules of an output that has not lit up after this long.
    waitLitKickMs: 2500,
    // DMS's automatic display profile selection stays held this long after a
    // change (it reacts to the new set of outputs with a delay).
    dmsHoldMs: 2500,
    // A newly lit output must stay lit this long before others turn off.
    litStableMs: 1200,
    // Change guard: re-apply a change undone within this window (see guardCheck).
    guardMs: 8000,
    guardDelayMs: 3000,
    guardRetries: 2,
    // Changes without a "Save changes?" dialog are saved to DMS after this.
    autoSaveDelayMs: 1500,
    ddcDetectTimeoutMs: 20000
};

// Notifications shown by the plugin (its own cards, not DMS toasts).
var notice = {
    width: 360,
    timeoutMs: 4500,
    errorTimeoutMs: 7000,
    // Older cards are dropped once this many are on screen.
    maxVisible: 3
};

var fallback = {
    enabledByDefault: true,
    // Prefer the laptop panel when turning a display back on.
    preferInternal: true
};

var internalPrefixes = ["eDP", "LVDS", "DSI"];

function isInternal(name) {
    for (var i = 0; i < internalPrefixes.length; i++)
        if (name.indexOf(internalPrefixes[i]) === 0)
            return true;
    return false;
}

var compositorNames = {
    hyprland: "Hyprland",
    niri: "niri"
};

// All user-facing text.
var text = {
    title: "显示器切换",
    unsupported: "不支持当前合成器",
    connected: function (n) {
        return n === 1 ? "1 台显示器已连接" : n + " 台显示器已连接";
    },
    noDisplays: "未检测到显示器",
    off: "已关闭",
    builtIn: "内置屏幕",
    rows: {
        mode: "显示模式",
        scale: "缩放",
        rotation: "旋转",
        mirror: "镜像",
        brightness: "亮度",
        contrast: "对比度"
    },
    rotations: ["正常", "90°", "180°", "270°", "水平翻转", "翻转并旋转 90°", "翻转并旋转 180°", "翻转并旋转 270°"],
    presets: {
        internal: { label: "仅内屏", icon: "laptop" },
        extend: { label: "扩展", icon: "splitscreen_right" },
        mirror: { label: "镜像", icon: "screen_share" },
        external: { label: "仅外屏", icon: "monitor" }
    },
    arrangement: "屏幕排列",
    arrangementHint: "拖动调整位置",
    identify: "识别",
    confirm: {
        title: "保留新的显示设置吗？",
        body: function (s) {
            return s + " 秒后自动还原";
        },
        keep: "保留",
        revert: "还原"
    },
    mirrorNone: "关闭",
    mirroring: function (src) {
        return "正在镜像 " + src;
    },
    refresh: "刷新",
    close: "关闭",
    settings: "设置",
    cannotDisableLast: "至少需要保留一块开启的屏幕",
    // Notification titles; bodies are built from the monitor involved.
    notice: {
        connected: "已连接显示器",
        disconnected: "显示器已断开",
        blocked: "未应用更改",
        rejected: "合成器拒绝了这项更改",
        fallback: "当前没有开启的屏幕",
        fallbackBody: function (label) {
            return label + " 已自动重新开启";
        },
        wlMirrorMissing: "未安装 wl-mirror",
        wlMirrorMissingBody: "在 Niri 中使用镜像模式需要安装 wl-mirror",
        presetApplied: function (label) {
            return label;
        },
        reverted: "已还原显示设置",
        kept: "已保留显示设置",
        workspacesRestored: "已恢复工作区",
        workspacesRestoredBody: function (n) {
            return n === 1 ? "1 个工作区已移回原屏幕" : n + " 个工作区已移回原屏幕";
        },
        workspacesMoved: "已移动工作区",
        workspacesMovedBody: function (n, to) {
            return (n === 1 ? "1 个工作区" : n + " 个工作区") + "已移至 " + to;
        },
        noSignal: function (names) {
            return names + " 无信号";
        },
        noSignalBody: "请关闭显示器后重新开启",
        mirrorStopped: "镜像已停止",
        saved: "已保存显示设置",
        savedBody: "下次连接这组显示器时会自动应用",
        saveFailed: "无法保存显示设置",
        readOnly: "当前使用 Hyprland 配置文件模式，DMS 显示设置只读",
        mirrorStoppedBody: function (target) {
            return "屏幕 " + target + " 上的 wl-mirror 已退出";
        }
    }
};
