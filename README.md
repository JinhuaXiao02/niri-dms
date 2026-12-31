# niri + DMS

从 CachyOS 的 niri 26.04 和 Dux Modular Shell 2.2.1 提取的桌面配置。保留快捷键、顶栏、Dock、窗口规则、配色、Bibata-Modern-Ice 32 光标和本地修改过的显示器切换插件。

## 在新设备上安装

在 Linux 系统上，用普通用户登录其他桌面或 TTY，退出当前 niri 和 DMS 会话。确认已安装 Git，然后运行下面的命令。公开仓库允许匿名克隆，无需登录 GitHub。

```bash
git clone https://github.com/JinhuaXiao02/niri-dms.git && cd niri-dms && ./install.sh
```

已克隆仓库时，先执行 `git pull --ff-only` 获取新脚本。只在新装或明确要覆盖本机配置时运行 `./install.sh`，平时升级请用 `./update.sh`。安装软件时按提示输入 sudo 密码并确认软件源和软件包。已有图形登录界面时，安装后注销并选择 **Niri**。首次安装登录管理器时，请保存工作后重启。按 Super + Space 打开启动器，Ctrl + Alt + T 打开所选终端，Super + Shift + / 查看快捷键。

| 系统 | 桌面依赖 | Lamco RDP 原生包 |
| --- | --- | --- |
| CachyOS、Arch Linux | pacman 安装 niri、dux-shell 和配套工具，请先保持系统及软件源同步 | 优先使用现有 pacman 仓库，否则用普通用户运行 makepkg 构建 AUR 包，无需安装 yay 或 paru |
| Fedora Workstation | DNF 启用 duxlabs/dux-repo、duxlabs/dms 和 yalter/niri COPR，已核对 Fedora 45 的主要包 | 优先使用已配置的 DNF 软件源，否则下载与 Fedora 44 或 45 匹配的 RPM |
| Ubuntu 26.04 起 | APT 使用 duxlabs/dux-repo 和 duxlabs/dms 两个 PPA，已核对 26.04 | APT 安装 Lamco 官方 DEB |
| Debian 13 Trixie | APT 使用 Dux Labs 的两个 OBS 仓库，分别限定签名密钥并核对指纹 | APT 安装 Lamco 官方 DEB |

默认流程会添加上表列出的软件源。其他版本、不可变系统或已有依赖的设备可自行准备软件包后用 `./install.sh --config-only`。需要 Python 3.9+、niri、DMS 2.2+ 和所选终端。可选组件缺失会影响对应功能，如剪贴板历史或外接屏亮度控制。脚本不安装显卡驱动。

默认 Dock 包含启动器、记事本、系统监视器、取色器、二维码、设置、文件管理器和回收站。未安装 Nautilus 时跳过文件管理器。正在运行的应用仍会显示。重新部署配置会重设固定项，原有设置可从部署前备份恢复。

### 选择终端

运行 `./install.sh` 时，先选终端再安装依赖。回车沿用上次选择。首次安装默认 Kitty，如果机器上只有 Ghostty 则优先沿用它。没有交互终端时使用同一默认值，也可直接传入参数。

| 菜单 | 只安装所选终端及其配置 | 默认终端 |
| --- | --- | --- |
| 1 | `./install.sh --terminal-only --terminal kitty` | Kitty |
| 2 | `./install.sh --terminal-only --terminal ghostty` | Ghostty |
| 3 | `./install.sh --terminal-only --terminal both` | Kitty |
| 4 | `./install.sh --terminal-only --terminal both --default-terminal ghostty` | Ghostty |

上表适用于已经装好本项目的桌面。退出 Niri 和 DMS 后，在 TTY 或其他桌面运行。也可直接运行 `./install.sh --terminal-only` 打开菜单。这个模式会保留其他桌面设置，不操作 Lamco、登录管理器和防火墙。**新装整个桌面时去掉 `--terminal-only`**，例如 `./install.sh --terminal ghostty`。

安装器同步 Ctrl + Alt + T、Niri 的 `TERMINAL`、DMS 的 `terminalOverride` 和 `~/.config/xdg-terminals.list`。已有终端不会被卸载，其他候选项保留在列表后面。列表也可能影响同一账户的其他桌面。选择记录在 `~/.local/state/niri-dms/terminal-selection`，不会随 `sync.sh` 公开。仅配置和只读检查也支持 `--terminal`、`--default-terminal`。

