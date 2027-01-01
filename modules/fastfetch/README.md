# NiriFlow Fastfetch

Kitty 和 Ghostty 中的新终端可在第一个提示符前显示系统信息。默认每次新开终端显示详细版，手动运行 `fastfetch` 同样显示详细版。信息按系统、桌面、硬件和资源用量分组，缺失的设备不会显示。虚拟机通常没有电池，双显卡和多显示器会增加行数。窗口变窄时自动换用小标志或隐藏标志，详细版保留各组，可能需要滚动查看。

## 安装和选择

```bash
./niriflow fastfetch install
./niriflow fastfetch install --fastfetch always --fastfetch-ip hide
./install.sh --terminal both --shell fish --prompt starship --fastfetch always
```

| 选项 | 效果 |
| --- | --- |
| `always` | 每次打开受管终端都显示 |
| `once` | 同一图形会话首次显示，Kitty 和 Ghostty 共用一次记录 |
| `manual` | 关闭自动显示，保留手动查询 |
| `keep` | 不修改 Fastfetch 配置 |

首次完整安装默认每次显示。检测到已有 Niri 或 Fastfetch 配置时，完整安装默认保留现状。单独安装可加 `--terminal kitty` 或 `--terminal ghostty` 限定入口，受管终端共享显示选项。使用系统软件源的 Fastfetch，已安装会直接复用。更换字体后重新运行单独安装命令以重新识别图标。

## 查看信息

- `fastfetch` 或 `niriflow fastfetch` 显示详细版。
- `fastfetch --layout brief` 查看简洁版，`fastfetch --layout compact` 进一步缩减宽度。
- `niriflow fastfetch --config` 预览动态生成的 JSON，不查询硬件。
- `niriflow fastfetch --show-ip` 只在本次查询中显示局域网 IPv4。持久设置用 `--fastfetch-ip show` 或 `--fastfetch-ip hide` 配合安装选项。默认隐藏 IP，标题仍会显示账户和主机名。

启动和手动查询时重新读取 DMS 主色与取色文件。无 DMS 时使用蓝灰色。图标优先使用 Nerd Font，其次为 Font Awesome，均不可用时采用文字标签。系统标志由 Fastfetch 根据发行版选择。

Kitty 与 Ghostty 的图标渲染方式不同。针对默认的 12 pt JetBrains Mono，字体模块会为 Kitty 的 Fastfetch 标签单独调整大小。原有 Starship、Ghostty、重定向输出和 `--config` 仍使用原码位。已有安装可以先运行 `./niriflow fonts`，再运行 `./niriflow fastfetch install` 选择显示方式，重新打开 Kitty 生效。

模块文件保存在 `~/.local/lib/niriflow/fastfetch`，通过受管终端的 Shell 启动参数加载，不修改登录 Shell、个人启动文件或 `~/.config/fastfetch`。Fish 会替换当前终端的欢迎函数，避免 CachyOS 默认重复显示。使用原生命令选项或在其他 Shell 中直接调用系统 Fastfetch 时遵循其原有配置，可能显示 IP。会话首次显示依赖 XDG 运行目录。没有可用的运行目录时按每次显示处理。

仅需停用欢迎信息可选 `manual`。如需恢复完整安装前的终端配置，运行 `./niriflow restore --list` 找到备份，在图形桌面退出后用 `./niriflow restore 备份名` 恢复。
