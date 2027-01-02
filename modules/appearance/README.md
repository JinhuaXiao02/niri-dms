# 全局外观同步

NiriFlow 在 Niri 会话中读取 DMS 的深浅模式、鼠标主题和大小。切换时由文件事件触发同步。无需轮询、注销或重启桌面。

## 安装和恢复

完整安装会部署本模块。已有桌面可在项目根目录单独安装，只更新本模块的用户服务、程序和备用主题。

```bash
./niriflow appearance install
./niriflow appearance status
journalctl --user -u niriflow-appearance.service -n 20
```

独立安装使用系统 Python 3。Arch 系需要 `python-gobject python-xlib`，Fedora 需要 `python3-gobject python3-xlib`，Debian 和 Ubuntu 需要 `python3-gi python3-xlib`。还需要 GNOME 桌面设置架构，以及可向应用提供颜色偏好的桌面门户。使用项目默认的 Niri 用户服务登录时会自动启动。

临时停用可执行 `systemctl --user stop niriflow-appearance.service`。重新启用用 `systemctl --user start niriflow-appearance.service`。退出服务时会清理本次创建且内容未变的光标兼容文件，恢复仍由本模块控制的 GSettings 项和 X11 光标资源。DMS 自己修改的设置由 DMS 管理。

要撤回单独安装，在带有本模块的项目版本中运行 `./niriflow restore --list`，选择“外观同步部署前”对应的备份，退出 Niri 后执行 `./niriflow restore 备份名`。完整安装的备份会一并恢复其他受管文件。

## 哪些应用会跟随

| 环境 | 同步方式与限制 |
| --- | --- |
| GTK 3、GTK 4 | 优先使用已安装的 adw-gtk3 明暗主题，缺少时通过 GTK 自带资源提供深色。保留 DMS 生成的 CSS。 |
| XWayland | 为只发布缩放信息的 xwayland-satellite 补充 XSettings，保留并跟踪 DPI。遇到已有完整设置管理器时让它继续管理主题。 |
| 鼠标 | 同步 GSettings、XSettings、Xcursor 资源和 X11 默认箭头。已有个人默认指针目录会保留。游戏、RDP 会话内容及虚拟机内部可自绘指针。 |
| Qt 6 | 项目使用 GTK 3 平台主题。部分应用缓存调色板，切换后需重开窗口或进程。 |
| Qt 5 | 部分发行版的 GTK 3 平台插件仍使用浅色调色板。已安装 qt5ct 的用户可在 qt5ct 中选择 DMS 生成的配色，单独用 `QT_QPA_PLATFORMTHEME=qt5ct 应用命令` 启动旧程序。 |
| 浏览器、Electron 和自绘应用 | 应用需启用跟随系统。独立配色、沙箱权限和应用自身的主题开关会影响结果。 |

## 验证

在 DMS 里切换深浅色，观察已打开的 GTK 窗口，并重新打开一个 Qt 窗口。下列命令可核对配置和门户；检查 X11 时可选用 `dump_xsettings` 和 `xrdb -query`。门户值 1 表示偏好深色，DMS 浅色模式通常返回 0。

```bash
dms ipc call theme getMode
gsettings get org.gnome.desktop.interface gtk-theme
gsettings get org.gnome.desktop.interface cursor-theme
gsettings get org.gnome.desktop.interface cursor-size
busctl --user call org.freedesktop.portal.Desktop /org/freedesktop/portal/desktop org.freedesktop.portal.Settings ReadOne ss org.freedesktop.appearance color-scheme
```

检查指针时可在桌面、RDM 工具栏、Steam 普通区域之间切换。远端画面、游戏和文本输入框有各自的指针语义。模块不会拦截鼠标输入或强制替换应用自绘指针。
