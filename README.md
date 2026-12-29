# niri + DMS

从 CachyOS 的 niri 26.04 和 Dux Modular Shell 2.2.1 提取的桌面配置。保留快捷键、顶栏、Dock、窗口规则、配色、Bibata-Modern-Ice 32 光标和本地修改过的显示器切换插件。

## 在新设备上安装

在有图形登录管理器的 Linux 系统上，用普通用户登录其他桌面或 TTY，退出当前 niri 和 DMS 会话。确认已安装 Git，然后运行下面的命令。公开仓库允许匿名克隆，无需登录 GitHub。

```bash
git clone https://github.com/JinhuaXiao02/niri-dms.git && cd niri-dms && ./install.sh
```

如果已经克隆仓库，在仓库内运行 `git pull --ff-only && ./install.sh`。安装软件时按提示输入 sudo 密码并确认软件源和软件包。配置安装结束后，注销，在登录界面选择 **Niri**。按 Super + Space 打开启动器，Ctrl + Alt + T 打开 Ptyxis，Super + Shift + / 查看快捷键。

| 系统 | 桌面依赖 | Lamco RDP 原生包 |
| --- | --- | --- |
| CachyOS、Arch Linux | pacman 安装 niri、dux-shell 和配套工具，请先保持系统及软件源同步 | 优先使用现有 pacman 仓库，否则用普通用户运行 makepkg 构建 AUR 包，无需安装 yay 或 paru |
| Fedora Workstation | DNF 启用 duxlabs/dux-repo、duxlabs/dms 和 yalter/niri COPR，已核对 Fedora 45 的主要包 | 优先使用已配置的 DNF 软件源，否则下载与 Fedora 44 或 45 匹配的 RPM |
| Ubuntu 26.04 起 | APT 使用 duxlabs/dux-repo 和 duxlabs/dms 两个 PPA，已核对 26.04 | APT 安装 Lamco 官方 DEB |
| Debian 13 Trixie | APT 使用 Dux Labs 的两个 OBS 仓库，分别限定签名密钥并核对指纹 | APT 安装 Lamco 官方 DEB |

默认流程会添加上表列出的软件源。其他版本、不可变系统或已有依赖的设备可自行准备软件包后用 `./install.sh --config-only`。需要 Python 3.9+、niri、DMS 2.2+ 和 Ptyxis。可选组件缺失会影响对应功能，如剪贴板历史或外接屏亮度控制。脚本不安装显卡驱动、登录管理器或 Dock 中固定的第三方应用。

## 远程桌面

**完整安装会同时部署 Lamco RDP 服务端和 DMS 插件。首次安装后，插件可见，远程桌面与登录自启均关闭。** 已有 Lamco 的设备保留原来的运行状态及自启选择。仅安装配置时用 `./install.sh --config-only`，它不安装服务端，也不操作 Lamco 服务。

