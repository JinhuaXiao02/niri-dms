# NiriFlow 字体

首次完整安装默认选用现代开发方案。使用普通账户在项目根目录运行 `./niriflow fonts` 可以单独切换。现有个人字号会保留，项目的终端基准字号为 12 pt。选择方案后建议重新登录，以便新会话读取桌面、终端及字体缓存。

| 选项 | 桌面和标题 | 终端正文 | 终端中文 |
| --- | --- | --- | --- |
| `modern`（默认） | Inter | JetBrains Mono | Noto Sans Mono CJK SC |
| `gnome` | Adwaita Sans | Adwaita Mono | Noto Sans Mono CJK SC |
| `noto` | Noto Sans | Noto Sans Mono | Noto Sans Mono CJK SC |
| `cjk` | Noto Sans CJK SC | Sarasa Mono SC | Sarasa Mono SC |
| `keep` | 保留现有选择 | 保留现有选择 | 保留现有选择 |

```bash
./niriflow fonts --font-profile modern --ligatures off
./install.sh --terminal both --shell fish --prompt starship --fastfetch always --font-profile modern
```

- 第一条只切换字体，使用 `--terminal kitty` 或 `--terminal ghostty` 可限定终端入口。桌面及 Fontconfig 仍为用户级设置。第二条是完整安装，请在退出 Niri 的 TTY 中运行。
- 默认关闭编程连字，`--ligatures on` 允许字体原有的连字功能。后续安装沿用上次选择。选择 `keep` 不撤销旧配置，恢复旧配置请使用安装前的备份。
- 系统软件包提供 Inter、JetBrains Mono、Adwaita、Noto 和 Emoji 等依赖。Arch 系可以从软件源安装 Symbols 与 Sarasa，其他系统缺少时使用校验过的下载缓存。运行 `./niriflow deps --fetch symbols` 预取独立图标字体，中文方案还可预取 `sarasa`，需要 7z。仅配置安装不调用包管理器，若缺少系统字体将提示并使用本机回退。
- 未安装独立图标字体且离线缺少缓存时，优先尝试已有 MesloLGS Nerd Font 或 JetBrainsMono Nerd Font。没有可用图标字体时沿用原有降级机制。新装字体后重新运行模块以更新映射。

## 配置和回退

桌面和标题通过 DMS 的 fontFamily、displayFontFamily 设置，等宽文字由 monoFontFamily 控制。GTK 3/4 使用 settings.ini。在当前用户的 D-Bus 和 dconf 可用时，安装器还会备份并更新桌面界面及等宽字体两个键。Qt 使用 NiriFlow 的 GTK 平台主题、Fontconfig 和 KDE 的 kdeglobals。应用自带的字体设置仍然可能覆盖桌面设置。

Fontconfig 用户规则优先匹配简中字体和 Noto Color Emoji。Kitty 与 Ghostty 额外映射汉字以及 Fastfetch、Starship 使用的图标码位，排除 Powerline 分隔符。这样即使安装了 FantasqueSansM Nerd Font Mono 和 Nimbus Mono PS，Memory 也不会因 U+EFC5 被错误匹配而显示成竖线。这些字符在其他终端程序中也会使用同样的图标字体。

Kitty 中的 NiriFlow Fastfetch 另用一小份本机生成的图标字体。安装字体方案时通过 FontTools 从 Symbols Nerd Font 提取需要的字形，在两个字符格内按比例放大，保留原始图标的宽高比。生成结果和许可保存在 `~/.local/share/fonts/niriflow/kitty-fetch`。只安装 Ghostty 时不需要 FontTools。仅配置安装若缺少 FontTools 或 Symbols Nerd Font，会继续使用原有图标。

配置保存到 `~/.config/niriflow/fonts` 和 `~/.config/fontconfig/conf.d/50-niriflow.conf`。按需下载的字体安装在 `~/.local/share/fonts/niriflow`。不删除系统字体，不清空其他 Fontconfig 规则。运行 `./niriflow restore --list` 找到备份，在原用户的 TTY 会话中运行 `./niriflow restore 备份名` 恢复配置及受管字体文件。系统软件包不随配置回退卸载。