### 终端外观

两款终端都使用 Adwaita Mono 12 pt、深蓝灰背景、浅蓝色光标和选区。背景为 85% 不透明，Niri 负责轻微模糊，文字保持清晰。单个窗口保留可拖动的标题栏，第二个标签打开后再显示标签栏。新开窗口生效。

- **Kitty** 加载 [niri-dms.conf](.config/kitty/niri-dms.conf)。完整安装和单独安装终端会用校验过的 0.51.1 源码，在本机编译 [Wayland 标题栏修正](modules/terminals/titlebar.patch)，使标题栏与主体同色、同透明度，切换焦点时文字和按钮亮度保持一致。编译需要 C 编译器、Wayland 开发库和网络。兼容的构建会复用。选择 Ghostty 单装时不会执行这一步。
- 如果系统 Kitty 较旧，安装器会在 x86_64 或 ARM64 上额外安装校验过的官方 0.51.1 到 `~/.local/opt/kitty-0.51.1`，由 `~/.local/bin/kitty` 和 `kitten` 启动。请确保 `~/.local/bin` 优先于系统目录。系统软件包保持原样。遇到较新版本或模块校验不符时使用原生标题栏。移除 `kitty.conf` 中的 `geninclude titlebar-local/titlebar.py` 可以停用修正。
- **Ghostty** 使用发行版或已启用软件源的 `ghostty` 包。请确认软件源可用。安装器在 `~/.config/ghostty/config.ghostty` 中引入 [niri-dms.conf](.config/ghostty/niri-dms.conf)，通过相对路径加载 [标题栏样式](.config/ghostty/niri-dms.css)。若只有旧版 `config`，继续使用该文件。保留个人 `gtk.css`。
- 个人选项可写在主配置的引入行之后。部署时只备份并更新所选终端的配置。`--config-only` 不安装软件或编译标题栏。恢复配置不会卸载软件、删除用户级 Kitty 程序或移除编译依赖。

## VMware 虚拟机

完整安装会自动检测 VMware，实体机和其他虚拟化环境会跳过。已安装桌面的客户机可运行 `./install.sh --vmware-only` 单独适配，不覆盖桌面设置。Fedora 45 x86_64、Tools 13.1.10 和 Niri 的组合支持原生剪贴板插件，首次构建需要编译依赖。其他版本使用发行版代理。

[VMware 模块说明](modules/vmware/README.md)包含检查、撤销、共享文件夹、自动分辨率和 Linux 宿主机可选剪贴板助手。部分原生 Wayland 应用复制后需要在宿主机使用该助手以免粘贴到上一次复制的内容。

## 插件安装和旧版迁移

