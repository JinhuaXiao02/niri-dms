# VMware 客户机适配

完整安装和 `./install.sh --vmware-only` 都通过 `systemd-detect-virt` 判断当前系统。只有检测结果为 `vmware` 才会安装软件、启动服务或写入用户配置。实体机、其他虚拟化平台、容器及无法检测的环境直接跳过。请在完整的 NiriFlow 仓库中运行，模块使用主项目的资源清单和版本检测工具。

## 客户机

先关闭虚拟机，在 VMware Workstation 的显示器设置中开启 3D 图形加速。即使看到 `/dev/dri/renderD128` 也可能没有 3D 能力。完整安装会读取 vmwgfx 驱动的 3D 标志。可用 `python3 modules/vmware/graphics.py` 单独检查，返回值 0 表示已启用，1 表示未启用，2 表示无法确认。

在 VMware Workstation 的虚拟机设置中启用复制粘贴。需要自动分辨率时，打开 **View → Autosize → Autofit Guest**。需要文件互传时，只共享准备交换的目录。模块不会在宿主机上创建共享，也不会放宽 VMware 隔离策略。

在主项目根目录执行以下命令。只安装此模块时无需退出当前 Niri 会话。

```bash
./install.sh --vmware-only
./modules/vmware/install.sh --check
```

- Fedora 安装 open-vm-tools、桌面组件、wl-clipboard 和 Xwayland Satellite。若 vmblock 挂载要求 `mount.fuse` 而系统仅有 `mount.fuse3`，另外安装 fuse。已有软件由包管理器保留。
- 原生剪贴板适配面向 **Fedora x86_64、open-vm-tools 13.1.10、Niri**，已在 Fedora 45、Niri 26.12 测试。其他 Tools 版本和支持的其他发行版使用发行版代理，未验证原生 Wayland 剪贴板。非 Niri 会话仍使用原厂启动程序。
- 首次运行需要联网。构建使用普通用户权限，依赖由 DNF 列出并确认。测试环境编译依赖下载约 119 MiB，占用约 461 MiB。模块不自动卸载软件包。再次运行会复用本地构建。
- `--check` 检查服务、挂载和运行中的代理。实际同步需要进出虚拟机画面。切换后稍等再粘贴，终端一般用 Ctrl+Shift+V。双向共享可能传递敏感内容，请只对受信任的虚拟机开启。
- 文件交换使用 VMware Shared Folders。Workstation 中启用共享后在客户机访问 `/mnt/hgfs`，可用 `vmware-hgfsclient` 列出共享名称。没有共享时目录为空或未挂载是正常现象。此模块未验证从桌面直接拖放文件或通过剪贴板传文件。

## Linux 宿主机可选助手

部分 GNOME Wayland 应用复制后，运行于 XWayland 的 Workstation 仍可能发送旧内容。遇到这种情况，在**宿主机**的项目根目录运行以下命令。它不会随客户机安装自动启动。

```bash
python3 modules/vmware/host-copy.py --watch
```

保持该命令运行，先在应用里复制，再切入 VMware。按 Ctrl+C 退出。去掉 `--watch` 可只转交一次当前纯文本。依赖 Python 3、PyGObject、GTK 3 和 xprop。Ubuntu 的软件包为 python3-gi、gir1.2-gtk-3.0 和 x11-utils。

监听模式只订阅活动窗口变化，在切入本用户的 VMware Workstation 窗口时向 X11 重新提供剪贴板文本。它不联网、不保存历史，系统剪贴板管理器仍可能保存内容。会跳过标记为敏感的内容、文件列表和图片，无法识别无标记的密码。纯文本转交可能丢失富文本格式。

## 实现与撤销

构建使用 [VMware open-vm-tools 13.1.10](https://github.com/vmware/open-vm-tools/releases/tag/stable-13.1.10) 和 [ovt-wayland 的三个补丁](https://github.com/goproslowyo/ovt-wayland/tree/4bdc2007879b28d5bbde67ab4e5f861cd32d5beb/patches)（0201 至 0203），下载时逐个校验 SHA-256。只编译 libdndcp.so，使用 ext-data-control-v1 和 VMware 原生剪贴板通道。仓库不分发第三方二进制。插件位于 `~/.local/lib/niri-dms/vmware/`，通过现有 VMware XDG 自启动单元的用户级 drop-in 启动。没有额外开放网络端口、输入设备访问权限或覆盖系统插件。

恢复发行版桌面代理可执行 `./modules/vmware/install.sh --remove`。该命令只移除模块的用户文件和 drop-in，保留系统包、系统服务和宿主机共享设置。此模块独立于桌面配置快照，`restore.sh` 不卸载该模块。