在 **DMS 设置 → 插件 → 远程桌面 → 齿轮** 中管理 [Lamco RDP Server](https://lamco.ai/products/lamco-rdp-server/docs/v1/niri/)。上方开关控制插件本身，下方「远程桌面」开关控制当前服务，「登录后自动启动」单独控制下一次登录。也可按 Super + S 打开控制中心，点击「远程桌面」切换服务，展开详情查看或复制地址。插件不在状态栏或 Dock 添加图标。

- 新装时脚本会取消 Lamco 安装包给所有用户设置的默认自启，停止并禁用当前用户的 `app-io.lamco.rdp-server.service` 和 `app-io.lamco.rdp-server.socket`，逐项检查已加载、未运行、未启用。不会屏蔽单元，也不修改防火墙、监听地址或登录密码。若安装在这一步中断，重新运行完整安装即可重试检查。
- [官方发布包](https://github.com/lamco-admin/lamco-rdp-server/releases/tag/v1.4.6)固定为 1.4.6，支持 x86_64 和 ARM64，下载后校验 SHA-256。AUR 路径校验固定版本的构建文件并通过 makepkg 校验源码，编译需要较多内存和磁盘空间。直接安装 DEB/RPM 不添加 Lamco 更新源，后续请自行关注版本更新。
- [Lamco 原生包](https://lamco.ai/products/lamco-rdp-server/docs/v1/installation/)使用系统用户认证。DEB 和 RPM 安装脚本可能在 `/etc/fuse.conf` 开启 `user_allow_other`，供剪贴板文件传输使用。恢复桌面配置不会撤销系统软件包的改动。
- 地址由本机监听端口和网卡动态生成，优先显示 Tailscale。能否连接还取决于路由及防火墙。显示「监听所有接口」时，其他网络也可能访问该端口。
- 组件管理当前用户的 `app-io.lamco.rdp-server.service`。检测到已有连接或连接数未知时，关闭前需在 8 秒内再次点击。按需启动的 socket 处于活动状态时，组件只显示状态，避免错误地显示已关闭。
- 如果只需读状态，可运行 `python3 -I ~/.config/dms/plugins/remoteDesktop/rdp.py status`。运行 `python3 tests/test_rdp.py` 可执行隔离测试，测试不会操作真实服务。

## 检查与恢复

```bash
./install.sh --check
./install.sh --config-only
./install.sh --restore ~/.local/state/niri-dms-backups/实际备份目录名
```

- `--check` 只在临时目录生成配置，检查 DMS 版本、JSON、光标链接及 niri 配置。
- 安装及恢复前都会将即将替换的文件备份到 `~/.local/state/niri-dms-backups/`，终端显示具体目录。备份可能含个人数据，请保存在本机。
- 恢复按清单替换受管文件，移除原先不存在的受管文件。软件包、软件源和新建的空目录会保留。恢复时也请先退出 niri 和 DMS。
- 使用默认的 `~/.config` 与 `~/.local/state` 路径。请保留 Git 符号链接，避免手动将整个仓库覆盖到家目录。

## 迁移行为

- 仓库保留原机的显卡选择脚本、服务配置及显示器快照。安装器跳过这些机器专属设置，用当前用户的家目录启动脚本，由 niri 选择渲染设备。新设备没有既有布局时自动识别屏幕，已有的输出布局会保留。
- 安装器会替换 niri 主配置和 dms 子目录、DMS 主设置、显示器插件、远程桌面插件、光标主题及配套启动脚本。它合并插件注册信息和会话偏好，保留目标机其他插件、壁纸和显示器设置。原壁纸图片、搜索历史、剪贴板、认证数据、笔记和另一套桌面主题均未打包。
- DMS 优先使用系统已有的用户服务，附加 `90-niri-only.conf` 限定在有 NIRI_SOCKET 时启动。没有服务时直接运行 `dms run`。如果需要在其他桌面使用同一 DMS 服务，请先检查该限制。
- [Display Output](https://github.com/xyzsteven/dms-displayoutput) 的本地修改版随仓库提供，更新上游插件可能覆盖修改。[Bibata Modern Ice 2.0.6](https://github.com/ful1e5/Bibata_Cursor/tree/v2.0.6) 的文件和许可证位于 `.icons/Bibata-Modern-Ice/`。

## 验证

运行 `bash tests/lamco.sh` 可在模拟环境中检查各发行版的安装分支、默认关闭、升级保护和中断恢复。装好依赖后可运行 `bash tests/smoke.sh`。它在临时 HOME 测试首次安装、重复安装、已有设置、恢复及损坏的 JSON，最后一次故意提供无效 JSON，应以 PASS 结束。该测试不启动图形会话。

软件源参考 [DMS 安装指南](https://duxlabs.dev/docs/dms/installation)、[Dux 软件仓库](https://duxlabs.dev/docs/repo/) 和 [niri 快速开始](https://github.com/niri-wm/niri/blob/main/docs/wiki/Getting-Started.md)。
