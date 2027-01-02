# 安装指南

[远程桌面选项与回退](rdp.md) · 新安装默认使用官方 Niri，保留已有选择。完整安装可选 `--rdp-backend keep|niri|dpms`。

## 在新设备上安装

在 Linux 系统上，用普通用户登录其他桌面或 TTY，退出当前 niri 和 DMS 会话。确认已安装 Git，然后运行下面的命令。公开仓库允许匿名克隆，无需登录 GitHub。

```bash
git clone --depth 1 https://github.com/JinhuaXiao02/niriflow.git && cd niriflow && ./install.sh
```

Linux 文字控制台（如 Ctrl + Alt + F3 打开的 TTY）自动使用英文安装菜单，图形终端跟随系统语言，中文环境显示简体中文，其他语言回退英文。切换到 TTY 前请先注销 Niri。脚本在交互模式检查终端设备和 `TERM=linux`，不会修改系统语言。菜单编号、默认值和安装行为不随语言变化。个别模块的进度和诊断日志仍可能显示中文。

也可以把 `--lang en`、`--lang zh` 或 `--lang auto` 放在 `./install.sh` 后的首个参数。可以只为本次安装指定语言，例如 `NIRIFLOW_INSTALL_LANG=en ./install.sh`。改用 `zh` 强制中文，`auto` 恢复自动识别。用 `./install.sh --help` 可先检查显示语言。

已克隆仓库时，先执行 `git pull --ff-only` 获取新脚本。运行 `./install.sh` 打开[安装与维护菜单](manage.zh-CN.md)。新装选推荐或自定义安装。已有安装选 1 检查更新与修复，更新系统包选 4 → 1。需要重装时进入高级维护。安装软件时按提示输入 sudo 密码并确认软件源和软件包。已有图形登录界面时，安装后注销并选择 **Niri**。首次安装登录管理器时，请保存工作后重启。按 Super + Space 打开启动器，Ctrl + Alt + T 打开所选终端，Super + Shift + / 查看快捷键。

| 系统 | 桌面依赖 | Lamco RDP 原生包 |
| --- | --- | --- |
| CachyOS、Arch Linux | pacman 安装 niri、dux-shell 和配套工具，请先保持系统及软件源同步 | 优先使用现有 pacman 仓库，否则用普通用户运行 makepkg 构建 AUR 包，无需安装 yay 或 paru |
| Fedora Workstation | DNF 启用 duxlabs/dux-repo、duxlabs/dms 和 yalter/niri COPR，已核对 Fedora 45 的主要包 | 优先使用已配置的 DNF 软件源，否则下载与 Fedora 44 或 45 匹配的 RPM |
| Ubuntu 26.04 起 | APT 使用 duxlabs/dux-repo 和 duxlabs/dms 两个 PPA，已核对 26.04 | APT 安装 Lamco 官方 DEB |
| Debian 13 Trixie | APT 使用 Dux Labs 的两个 OBS 仓库，分别限定签名密钥并核对指纹 | APT 安装 Lamco 官方 DEB |

默认流程会添加上表列出的软件源。其他版本、不可变系统或已有依赖的设备可自行准备软件包后用 `./install.sh --config-only`。需要 Python 3.9+、niri、DMS 2.2+ 和所选终端。可选组件缺失会影响对应功能，如剪贴板历史或外接屏亮度控制。脚本不安装显卡驱动。

默认 Dock 包含启动器、记事本、系统监视器、取色器、二维码、设置、文件管理器和回收站。未安装 Nautilus 时跳过文件管理器。正在运行的应用仍会显示。重新部署配置会重设固定项，原有设置可从部署前备份恢复。

### 首次登录

