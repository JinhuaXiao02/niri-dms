# NiriFlow

[English](README.md) · 简体中文

安装菜单跟随系统语言，Linux TTY 自动使用英文。可用 `./install.sh --lang zh` 或 `--lang en` 临时切换。四个插件的界面跟随 DMS，列表名称使用英文。
基于 [Niri](https://github.com/niri-wm/niri) 与 [Dux Modular Shell](https://github.com/duxlabs-dev/dux-shell) 的 Linux 桌面配置、安装与维护工具。提供中文桌面布局、终端外观、显示器切换、远程桌面和 VMware 客户机适配。

**独立社区项目。** 名称用于标明兼容对象，与上游官方及 [ivemake/niriflow](https://github.com/ivemake/niriflow) 无隶属关系。原创部分使用 [GPL-3.0-or-later](LICENSE)。请阅读[第三方来源及许可范围](NOTICE.md)，特别是 Lamco 的独立使用条件。

## 初次安装

用普通账户退出 Niri 和 DMS，在其他桌面或 TTY 中执行。完整安装会添加发行版软件源、安装依赖、在本机编译部分组件、备份并替换受管配置。已有登录管理器会保留。首次安装的 RDP 默认关闭，防火墙默认维持原规则。

```bash
git clone --depth 1 https://github.com/JinhuaXiao02/niriflow.git
cd niriflow
./install.sh
```

**安装与维护**　首次运行选 **1 推荐安装** 或 **2 自定义安装**。已有安装选 **1 检查更新与修复**，中断后同一位置会显示「继续安装」。只检查可运行 `./install.sh --integrity`。自动化完整安装仍用 `./install.sh --full`。[安装、修复与回退指南](docs/manage.zh-CN.md)

远程桌面默认保留官方 Niri，支持断开后自动锁屏、按客户端切换鼠标和 **Ctrl+Alt+Esc** 只断开当前连接。可在菜单中选装 Niri 26.12 防窥补丁，支持远程时本机关屏、暂停键鼠及切屏后恢复采集。已有安装与回退步骤见[远程桌面指南](docs/rdp.md)。

浅克隆可避免下载历史版本中的光标文件。首次部署会按需获取并校验 [Bibata 等外部资源](docs/install.md#外部资源)。

从菜单选择 Kitty、Ghostty 或两者都装。已准备依赖时可以使用 `./install.sh --config-only`。已有桌面可单独用 `./niriflow terminal` 切换默认终端。普通更新不需要重装。支持范围和影响见[安装指南](docs/install.md)。

首次登录可用 **Ctrl+Shift+空格** 切换新配置的 Rime 和英文键盘，**Ctrl+空格** 打开 NiriFlow 搜索。新装候选框默认横排、每页 7 项，颜色跟随 DMS。已有输入法配置会保留。VMware 用户请先开启 3D 图形加速。详见[首次登录](docs/install.md#首次登录)。

按 **Ctrl+.**（英文句号）直接打开表情面板，中文搜索后按回车输入，右键收藏。**Ctrl+空格** 打开搜索，在窗口内用 **Ctrl+1 至 7** 切换分类、**Ctrl+Shift+V** 查剪贴板。文件名搜索可复用已有的 Dux Search 服务。详见[搜索指南](docs/install.md#niriflow-搜索)。

## 设置中更新

打开 **DMS 设置 → 插件 → NiriFlow Update**。页面自动检查项目 main，点「更新 NiriFlow」同步有变化的项目、插件和已安装的远程模块。系统更新独立确认，Arch 系会升级整个系统。首次从旧版启用、备份和回退见[维护说明](docs/maintenance.md)。

## 日常命令

| 命令 | 功能 |
| --- | --- |
| `./niriflow deps` | 查看本机组件和下载缓存。加 `--upstream` 对比上游正式版，`--fetch bibata` 预下载光标 |
| `./niriflow emoji` | 打开表情面板，支持中文搜索、最近使用与收藏 |
| `./niriflow search install` | [安装跟随 DMS 主题的独立搜索与插件](docs/install.md#niriflow-搜索)，默认不索引任何目录 |
| `./niriflow shell` | [选择 Fish、Bash 或 Zsh 和 Starship 动态提示符](modules/shell/README.md)，仅影响新开的 Kitty 或 Ghostty |
| `./niriflow fcitx5` | [补齐 Fcitx5 候选框外观和 Rime 配置](modules/fcitx5/README.md)，保留已有设置 |
| `./niriflow fonts` | [选择桌面、简中、终端及图标字体](modules/fonts/README.md)，默认 Inter + JetBrains Mono |
| `./niriflow fastfetch install` | [配置 Fastfetch 欢迎信息](modules/fastfetch/README.md)，跟随 DMS 取色，默认隐藏 IP |
| `./niriflow shell --prompt-style capsule` | 切换到默认圆角胶囊，也可选 `powerline` 渐变色带或 `line` 极简双行 |
| `./niriflow shell --prompt-effects auto` | 启用 [Starship 大图标与动效](modules/shell/README.md#大图标与动效)。可用 `full` 同时开启 Ghostty 动画，`off` 只放大图标 |
| `./niriflow appearance install` | [单独部署全局外观同步](modules/appearance/README.md)，同步 DMS 深浅色和鼠标指针 |
| `./niriflow xwayland` | [安装跟随 DMS 配色的 X11 标题栏](modules/xwayland/README.md)，加 `--rollback` 回退 |
| `./niriflow doctor` | 检查当前桌面、插件与版本矩阵 |
| `./niriflow update --candidates` | 预检系统软件源候选版本，不安装 |
| `./niriflow update` | 备份配置，检查候选组合，运行包管理器并复检。Arch 系执行完整系统升级 |
| `./niriflow upgrade` | 仅快进项目代码到最新稳定版本标签，不重装桌面 |
| `./install.sh --plugins-only` | [同步主项目锁定的插件](docs/install.md#插件安装与更新)，保留个人设置 |
| `./niriflow restore --list` | 列出配置备份 |
| `./niriflow sync` | 在本地预览可公开的配置差异 |

保留 `install.sh`、`update.sh`、`restore.sh`、`sync.sh`。默认使用 stable 通道，未验证组合先在虚拟机通过 experimental 通道试用。配置备份无法降级系统包。

[兼容性和升级](docs/compatibility.md) · [维护与回退](docs/maintenance.md) · [远程桌面](docs/rdp.md) · [VMware](modules/vmware/README.md) · [插件](https://github.com/JinhuaXiao02/niriflow-plugins) · [更新记录](CHANGELOG.zh-CN.md) · [参与贡献](CONTRIBUTING.md) · [安全反馈](SECURITY.md)
