# 终端 Shell 和 Starship

在项目根目录运行 `./niriflow shell` 打开菜单。命令等同于 `./install.sh --shell-only`，默认针对已安装的 Kitty 和 Ghostty。完整安装、`--terminal-only`、`--check` 和 `--config-only` 也接受同样的 Shell 与提示符参数。后两种模式要求选中的 Shell 已安装。

```bash
./niriflow shell --shell fish --prompt starship
./niriflow shell --terminal kitty --shell bash --prompt keep
./niriflow shell --terminal ghostty --shell zsh --prompt starship
./niriflow shell --rollback
```

- 首次交互安装在未检测到 Niri、终端和已有提示符等配置时推荐 Fish + Starship。已有桌面或无人值守安装默认保留。未选择 Starship 时不下载它。
- 同时保留 Shell 和提示符会跳过模块。指定 Shell 并选 `--prompt keep` 时使用该 Shell 自己的提示符。仅开启 Starship 时沿用已知的终端 Shell 或账户登录 Shell。若终端指定了复杂命令，请明确选择 Shell。
- 模块管理终端配置中带标记的启动段和 `~/.local/lib/niriflow/shell`，优先复用[字体模块](../fonts/README.md)的图标字体。不会执行 chsh，也不会写入用户的 Fish 配置、.bashrc、.zshrc、SSH 配置或全局 starship.toml。Fish 读完个人配置后执行初始化，Bash 和 Zsh 通过模块入口读取原有启动文件。自定义 ZDOTDIR 或已有提示符框架请先检查兼容性。
- `--rollback` 只移除选定终端中的启动段，保留软件和运行文件供已打开的终端使用。需要恢复整个配置快照时，退出图形桌面后运行 `./niriflow restore --list` 和 `./niriflow restore 备份名`。

## 切换 Starship 样式

安装时选 Starship 后可输入 A、B 或 C。首次回车默认 A，之后回车沿用上一次的选择。无人值守安装可显式指定，例如 `./install.sh --shell fish --prompt starship --prompt-style powerline`。

| 样式 | 特点 | 切换命令 |
| --- | --- | --- |
| A 圆角胶囊（默认） | 分开显示目录、Git 和开发环境，右侧显示时间 | `niriflow shell --prompt-style capsule` |
| B 渐变色带 | Powerline 连续色块，双箭头与时钟 | `niriflow shell --prompt-style powerline` |
| C 极简双行 | 细线连接两行，保留状态，隐藏时钟 | `niriflow shell --prompt-style line` |

![Kitty 中三种 Starship 提示符的实际效果](preview.png)

图中使用相同的示例仓库和 DMS 配色。发行版图标和颜色随本机环境变化。

已安装 NiriFlow Starship 时，单独切换样式只备份和更新模板与配色脚本，按回车刷新提示符。两个终端共用样式，已有配置中的 Shell 和启动参数保持不变。尚未安装时，样式参数会启用 Starship，不能与 `--prompt keep` 同用。若终端位于项目根目录，也可用 `./niriflow` 执行。

Git 分支后面的 `~1` 表示有一项尚未暂存的修改，`+1` 表示一项已暂存的修改。图标和圆角需要 Nerd Font，缺少时自动换用文字和简单分隔符。在较窄的分屏里，包含长路径和多个开发环境的提示符可能换行，可选择 C。

## 大图标与动效

交互安装时选择 Starship 即可选择动效。首次默认 `auto`，后续安装沿用记录。Kitty 和 Ghostty 共用一份样式与动效选择。已有终端用下表命令更新，重新打开终端生效。单独指定 `--prompt-effects` 会启用 Starship，保留已识别的 Shell。

| 命令 | Kitty | Ghostty |
| --- | --- | --- |
| `niriflow shell --prompt-effects auto` | 大图标、短拖尾和命令完成高光 | 大图标 |
| `niriflow shell --prompt-effects full` | 同上 | 大图标、短拖尾和提示符高光 |
| `niriflow shell --prompt-effects off` | 只放大图标 | 只放大图标 |

- 两个终端共用 Starship 和 Fastfetch 图标映射，默认使用普通宽度的 Symbols Nerd Font。单独安装 Shell 且未设置字体方案时沿用 MesloLGS Nerd Font。保留正文大小、原有配色和 Powerline 分隔符。Ghostty 将图标高度上限提高 18%。这些码位在其他程序里也会使用相同的字体。
- Kitty 光标至少移动两格才触发拖尾。命令结束时，高光扫过提示符，约 260 毫秒后停止。高光要求启用 Shell 集成、Kitty 0.51.1 和 Slang 编译器。支持 Kitty 自带的编译器、系统 `slangc` 和已有的 NiriFlow 私有编译器。Arch 系缺少编译器时按需安装 `shader-slang`。版本不匹配或找不到编译器时仅保留图标和拖尾。
- Ghostty 在聚焦窗口持续重绘，按光标位置判断提示符出现的时机，可能增加耗电。默认关闭。如只想试一个新窗口，在 `auto` 模式下运行 `ghostty --gtk-single-instance=false --config-file="$HOME/.local/lib/niriflow/shell/effects/nf-effects.conf"`。
- 安装器复用现有 MesloLGS Nerd Font。缺少时按下载清单校验 Meslo 压缩包，仅将普通字重和许可安装到 `~/.local/share/fonts/niriflow-meslo`。离线可提前执行 `niriflow deps --fetch meslo`。离线缺少缓存时保留已有字体，无 Nerd Font 则使用文字标签。

## 配色与更新

双行提示符按目录内容显示 Git、Python、虚拟环境、Node.js、Rust 等信息。命令超过两秒显示耗时。检测到兼容 Nerd Font 时使用图标，其他环境使用文字。

在下一次绘制提示符时检查 DMS 配色、会话及设置文件的时间戳。文件有变化时，优先使用 NiriFlow 搜索插件提供的 DMS 主色及模式，搭配本机 DMS 取色文件。没有插件时使用本地文件，缺少有效颜色时使用默认蓝灰配色。项目终端的背景保持深色，过暗的提示符颜色会自动提亮。生成的 TOML 位于 `~/.cache/niriflow/shell/starship.toml`，可删除以重新生成。无需常驻进程。

复用 PATH 中已有的 Starship。缺少时，从项目统一的下载清单按架构获取上游 Linux 发布包（x86_64、aarch64），验证 SHA-256 后解压在模块私有目录。可用 `./niriflow deps --fetch starship-x86_64` 预下载。系统包随发行版更新。私有版本随项目锁定，更新项目代码后用原参数重新运行 `./niriflow shell` 即可同步。