- **VMware 图形**　在虚拟机关机时开启「显示器 → 加速 3D 图形」。完整安装、`--config-only` 和 `--check` 会预检 VMware 渲染能力。确认关闭 3D 时，交互安装默认取消，可明确选择继续。非交互安装和 `--check` 输出警告。权限不足时只提示无法确认。
- **界面语言**　Fedora 可能在文本控制台将中文改成英文。安装器从 `/etc/locale.conf`、`~/.i18n` 和 `~/.config/locale.conf` 依次读取明确的 LANG 设置，优先采用用户选择。中文、日文和韩文环境使用 Niri 用户服务配置恢复图形会话的语言。新部署的 DMS Greeter 沿用系统语言，已有登录管理器和终端语言设置保持不变。上游 DMS Greeter 2.2.2 的简体中文词条尚未覆盖用户选择和自动登录等标签，缺少译文时会显示英文。
- **中文输入**　已安装 fcitx5-rime 且没有 Fcitx5 用户配置时，首次部署提供英文键盘与 Rime。**Ctrl+Shift+空格** 切换，**Ctrl+空格** 仍打开搜索。检测到朙月拼音简化字方案时优先使用它。已有输入法组、快捷键和自定义方案会保留。已有用户可在 Fcitx5 配置工具里添加 Rime 并选择空闲的切换键。
- **候选框外观**　新装默认使用 Noto Sans CJK SC 11 号字，横排显示，Rime 每页 7 项。首次登录在 DMS 生成主题前可先使用原生样式，之后跟随壁纸取色和明暗模式。已有桌面可运行 `./niriflow fcitx5` 补齐缺失的配置，详见[输入法模块](../modules/fcitx5/README.md)。
- **数字小键盘回车**　完整安装和 `--config-only` 会给已启用 Rime 的用户补齐雾凇拼音（`rime_ice`）、朙月拼音（`luna_pinyin`）及其简化字方案（`luna_pinyin_simp`）中缺少的方案补丁。中文组词时按小回车会提交原始英文并收起候选框，再按一次回车才执行命令。未组词时小回车仍由应用处理。安装器不替换已有的 `<方案名>.custom.yaml` 或符号链接。若已有自定义文件仍有此问题，可在对应文件的 `patch:` 下添加 `"editor/bindings/KP_Enter": commit_raw_input`，再用 Fcitx5 的 Rime 菜单重新部署。
- **命令行**　完整安装、`--config-only` 和 `--search-only` 在 `~/.local/bin/niriflow` 空缺时创建指向当前仓库的链接，不覆盖同名程序或链接。保留仓库目录。若当前 shell 没有将 `~/.local/bin` 加入 PATH，请在仓库中运行 `./niriflow`。

### 外部资源

