# 跟随 DMS 配色的 X11 标题栏

适用于 Niri 通过 xwayland-satellite 绘制的普通 X11 窗口。原生 Wayland、使用客户端装饰的应用、无边框窗口以及应用内容区仍由各自的工具包或应用控制。此模块不设置 DMS 主题，不修改 GTK 全局配置。

## 安装与回退

完整安装在发行版提供 xwayland-satellite 0.8.3 时自动构建并启用。只安装配置不会联网编译此模块。已有 NiriFlow 桌面可单独运行：

```bash
./niriflow xwayland
./niriflow xwayland --rollback
```

第一条启用，第二条回退。也可通过 `./install.sh --xwayland-only` 和 `./install.sh --xwayland-only --rollback` 操作。切换时备份配置和用户程序，不结束 X11 客户端。保存工作并在方便时重新登录即可生效。主动回退后，完整安装会保留这个选择，单独运行启用命令可以恢复。

- 系统程序保持原样。模块使用 `~/.local/lib/niriflow/xwayland/`，由 `~/.config/niri/niriflow-xwayland.kdl` 指定启动器。版本不匹配或专用程序启动探测失败时，启动器调用发行版程序。
- 单独启用时会识别本项目之前的 `/usr/local/bin/xwayland-satellite` 固定路径配置，回退时若原程序仍在则恢复该路径。检测到不认识的自定义配置时停止。备份可用 `./restore.sh --list` 查看。
- 使用发行版的 C 编译器、Clang、XCB、Rust、Cargo 和本机网络，校验上游源码 SHA-256，并使用锁定的 Cargo 依赖。预编译可执行文件不提交到仓库。
- 首次构建或上游检查可运行 `NIRIFLOW_TEST_XWAYLAND=1 ./modules/xwayland/build.sh /tmp/niriflow-xwayland-test`。构建测试不修改 Niri 配置。CI 还检查安装、冲突保护、回退与备份恢复。

## 配色与刷新

模块监听 XDG 状态目录中 DMS 的会话和调色板，以及 GTK 3 设置目录。通过 inotify 接入原有事件循环。空闲时不定时轮询，不通过外部命令读取颜色。只在颜色实际改变时重绘标题栏。

- 优先依据 DMS 会话的 `isLightMode` 选择 `dms-colors.json` 中的浅色或深色。DMS 2.2 可能省略默认的深色标记。会话文件不可用时取调色板模式，缺少调色板则使用预设亮暗色或 GTK 偏好。
- 使用 `surface_container` 与 `on_surface`。对比不足时改用黑色或白色文字。临时写入损坏的调色板时保留已加载的配色。代码不记录或上传会话内容。
- 标题栏作为 Wayland 子表面，只在配色刷新时独立提交，之后恢复同步。应用无须自行刷新窗口内容。配置变更和颜色切换是两件事，只有切换或升级后台程序才需要重新登录。

## 来源

补丁针对 [xwayland-satellite 0.8.3](https://github.com/Supreeeme/xwayland-satellite/tree/b83eab900644e4c7c77982ce3d44cb490f0c5e1d)，上游作者 Shawn Wallace 及贡献者。修改了装饰绘制、主循环与测试类型标注。新增的主题模块及对上游文件的补丁采用 [MPL-2.0](LICENSE)，独立安装工具沿用 NiriFlow 原创代码许可。依赖和字体按各自上游条款使用。