[显示器切换和远程桌面](https://github.com/JinhuaXiao02/dms-plugins) 在独立仓库维护。本项目负责安装、桌面布局、服务端依赖及版本选择。[插件锁文件](.config/dms/plugins.lock.json) 指定两个插件共用的提交。首次安装、`--config-only` 和 `--check` 在本机没有所需版本时会通过 Git 从 GitHub 下载。

如果旧版出现 `repository does not exist`，可在主项目目录单独迁移。请先结束 DMS 插件更新或安装操作。

```bash
git pull --ff-only
./install.sh --plugins-only
```

此命令以普通用户运行。它会先在临时目录校验插件，再备份和替换两个插件、共享 Git 仓库、来源记录及锁文件。它保留其他插件、已有开关、显示器布局、快捷键和远程桌面服务状态。旧的同名插件目录会进入备份，手动修改过的源文件不会自动合并。新共享仓库有未提交改动时停止。安装后在 DMS 设置中重新检查更新，必要时重新加载插件。

- 两个插件通过相对链接指向 `~/.config/dms/plugins/.repos/` 中同一个工作区。更新其中一个会同时更新这份工作区。DMS 注册表可能仍显示原作者信息，实际来源可在 `~/.config/dms/plugins.lock.json` 与 Git 的 origin 中核对。
- DMS 界面对未列入注册表的插件可能跳过更新检查。可分别运行 `dms plugins update --check displayOutput` 和 `dms plugins update --check remoteDesktop`，只检查版本。
- 使用 `git pull --ff-only` 后再执行 `./install.sh --plugins-only`，可将两者统一到主项目验证过的版本。如果已经在 DMS 中更新到更高版本，这一步可能回退插件。
- 插件迁移备份也可通过 `./restore.sh --list` 查看。退出桌面后运行 `./restore.sh 备份名` 恢复，不会回滚其他桌面设置。

## 图形登录

完整安装会在桌面配置通过验证并部署后检查 systemd 登录管理器。检测到已有的 display-manager 服务、GDM、SDDM、LightDM、greetd、Ly 等常见服务或现有 greetd 配置时，保留原有设置，包括已禁用或屏蔽的服务。无法查询 systemd 时停止该步骤。

没有登录管理器时，脚本安装 [DMS Greeter](https://duxlabs.dev/docs/dms-greeter/installation) 和 greetd，启用开机图形登录，保留当前终端。Fedora、Ubuntu 和 Debian 使用 dux-greeter 包。Arch 系优先使用现有仓库，缺包时使用固定版本的 AUR dux-greeter-bin 2.2.2 构建文件。重启后选择用户名和 Niri 会话，输入系统密码。脚本不开启自动登录，不同步个人主题，也不修改家目录访问权限。

`--config-only`、`--check`、配置恢复和日常升级不会配置登录管理器。桌面配置备份不包含系统级登录设置。在 Fedora 的本地 kmscon 终端仍可使用 `kmscon-launch-gui niri-session` 手动启动桌面。

## 远程桌面

**完整安装会部署原生 Lamco 1.4.6、当前用户的主动断开及采集恢复修正版和 DMS 插件。首次安装后，插件可见，远程桌面与登录自启均关闭。** 已有 Lamco 的设备保留原来的运行状态及自启选择。仅安装配置时用 `./install.sh --config-only`，它不安装服务端，也不操作 Lamco 服务。

在 **DMS 设置 → 插件 → 远程桌面 → 齿轮** 中管理 [Lamco RDP Server](https://lamco.ai/products/lamco-rdp-server/docs/v1/niri/)。上方开关控制插件本身，下方「远程桌面」开关控制当前服务，「登录后自动启动」单独控制下一次登录。也可按 Super + S 打开控制中心，点击「远程桌面」切换服务，展开详情查看或复制地址。有连接时，顶栏左侧的工作区切换器与当前窗口标题之间显示橙色共享按钮，点击一次即可断开当前连接，保留监听和自启。没有连接时自动隐藏。旧版用户仅运行 `--plugins-only` 不会改变现有布局，需在顶栏编辑器加入「远程桌面」并重载 DMS。

**主动断开与自动重连**

完整安装会在本机编译[插件仓库提供的服务端修正](https://github.com/JinhuaXiao02/dms-plugins/tree/938733674d30da2fc38c18f99ad722649c88234a/remoteDesktop)。点击断开后，服务端先发送 `Deactivate All`，再根据客户端能力发送断开原因和结束通知。已在 Fedora 虚拟机上用 RDM 和开启自动重连的 FreeRDP 验证。Android Windows App 尚未实测。客户端仍可发起新的登录。

- 安装器校验构建脚本和上游源码的 SHA-256，安装系统编译依赖。已有 Rust 1.95+ 和 Cargo 时直接使用，否则在临时目录准备 Rust 1.95。首次构建需要数 GB 临时空间，可用 `CARGO_BUILD_JOBS=2 ./install.sh` 降低并发。构建完成后清理临时目录，系统编译依赖会保留。
- 修正版放在 `~/.local/lib/dms-lamco-1.4.6`，由当前用户的 systemd 服务启动。原生包、PAM 认证和 GUI 保留。重复安装时检查修正版与服务启动路径，验证通过就跳过编译。已有其他版本时会提示不兼容，避免自动降级。系统包升级到其他版本后，启动器会在下次启动服务时使用系统版。
- 单独补装或重试可运行 `./install.sh --lamco-only`，不修改桌面配置和防火墙。若原版服务正在运行，请先在被控机关闭远程桌面。仅运行 `--config-only`、`--plugins-only` 或日常更新不会部署此修正。
- 运行 `~/.local/bin/lamco-rdp-rollback` 回到系统版。完整重装会保留手动回退选择。要恢复修正版，运行 `./install.sh --lamco-only`，下次启动服务时生效。

**锁屏与采集恢复**

在 Niri 会话中，远程登录不会自动解锁已锁定的桌面。请在实时锁屏界面输入密码。若时钟不再更新，请先停止输入。修正版在原显示器消失时暂停远程输入，等待同名输出返回，重建采集并发出新画面后恢复输入。RDP 重新连接也会刷新采集。不会自动换到其他显示器。

以前装过仅修正主动断开的版本，也可以运行 `./install.sh --lamco-only` 升级。构建成功后，旧版用户程序备份到 `${XDG_STATE_HOME:-~/.local/state}/niri-dms/lamco-capture.*`，安装器保留自启状态，不强制重启正在使用的服务。确认可以断开现有连接后，在控制中心关闭再开启远程桌面即可生效。

**原生包与服务设置**

- 新装时脚本会取消 Lamco 安装包给所有用户设置的默认自启，停止并禁用当前用户的 `app-io.lamco.rdp-server.service` 和 `app-io.lamco.rdp-server.socket`，逐项检查已加载、未运行、未启用。不会屏蔽单元或修改监听地址、登录密码。防火墙单独选择，默认保留现状。若安装在这一步中断，重新运行完整安装即可重试检查。
- [官方发布包](https://github.com/lamco-admin/lamco-rdp-server/releases/tag/v1.4.6)固定为 1.4.6，支持 x86_64 和 ARM64，下载后校验 SHA-256。AUR 路径校验固定版本的构建文件并通过 makepkg 校验源码，编译需要较多内存和磁盘空间。直接安装 DEB/RPM 不添加 Lamco 更新源，后续请自行关注版本更新。
- [Lamco 原生包](https://lamco.ai/products/lamco-rdp-server/docs/v1/installation/)使用系统用户认证。DEB 和 RPM 安装脚本可能在 `/etc/fuse.conf` 开启 `user_allow_other`，供剪贴板文件传输使用。恢复桌面配置不会撤销系统软件包的改动。
- 地址由本机监听端口和网卡动态生成，优先显示 Tailscale。能否连接还取决于路由及防火墙。显示「监听所有接口」时，其他网络也可能访问该端口。
- 组件管理当前用户的 `app-io.lamco.rdp-server.service`。检测到已有连接或连接数未知时，关闭前需在 8 秒内再次点击。按需启动的 socket 处于活动状态时，控制中心禁用服务开关，顶栏仍可单独断开连接。
- 如果只需读状态，可运行 `python3 -I ~/.config/dms/plugins/remoteDesktop/rdp.py status`。在 [dms-plugins](https://github.com/JinhuaXiao02/dms-plugins) 中运行 `python3 -B tests/test_rdp.py` 可执行隔离测试，测试不会操作真实服务。

### 远程桌面防火墙

完整安装在实体机和虚拟机上都会检测已启用的 [firewalld](https://firewalld.org/documentation/man-pages/firewall-cmd.html) 或 [UFW](https://ubuntu.com/server/docs/how-to/security/firewalls/)。安装器显示现有规则，提示选择 **TCP 3389** 的入站来源。直接回车或非交互安装均保留原规则。已安装的设备可以在当前桌面用普通用户运行 `./install.sh --rdp-firewall` 单独配置，不需要退出 Niri。

| 选项 | 允许的来源 | 非交互参数 |
| --- | --- | --- |
| 1（默认） | 保留现状，不增删规则 | `--source keep` |
| 2 | 指定客户端 IP 或 CIDR，支持 IPv4 和 IPv6 | `--source 192.168.56.1` |
| 3 | 当前默认路由网卡上的 IPv4 私有网段，多个网卡可能对应多个网段 | `--source lan` |
| 4 | 已连接的 Tailscale 网络 | `--source tailscale` |
| 5 | 所有可达来源，可能包括公网 | `--source all` |

例如，仅允许 VMware 宿主机时，选 2 并输入宿主机虚拟网卡的 IP，勿填虚拟机自身 IP 或 NAT 网关。通过 Tailscale 连接时，选 4 并用目标设备的 Tailscale 地址连接。UFW 匹配 `tailscale0`，firewalld 匹配该接口所在区域、Tailscale 来源范围及本机的 Tailscale 目标地址。网段或地址发生变化后需重新检查。

- 选择放行只会追加规则，不能收窄此前的广泛放行。firewalld 分别写入当前和永久配置，不重载其他规则。指定 IP 和所有来源使用默认区域，可用 `--zone 区域名` 指定其他区域。UFW 按其当前的 IPv6 设置处理。
- 脚本不启动防火墙、不修改其他防火墙后端、不做路由器端口转发。使用自定义端口时请保留现状并单独配置。防火墙规则不属于桌面快照，恢复桌面配置不会撤销放行。
- **放行端口不会启动服务**。新装后请登录 Niri，在控制中心开启远程桌面。只安装配置、插件或 VMware 工具，以及检查、升级和恢复，都不会修改防火墙。

## 日常维护

以下命令在仓库目录内以普通用户运行，使用默认的 `~/.config` 和 `~/.local/state` 路径。更新脚本不会把仓库快照覆盖到家目录。建议先保存工作，在其他桌面或 TTY 中升级。

| 目的 | 命令 | 行为 |
| --- | --- | --- |
| 单独部署插件 | `./install.sh --plugins-only` | 备份并部署主项目指定的两个插件版本 |
| 预览升级 | `./update.sh --dry-run` | 只显示本机将使用的包管理器命令 |
| 检查本机 | `./update.sh --check` | 检查正在使用的配置、版本和两套插件 |
| 备份配置 | `./update.sh --backup-only` | 即使当前配置无法解析也能单独备份 |
| 升级桌面 | `./update.sh` | 预检、备份、更新软件包、复检 |
| 预览同步 | `./sync.sh` | 在本机显示可公开的变更，不提交、不联网 |
| 推送同步 | `./sync.sh --push` | 审阅差异并输入 `PUSH` 后提交到 origin/main |
| 查看备份 | `./restore.sh --list` | 按新到旧列出备份名、来源和已记录的版本 |
| 恢复配置 | `./restore.sh 备份名` 或 `./restore.sh --latest` | 检查备份，保存当前配置，再恢复指定或最近一份备份 |

### 软件包更新范围

- **CachyOS / Arch** 使用 `pacman -Syu` 做完整系统升级，可能更新内核、驱动和其他软件。请核对 pacman 的事务清单。这条命令不重建 AUR 软件。
- **Fedora Workstation** 使用 `dnf upgrade --refresh niri dms`。**Ubuntu / Debian** 刷新 APT 索引后仅升级已安装的 niri、dms 及必要依赖，不允许移除软件包。以上操作沿用现有软件源。
- 更新不会重装插件、拉取 Git 配置、自动重启桌面或操作 Lamco 的启停开关。直接安装的 Lamco DEB/RPM 没有专用更新源。升级后重新登录，并检查显示器切换和远程桌面面板。若 DMS 在首次启动时迁移了设置，再运行一次 `./update.sh --check`。
- 本机检查使用 `niri validate`，解析 DMS 配置、插件清单和入口，检查最低版本与 RDP 辅助程序语法。安装 Qt 6 的 `qmlformat` 后还会检查 QML 语法。使用 `--check --require-qml` 要求该检查必须执行。`./install.sh --check` 则在临时目录检查即将部署的仓库配置。

### 公开同步边界

`sync.sh` 只同步 niri 主配置和指定的 DMS KDL 片段、DMS 外观、布局、输入偏好，以及两个插件的部分开关。仪表盘只同步卡片标识和位置尺寸，不导出插件自定义选项。同步调色板时，仅接受仓库已有颜色字段的十六进制色值及深浅模式。Dock 同步保留仓库默认固定项，不导出个人固定的应用和文件夹。它跳过输出布局、显卡路径、壁纸、会话、剪贴板、认证文件、第三方插件数据和插件代码。具体字段见 [sync_config.py](sync_config.py)。DMS 恢复默认值后省略的偏好字段也可能从仓库中移除。

推送需要干净的 main 分支、与 origin/main 一致的提交，以及仓库写权限。匿名克隆可以预览，推送需要 Git 身份和 GitHub 授权。脚本拒绝部分可疑值和越界路径，但无法识别所有隐私内容。请特别核对自定义快捷键里的命令、应用名和文本。推送失败时检查 `git status` 和 `git log -1`，不会强制改写远端。

### 备份与恢复

备份位于 `~/.local/state/niri-dms-backups/`，可能包含本机私有数据，请勿上传。安装前备份即将替换的项目，更新和手动备份还包含显示器布局及原机显卡选择脚本和服务片段。具体路径见 [install.py](install.py) 的 TARGETS 和 UPDATE_TARGETS。未纳入管理的个人文件、第三方插件和软件包不在备份内。

恢复前退出 niri 和 DMS，核对备份名称。首次安装前的备份可能为空，恢复时会移除当时不存在的受管文件。恢复会创建一份新的「恢复前」备份，因此再次运行 `./restore.sh --latest` 可以撤销刚才的恢复。新格式校验文件内容与符号链接，旧格式只能检查清单。**恢复只影响配置，不能降级系统软件包。** 仍支持 `./install.sh --restore 备份完整路径`。

## 自动兼容性检查

[GitHub Actions](https://github.com/JinhuaXiao02/niri-dms/actions/workflows/desktop.yml) 在推送到 main、提交拉取请求、手动触发及每周一北京时间 09:17 的计划任务中运行。检查 DMS 稳定版中插件依赖的接口名称，并使用 niri 最新稳定版的 niri-config 解析仓库主配置。在临时 Arch 容器里用软件源当前版本验证安装、恢复、实际部署的 niri 配置和 QML 语法。软件源版本滞后时会标注差异，实际测试版本以运行日志为准。流程只读，不会升级个人电脑。静态检查无法覆盖实际图形会话、显卡和远程连接。

根据 [GitHub 的定时任务规则](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)，公开仓库连续 60 天没有活动会被停用定时任务。届时在 Actions 中重新启用 Desktop compatibility 即可。

## 迁移行为

- 仓库保留原机的显卡选择脚本、服务配置及显示器快照。安装器跳过这些机器专属设置，用当前用户的家目录启动脚本，由 niri 选择渲染设备。新设备没有既有布局时自动识别屏幕，已有的输出布局会保留。
- 安装器会替换 niri 主配置和 dms 子目录、DMS 主设置、显示器插件、远程桌面插件、光标主题及配套启动脚本。它合并插件注册信息和会话偏好，保留目标机其他插件、壁纸和显示器设置。原壁纸图片、搜索历史、剪贴板、认证数据、笔记和另一套桌面主题均未打包。
- DMS 优先使用系统已有的用户服务，附加 `90-niri-only.conf` 限定在有 NIRI_SOCKET 时启动。没有服务时直接运行 `dms run`。如果需要在其他桌面使用同一 DMS 服务，请先检查该限制。
- [Display Output](https://github.com/xyzsteven/dms-displayoutput) 的修改版在 [dms-plugins/displayOutput](https://github.com/JinhuaXiao02/dms-plugins/tree/main/displayOutput) 维护，保留原作者和 MIT 许可证。[Bibata Modern Ice 2.0.6](https://github.com/ful1e5/Bibata_Cursor/tree/v2.0.6) 的文件和许可证位于 `.icons/Bibata-Modern-Ice/`。

## 验证

运行 `bash tests/terminals.sh` 检查交互选择与软件包清单。运行 `bash tests/lamco.sh` 和 `bash tests/lamco-fix.sh` 可在模拟环境中检查各发行版的安装分支、默认关闭、升级保护和中断恢复。装好依赖后可运行 `bash tests/smoke.sh`。它在临时 HOME 测试首次安装、重复安装、已有设置、恢复及损坏的 JSON，最后一次故意提供无效 JSON，应以 PASS 结束。该测试不启动图形会话。

软件源参考 [DMS 安装指南](https://duxlabs.dev/docs/dms/installation)、[Dux 软件仓库](https://duxlabs.dev/docs/repo/) 和 [niri 快速开始](https://github.com/niri-wm/niri/blob/main/docs/wiki/Getting-Started.md)。