系统软件优先由发行版包管理器处理。桌面首次安装、`--config-only` 和 `--check` 会在临时目录准备 Bibata Modern Ice。上游 [2.0.7 发布包](https://github.com/ful1e5/Bibata_Cursor/releases/tag/v2.0.7) 中的主题说明仍标为 2.0.6。安装器按发布包校验值识别版本，保留上游的光标和别名。首次获取需要 curl、Python 3 和网络。恢复备份无需重新下载主题。

```bash
./niriflow deps                       # 查看本机版本及清单中各项的缓存状态
./niriflow deps --upstream            # 查询上游正式版，不执行升级
./niriflow deps --fetch bibata        # 只预下载光标
./niriflow deps --fetch kitty-source xwayland-source
```

下载器按 [资源清单](../compatibility/downloads.json) 选择发行包、源码、补丁和构建工具。文件按 SHA-256 存放在 `$XDG_CACHE_HOME/niriflow/downloads`，默认位于 `~/.cache/niriflow/downloads`。每次使用前重新校验，缓存缺失或损坏时自动重取。失败不会用半成品替换现有文件。缓存包含多个平台的候选项，“未缓存”表示尚未按需下载。无需预先下载全部资源。

设置 `NIRIFLOW_DOWNLOADS_OFFLINE=1` 可以禁止清单下载器联网。缺少合格缓存时会停止并指出资源名。此开关只约束清单文件。系统包、仓库密钥、Git 插件、Cargo 及其他构建依赖仍由各自工具处理，可能需要联网。清理下载缓存不会删除已安装组件，下次使用时会重新下载。

### 媒体快捷键

完整安装会先在当前用户的 PATH 中查找 `playerctl`。已有可执行文件时直接复用，安装器不会将它加入软件包列表。缺少时回车或输入 `y` 安装，输入 `n` 跳过。跳过或仓库缺包时仍保留绑定，缺少该工具期间播放/暂停、停止、上一首和下一首不可用。之后补装 `playerctl` 即可，无需重装桌面。播放器需支持 MPRIS。

要预先选择，可运行 `./install.sh --playerctl install` 或 `./install.sh --playerctl skip`。前者仅在缺少时请求安装，后者不会卸载已有程序。未指定时，非交互完整安装沿用原先的默认安装行为。`--config-only` 和 `--check` 仅提示缺失，不安装软件。单独安装其他模块不询问。

### NiriFlow 搜索

按 **Ctrl + 空格** 打开独立搜索，直接输入关键词即可混搜应用、文件、窗口和 DMS 设置。按 **Super + D** 或 **Super + 空格** 仍打开 DMS，原有 `nf` 前缀可用。Ubuntu 宿主机或输入法也可能占用 Ctrl + 空格，遇到冲突可先用 `niriflow search open` 打开，再点击搜索框齿轮录入新的快捷键。

独立窗口每次打开时读取 DMS 的明暗模式和主题色。「全部、应用、文件、正文、窗口、网页、设置」可以点击或用 Ctrl+1 至 Ctrl+7 选择。右上角有剪贴板、表情和搜索设置。首次升级后若 DMS 缓存了旧版插件清单，重新登录即可载入新组件。

- **剪贴板** 在窗口里按 Ctrl+Shift+V 或输入 `cb 关键词`，只在主动查询时读取当前 DMS 会话的历史，回车复制。普通混搜不显示剪贴板。
- **设置** 输入 `? 壁纸` 或选设置分类，可直接定位 DMS 设置项。
- **表情**　在输入框按 **Ctrl+.**（英文句号）直接打开，也可以点击搜索窗口的笑脸。输入「笑哭」「点赞」等中文关键词，方向键选中后回车或直接点击。面板跟随 DMS 配色，右键或 Ctrl+D 切换收藏，Tab 切换推荐、最近和收藏。最近页可清空记录。最近 36 项与收藏保存在本机 `~/.local/state/niriflow/emoji.json`，不上传查询词。
- **自动输入**　使用 `wtype` 将表情输入原窗口，正常输入不占用剪贴板。窗口焦点改变时取消输入，可手动选择「复制」。无法验证同一窗口内的光标位置。完整安装和 `./niriflow search install` 会安装依赖。仅配置安装请先准备 `wtype`、`wl-clipboard` 和彩色表情字体。已有桌面可以通过 `./niriflow search install` 补齐绑定。若已有自定义快捷键，保留原设置，可从笑脸按钮或 `./niriflow emoji` 打开。
- **应用拼音**　支持已启用的 Pinyin App Search，保留本地 ICU 拼音匹配。不自动安装该可选插件。
- **网页** 支持 `gpt 关键词`、`cl 关键词`、`yt 关键词`。选中后回车才交给浏览器，可在设置里删除短名或更改地址。
- **文件** 优先查询已经运行的 Dux Search 增量索引，在本机再次过滤搜索范围并合并去重。只对选定目录查文件名，不会替你启动服务或改动其索引范围。正文、隐藏项和无服务时的搜索继续使用本地能力。

完整安装会部署插件和独立窗口，安装 PyGObject、GTK 4、gtk4-layer-shell、ICU、Poppler、antiword 等依赖。已有桌面运行 `./install.sh --search-only`，会备份并替换项目自带的 Ctrl + 空格绑定，保留自定义绑定。仅配置安装跳过依赖。项目默认不扫描任何目录。

点击搜索框齿轮或进入 **DMS 设置 → 插件 → NiriFlow 搜索** 添加目录。可选「仅名称」「名称和正文」「排除」。默认包含隐藏文件和隐藏目录名称，可关闭。隐藏项始终不提取正文。配置 `~/.config/niriflow/search.json` 和明文索引 `~/.cache/niriflow/search/` 仅保存在本机，请避开敏感目录。

按 Ctrl + 空格输入 `100人民币转美元` 或 `美元兑人民币` 可查看带日期的[欧洲央行参考汇率](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html)，回车复制结果。首次查询需要联网，金额在本机换算，可在搜索设置关闭汇率查询。也可运行 `niriflow search open 100人民币转美元`。

选中目录按 Tab 补全路径。选中文件后，Ctrl + Enter 打开所在目录，Alt + Enter 查看属性，Ctrl + C 复制文件引用，Ctrl + Shift + C 复制路径。命令需再次按 Enter 确认后台执行，也可按 Ctrl + Enter 在终端运行。可在设置关闭命令功能。

下表为 DMS 限定搜索示例。独立窗口中省略 `nf `，其余前缀也可按需省略。

| 输入 | 用途 |
| --- | --- |
| `nf f 会议`、`nf d 资料` | 找文件和子目录 |
| `nf doc 研究计划` | 搜 PDF、DOCX、DOC 及纯文本文档正文 |
| `nf app wjglq` | 用拼音首字母找文件管理器 |
| `nf win`、`nf win Firefox` | 列出并切换到打开的窗口 |
| `nf =2^8`、`nf 1.5 km to m` | 计算或换算，回车复制 |
| `nf web Niri`、`nf gh NiriFlow` | 选中网页结果后才交给浏览器，可自定义引擎 |

按 Ctrl + 空格打开搜索，点齿轮进入「独立搜索窗口」。预设宽度为小巧（460）、紧凑（默认 560）和原版（710）。也可自定义 400–1000 逻辑像素和 1–10 行结果（默认 5），下次打开生效。

查看 `./niriflow search status` 获取本地索引状态，`./niriflow search refresh` 更新索引。更多选项和格式限制见[搜索插件指南](https://github.com/JinhuaXiao02/niriflow-plugins/tree/main/flowSearch)。

### DMS 截图

| 快捷键 | 操作 |
| --- | --- |
| `Print` | 框选区域，在 DMS 工具栏中标注后保存，按 Esc 取消 |
| `Super + Print` | 直接截取当前屏幕（多屏时为焦点所在屏幕） |
| `Super + Shift + Print` | 直接截取当前聚焦窗口 |

三个快捷键由 [Niri 主配置](../.config/niri/config.kdl) 调用 DMS。截图由 DMS 保存并复制到剪贴板。请勿在 `dms/binds.kdl` 中重复绑定。

### 选择终端

在菜单里选择完整安装或运行 `./install.sh --full` 时，先选终端再安装依赖。回车沿用上次选择。首次安装默认 Kitty，如果机器上只有 Ghostty 则优先沿用它。没有交互终端时使用同一默认值，也可直接传入参数。

| 菜单 | 只安装所选终端及其配置 | 默认终端 |
| --- | --- | --- |
| 1 | `./install.sh --terminal-only --terminal kitty` | Kitty |
| 2 | `./install.sh --terminal-only --terminal ghostty` | Ghostty |
| 3 | `./install.sh --terminal-only --terminal both` | Kitty |
| 4 | `./install.sh --terminal-only --terminal both --default-terminal ghostty` | Ghostty |

上表适用于已经装好本项目的桌面。退出 Niri 和 DMS 后，在 TTY 或其他桌面运行。也可直接运行 `./install.sh --terminal-only` 打开菜单。这个模式会保留其他桌面设置，不操作 Lamco、登录管理器和防火墙。**新装整个桌面时去掉 `--terminal-only`**，例如 `./install.sh --terminal ghostty`。

完整安装和终端安装还可以选择交互 Shell 与提示符。首次交互安装推荐 Fish 和 Starship，已有终端配置或非交互执行时默认保留。可明确指定 `--shell keep|fish|bash|zsh` 和 `--prompt keep|starship`。例如 `./install.sh --terminal both --shell fish --prompt starship`。

选择 Starship 后可选 A 圆角胶囊（默认）、B 渐变色带或 C 极简双行，命令行参数为 `--prompt-style capsule|powerline|line`。三种样式都跟随 DMS 动态取色。已有 Starship 模块时，用 `./niriflow shell --prompt-style capsule` 即可切换，不必重装终端。

已有桌面可直接运行 `./niriflow shell --shell fish --prompt starship`，不用退出图形会话。只改一种终端时加 `--terminal kitty` 或 `--terminal ghostty`。下次新开终端时生效，`./niriflow shell --rollback` 移除启动配置。参见[模块说明和配色机制](../modules/shell/README.md)。

安装器同步 Ctrl + Alt + T、Niri 的 `TERMINAL`、DMS 的 `terminalOverride` 和 `~/.config/xdg-terminals.list`。已有终端不会被卸载，其他候选项保留在列表后面。列表也可能影响同一账户的其他桌面。选择记录在 `~/.local/state/niri-dms/terminal-selection`，不会随 `sync.sh` 公开。仅配置和只读检查也支持 `--terminal`、`--default-terminal`。

### 字体方案

首次完整安装默认使用 Inter、JetBrains Mono、简体中文 Noto Sans CJK SC、Noto Sans Mono CJK SC 和 Symbols Nerd Font。编程连字默认关闭。也可以选择 GNOME、Noto、中文方案或保留现有字体。已有桌面运行 `./niriflow fonts --font-profile modern --ligatures off`。完整参数、依赖和配置范围见[字体模块](../modules/fonts/README.md)。

在 CachyOS 上，若已安装的 Niri 高于当前软件源候选版本，完整安装会保留已安装的版本。重新安装前可用 `pacman -Q niri` 和 `pacman -Sp --print-format '%n %v %r' niri` 对比版本，不必先卸载现有桌面。

### Starship 大图标与动效

启用 Starship 会配置图标字体。首次默认 `--prompt-effects auto`，Kitty 使用短拖尾和命令结束高光，Ghostty 保留大图标。可用 `full` 在 Ghostty 中也开启动画，或用 `off` 仅放大图标。高光受 Kitty 版本和编译器限制，Ghostty 持续重绘可能增加耗电。详见[动效和依赖](../modules/shell/README.md#大图标与动效)。

```bash
./install.sh --terminal both --shell fish --prompt starship --prompt-effects auto
```

已有桌面运行 `./niriflow shell --prompt-effects auto`，重新打开终端即可。此命令不会重启桌面。

### Fastfetch 系统信息

完整安装和终端安装可选择 Fastfetch 的显示时机。已有桌面可以直接运行 `./niriflow fastfetch install`，无需退出图形会话。单独安装会复用已有 Fastfetch，缺少时通过发行版包管理器安装。只读检查和仅配置安装跳过包管理器，需要预先装好 Fastfetch。

新开终端时使用新设置。首次完整安装默认每次显示，启动和手动查询都显示详细版。通过 `--fastfetch always|once|manual|keep` 分别选择每次显示、每次登录首次显示、仅手动显示或保留现状。初次默认隐藏 IP，临时显示本地 IPv4 可用 `./niriflow fastfetch --show-ip`。更多用法见[Fastfetch 模块说明](../modules/fastfetch/README.md)。

### 终端外观

两款终端都使用 Adwaita Mono 12 pt、深蓝灰背景、浅蓝色光标和选区。背景为 85% 不透明，Niri 负责轻微模糊，文字保持清晰。单个窗口保留可拖动的标题栏，第二个标签打开后再显示标签栏。新开窗口生效。

- **Kitty** 加载 [niri-dms.conf](../.config/kitty/niri-dms.conf)。完整安装和单独安装终端会用校验过的 0.51.1 源码，在本机编译 [Wayland 标题栏修正](../modules/terminals/titlebar.patch)，使标题栏与主体同色、同透明度，切换焦点时文字和按钮亮度保持一致。编译需要 C 编译器、Wayland 开发库和网络。兼容的构建会复用。选择 Ghostty 单装时不会执行这一步。
- 如果系统 Kitty 较旧，安装器会在 x86_64 或 ARM64 上额外安装校验过的官方 0.51.1 到 `~/.local/opt/kitty-0.51.1`，由 `~/.local/bin/kitty` 和 `kitten` 启动。请确保 `~/.local/bin` 优先于系统目录。系统软件包保持原样。遇到较新版本或模块校验不符时使用原生标题栏。移除 `kitty.conf` 中的 `geninclude titlebar-local/titlebar.py` 可以停用修正。
- **Ghostty** 使用发行版或已启用软件源的 `ghostty` 包。请确认软件源可用。安装器在 `~/.config/ghostty/config.ghostty` 中引入 [niri-dms.conf](../.config/ghostty/niri-dms.conf)，通过相对路径加载 [标题栏样式](../.config/ghostty/niri-dms.css)。若只有旧版 `config`，继续使用该文件。保留个人 `gtk.css`。
- 个人选项可写在主配置的引入行之后。部署时只备份并更新所选终端的配置。`--config-only` 不安装软件或编译标题栏。恢复配置不会卸载软件、删除用户级 Kitty 程序或移除编译依赖。

## X11 标题栏

当系统提供 xwayland-satellite 0.8.3 时，完整安装会编译用户级标题栏模块，跟随 DMS 的明暗模式和配色。需要 Rust、Clang 和 XCB 开发库。已有桌面可单独运行 `./niriflow xwayland`，回退使用 `./niriflow xwayland --rollback`。下次登录生效。模块不替换系统程序，不改变原生 Wayland 或自行绘制标题栏的应用。详见[使用范围和测试方法](../modules/xwayland/README.md)。

## VMware 虚拟机

完整安装会自动检测 VMware，实体机和其他虚拟化环境会跳过。已安装桌面的客户机可运行 `./install.sh --vmware-only` 单独适配，不覆盖桌面设置。Fedora 45 x86_64、Tools 13.1.10 和 Niri 的组合支持原生剪贴板插件，首次构建需要编译依赖。其他版本使用发行版代理。

[VMware 模块说明](../modules/vmware/README.md)包含检查、撤销、共享文件夹、自动分辨率和 Linux 宿主机可选剪贴板助手。部分原生 Wayland 应用复制后需要在宿主机使用该助手以免粘贴到上一次复制的内容。

## 插件安装与更新

[显示器切换、远程桌面、搜索和更新入口](https://github.com/JinhuaXiao02/niriflow-plugins) 在独立仓库维护。本项目负责安装、桌面布局、服务端依赖及版本选择。[插件锁文件](../.config/dms/plugins.lock.json) 指定四个插件共用的提交。首次安装、`--config-only` 和 `--check` 在本机没有所需版本时会通过 Git 从 GitHub 下载。

完整安装和仅配置安装都会部署四个插件。需要单独同步插件时，等 DMS 中的安装或更新操作结束，再在主项目目录运行：

```bash
./install.sh --plugins-only
```

安装器先在临时目录校验插件，再备份并更新共享 Git 工作区、插件链接、来源记录和锁文件。工作区有未提交的改动时会停止。其他插件、个人设置、显示器布局和远程桌面服务状态保持不变。若 DMS 没有显示变更，可重新加载插件。

- 四个插件通过相对链接指向 `~/.config/dms/plugins/.repos/` 中同一个工作区。更新其中一个会同时更新这份工作区。DMS 注册表可能仍显示原作者信息，实际来源可在 `~/.config/dms/plugins.lock.json` 与 Git 的 origin 中核对。
- DMS 界面对未列入注册表的插件可能跳过更新检查。可分别运行 `dms plugins update --check displayOutput` 和 `dms plugins update --check remoteDesktop`，只检查版本。
- 同步以当前项目的锁文件为准。如果你在 DMS 中安装了更新版本，同步后可能回到较早版本。
- 插件备份可通过 `./restore.sh --list` 查看。退出桌面后运行 `./restore.sh 备份名` 恢复，不会回滚其他桌面设置。

## 图形登录

完整安装会在桌面配置通过验证并部署后检查 systemd 登录管理器。检测到已有的 display-manager 服务、GDM、SDDM、LightDM、greetd、Ly 等常见服务或现有 greetd 配置时，保留原有设置，包括已禁用或屏蔽的服务。无法查询 systemd 时停止该步骤。

没有登录管理器时，脚本安装 [DMS Greeter](https://duxlabs.dev/docs/dms-greeter/installation) 和 greetd，启用开机图形登录，保留当前终端。Fedora、Ubuntu 和 Debian 使用 dux-greeter 包。Arch 系优先使用现有仓库，缺包时使用固定版本的 AUR dux-greeter-bin 2.2.2 构建文件。重启后选择用户名和 Niri 会话，输入系统密码。脚本不开启自动登录，不同步个人主题，也不修改家目录访问权限。

`--config-only`、`--check`、配置恢复和日常升级不会配置登录管理器。桌面配置备份不包含系统级登录设置。在 Fedora 的本地 kmscon 终端仍可使用 `kmscon-launch-gui niri-session` 手动启动桌面。

## 安装时会改动哪些文件

- 模板已移除原机专属的显卡脚本、服务片段及显示器快照。安装器用当前用户的家目录启动脚本，由 niri 选择渲染设备。新设备没有既有布局时自动识别屏幕，已有的输出布局会保留。
- 安装器会替换 niri 主配置和 dms 子目录、DMS 主设置、显示器插件、远程桌面插件、光标主题及配套启动脚本。它合并插件注册信息和会话偏好，保留目标机其他插件、壁纸和显示器设置。原壁纸图片、搜索历史、剪贴板、认证数据、笔记和另一套桌面主题均未打包。
- DMS 优先使用系统已有的用户服务，附加 `90-niri-only.conf` 限定在有 NIRI_SOCKET 时启动。没有服务时直接运行 `dms run`。如果需要在其他桌面使用同一 DMS 服务，请先检查该限制。
- [Display Output](https://github.com/xyzsteven/dms-displayoutput) 的修改版在 [niriflow-plugins/displayOutput](https://github.com/JinhuaXiao02/niriflow-plugins/tree/main/displayOutput) 维护，保留原作者和 MIT 许可证。[Bibata Modern Ice](https://github.com/ful1e5/Bibata_Cursor) 在准备配置时下载，随主题安装[原许可证](Bibata-LICENSE.txt)。
