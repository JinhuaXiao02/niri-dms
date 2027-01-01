# NiriFlow 输入法

完整安装和 `./install.sh --config-only` 会自动应用本模块。已有 NiriFlow 桌面可以运行以下命令，随后注销并重新登录。

```bash
./niriflow fcitx5
```

它等同于 `./install.sh --fcitx5-only`，只配置已安装的 Fcitx5 组件，不安装软件包，也不切换当前桌面的主题。若检测到旧版 NiriFlow 的标准 Fcitx5 启动行，模块会仅升级该行并用 Niri 验证。自行管理启动方式时，请参考 [Niri 配置](../../.config/niri/config.kdl) 的 `fcitx5-fallback` 行。

## 候选框与配色

- Classic UI 横排显示，候选词使用 Noto Sans CJK SC 11，菜单和托盘使用同字体 10 号。保留分数缩放。亮暗模式都选择 `dms`，关闭额外的系统强调色覆盖。
- 新装桌面默认使用 DMS 动态主题。圆角、选中项、边框和间距由 DMS 自带的 Matugen 模板生成。切换壁纸或明暗模式时，DMS 更新 `~/.local/share/fcitx5/themes/dms/`。本模块不写入该目录，也不需要额外的后台服务。
- 首次生成前，Niri 只给 Fcitx5 增加低优先级的主题查找目录，通过链接使用系统原生主题。生成完成后用户目录中的 DMS 主题自动优先。若没有变化，请确认已安装 Matugen，在 DMS 中选择动态取色并启用 Fcitx5 模板。安装器保留用户已关闭的模板开关。
- 安装器保留已有的 `~/.config/fcitx5/conf/classicui.conf`。要手动迁移个人主题，可在 Fcitx5 的经典用户界面设置中将亮色和暗色主题都选为 DMS，或对照 [classicui.conf](classicui.conf) 调整。

## 输入与回退

Rime 新配置每页显示 7 个候选词。新建输入法组时使用 Ctrl+Shift+空格切换中英文，Ctrl+空格留给搜索。雾凇拼音和两种朙月拼音会补齐小键盘回车提交原始英文的规则。已有输入法组、快捷键、Rime 自定义文件及符号链接均予以保留，因此个人设置的候选数量可能不同。用户词库不会进入仓库或部署清单。

运行 `./niriflow restore --list` 查看备份，退出桌面后用 `./niriflow restore 备份名` 回退该次部署。DMS 自己生成的配色文件会保留。
