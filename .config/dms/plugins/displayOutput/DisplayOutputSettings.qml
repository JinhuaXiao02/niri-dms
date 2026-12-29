import QtQuick
import qs.Common
import qs.Widgets
import qs.Modules.Plugins
import "js/Config.js" as Config

PluginSettings {
    id: root
    pluginId: Config.pluginId

    StyledText {
        width: parent.width
        text: "显示器切换设置"
        font.pixelSize: Theme.fontSizeLarge
        font.weight: Font.Bold
        color: Theme.surfaceText
    }

    StyledText {
        width: parent.width
        text: "在 Niri 和 Hyprland 中切换屏幕、排列位置，调整分辨率、刷新率、缩放、旋转、镜像和亮度。更改排列、分辨率、刷新率或旋转方向后，需要确认是否保留。其他更改会立即保存。DMS 会在下次连接同一组显示器时应用对应配置。如需在更换接口后仍按显示器识别，请在 DMS 设置 → 显示器中将名称格式设为「型号」。"
        font.pixelSize: Theme.fontSizeSmall
        color: Theme.surfaceVariantText
        wrapMode: Text.WordWrap
    }

    ToggleSetting {
        settingKey: "autoFallback"
        label: "自动恢复显示"
        description: "当所有屏幕都关闭时，自动开启一块已连接的屏幕，优先启用笔记本内屏。"
        defaultValue: Config.fallback.enabledByDefault
    }

    ToggleSetting {
        settingKey: "restoreWorkspaces"
        label: "工作区跟随显示器"
        description: "关闭屏幕或开始镜像时，将该屏幕的工作区和窗口移到其他已开启的屏幕。恢复原布局后，工作区和窗口会自动移回。"
        defaultValue: true
    }

    ToggleSetting {
        settingKey: "showDdc"
        label: "亮度和 DDC/CI 控制"
        description: "可调节内屏背光亮度。安装 ddcutil 后，还可通过 DDC/CI 调节外接显示器的亮度和对比度。"
        defaultValue: true
    }
}
