# NiriFlow 来源与许可范围

NiriFlow 是 JinhuaXiao02 维护的第三方桌面集成，提供配置、安装、维护工具和兼容性修正。Niri、DMS、终端、远程桌面服务、虚拟化工具及光标由各自项目维护。名称与商标仅用于说明兼容对象。我们与上游及 [ivemake/niriflow](https://github.com/ivemake/niriflow) 没有隶属关系，也不代表它们提供支持或担保。

Copyright © 2026 NiriFlow contributors. 本仓库中有权独立授权的原创代码采用 [GNU GPL 第 3 版或任何后续版本](LICENSE)（SPDX: GPL-3.0-or-later）。在适用法律允许的范围内，软件按现状提供，无适销性或特定用途保证。分发受 GPL 覆盖的修改版时，请保留许可、版权及修改说明，并按许可要求提供对应源码。此授权不会改变第三方材料的许可。

| 组件 | NiriFlow 使用的内容与来源 |
| --- | --- |
| [Niri](https://github.com/niri-wm/niri) | [主配置](.config/niri/config.kdl) 基于上游默认示例及本机配置调整。精简了示例和注释，改动包括 DMS 启动、快捷键、窗口与模糊规则。参见[上游许可](https://github.com/niri-wm/niri/blob/main/LICENSE)。 |
| [Dux Modular Shell](https://github.com/duxlabs-dev/dux-shell) | DMS 的设置格式、生成的 KDL 片段、主题和插件接口来自上游。附 [MIT 许可及版权](docs/DMS-LICENSE.txt)。默认布局及集成调整由本项目维护。 |
| [Bibata Modern Ice 2.0.7](https://github.com/ful1e5/Bibata_Cursor/releases/tag/v2.0.7) | 安装器按需下载上游光标并附上[原 GPL-3.0 许可](docs/Bibata-LICENSE.txt)。参见该版本的[源文件与构建说明](https://github.com/ful1e5/Bibata_Cursor/tree/v2.0.7)和[对应源码归档](https://github.com/ful1e5/Bibata_Cursor/archive/refs/tags/v2.0.7.tar.gz)。 |
| [xwayland-satellite 0.8.3](https://github.com/Supreeeme/xwayland-satellite/tree/b83eab900644e4c7c77982ce3d44cb490f0c5e1d) | [X11 标题栏模块](modules/xwayland/README.md) 修改上游事件循环与窗口装饰。上游补丁及主题模块采用 [MPL-2.0](modules/xwayland/LICENSE)。 |
| [Kitty 0.51.1](https://github.com/kovidgoyal/kitty/tree/v0.51.1) | [Wayland 标题栏补丁](modules/terminals/titlebar.patch) 基于 [Kovid Goyal 的窗口装饰源码](https://github.com/kovidgoyal/kitty/blob/v0.51.1/glfw/wl_client_side_decorations.c)（Copyright © 2021 Kovid Goyal，GPL3），调整透明度及焦点配色。安装时下载并校验上游源码，在本机编译。 |
| [Ghostty](https://github.com/ghostty-org/ghostty) | 通过发行版安装，仓库提供终端配置和 GTK 样式。上游按 MIT 发布。 |
| [Meslo Nerd Font](https://github.com/ryanoasis/nerd-fonts/releases/tag/v3.5.1) | 按需下载 Nerd Fonts 发布的 Meslo 字体，安装时保留随包的 LICENSE.txt。参见[上游许可说明](https://github.com/ryanoasis/nerd-fonts/blob/v3.5.1/LICENSE)。 |
| [Symbols Nerd Font](https://github.com/ryanoasis/nerd-fonts/tree/v3.5.1/patched-fonts/NerdFontsSymbolsOnly) | 按需安装普通宽度的独立图标字体。Kitty 的 Fastfetch 子集在本机提取、缩放并改名为 NiriFlow Fetch，保留[上游许可](modules/fonts/Symbols-LICENSE.txt)。 |
| [Sarasa Gothic](https://github.com/be5invis/Sarasa-Gothic/releases/tag/v1.0.44) | 中文方案按需使用 Sarasa Mono SC，保留[上游许可](modules/fonts/Sarasa-LICENSE.txt)。其他桌面及正文字体通过系统软件包提供。 |
| [Slang](https://github.com/shader-slang/slang) | Kitty 的可选着色器编译工具，由 Kitty 或系统软件包提供。仓库仅包含 NiriFlow 的动效源码及配置。 |
| [Fastfetch](https://github.com/fastfetch-cli/fastfetch) | 系统信息检测及发行版标志由系统安装的 Fastfetch 提供。NiriFlow 提供启动选项、布局与配色配置。 |
| [Starship](https://github.com/starship/starship) | 可选的跨 Shell 提示符，使用已有程序或按需获取上游发布包，遵循[上游 ISC 许可](https://github.com/starship/starship/blob/v1.28.1/LICENSE)。Fish、Bash 和 Zsh 从系统软件源获取。本仓库提供启动配置和 DMS 配色适配。 |
| [NiriFlow Plugins](https://github.com/JinhuaXiao02/niriflow-plugins) | 独立仓库。显示器插件来自 [xyzsteven/dms-displayoutput](https://github.com/xyzsteven/dms-displayoutput)，沿用 MIT 及原有署名。详见[插件来源](https://github.com/JinhuaXiao02/niriflow-plugins/blob/main/NOTICE.md)。 |
| [open-vm-tools](https://github.com/vmware/open-vm-tools) | VMware 模块从上游及 [ovt-wayland](https://github.com/goproslowyo/ovt-wayland/tree/4bdc2007879b28d5bbde67ab4e5f861cd32d5beb) 获取构建输入。各文件按各自条款处理。此仓库未收录插件二进制，未对第三方补丁作重新授权。 |

## Lamco 单独适用的条款

Lamco Development LLC 的 [Lamco RDP Server 1.4.6](https://github.com/lamco-admin/lamco-rdp-server/releases/tag/v1.4.6) 使用 [Business Source License 1.1 及附加条款](https://github.com/lamco-admin/lamco-rdp-server/blob/v1.4.6/LICENSE)。项目提供安装和本地构建工具，不分发修改后的服务端。构建产物沿用相应上游条款，不因安装脚本的 GPL 授权而改用 GPL。

生产使用前请逐项核对上游关于竞争用途、实例数量、组织和用途等条件。虚拟机与实体机可分别计为不同实例。自行编译的修改版不能仅凭名称认定为发行方指定的 Community Edition。不确定时请向上游确认授权。可使用 `./install.sh --config-only` 只部署配置而跳过所有软件包安装。

- 可选 Niri 防窥补丁基于 [Niri v26.12](https://github.com/niri-wm/niri/tree/v26.12) 和上游锁定的 [Smithay](https://github.com/Smithay/smithay/tree/907cdaa774f9d7d62a2767a4de98bd4c6780df12)。构建脚本和修改见 `modules/rdp/dpms/`。Niri 的 GPL 许可随生成的程序安装在用户目录，其他依赖沿用各自许可。此功能由 NiriFlow 维护。
- [Biri](https://github.com/barrulus/biri) 是独立的 Niri 分支。维护现有 Biri 安装时，安装器从上游获取校验过的包，提取程序和随包 LICENSE 到用户目录。对应上游代码见 [5812d9e](https://github.com/barrulus/biri/tree/5812d9e4550160db5f4464442b02442b7afc2491)。本仓库不分发合成器或 Lamco 服务端二进制文件。
