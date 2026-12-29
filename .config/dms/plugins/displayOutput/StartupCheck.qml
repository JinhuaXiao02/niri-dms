import QtQuick
import qs.Common
import qs.Services

// Activation gate: the plugin drives outputs through niri or Hyprland only.
QtObject {
    function check() {
        if (CompositorService.isNiri || CompositorService.isHyprland)
            return null;
        return {
            "title": I18n.tr("显示器切换需要 Niri 或 Hyprland"),
            "details": I18n.tr("本插件通过 niri msg 或 hyprctl eval 调整显示输出，仅支持 Niri 和 Hyprland 0.57 及以上版本。")
        };
    }
}
