# 维护指南

更新前请查阅[版本兼容与升级](compatibility.md)，确认适合当前设备的更新通道。

## 日常维护

以下命令在仓库目录内以普通用户运行，使用默认的 `~/.config` 和 `~/.local/state` 路径。更新脚本不会把仓库快照覆盖到家目录。建议先保存工作，在其他桌面或 TTY 中升级。

| 目的 | 命令 | 行为 |
| --- | --- | --- |
| 单独部署插件 | `./install.sh --plugins-only` | 备份并部署主项目指定的三个插件版本 |
| 预览升级 | `./update.sh --dry-run` | 只显示本机将使用的包管理器命令 |
| 检查本机 | `./update.sh --check` | 检查正在使用的配置、版本和锁定的插件 |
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
- 本机检查使用 `niri validate`，解析 DMS 配置、插件清单和入口，检查最低版本以及远程桌面和搜索辅助程序的语法。安装 Qt 6 的 `qmlformat` 后还会检查 QML 语法。使用 `--check --require-qml` 要求该检查必须执行。`./install.sh --check` 则在临时目录检查即将部署的仓库配置。

### 公开同步边界

`sync.sh` 只同步 niri 主配置和指定的 DMS KDL 片段、DMS 外观、布局、输入偏好，以及显示器切换和远程桌面插件的部分开关。仪表盘只同步卡片标识和位置尺寸，不导出插件自定义选项。同步调色板时，仅接受仓库已有颜色字段的十六进制色值及深浅模式。Dock 同步保留仓库默认固定项，不导出个人固定的应用和文件夹。它跳过输出布局、显卡路径、壁纸、会话、剪贴板、认证文件、第三方插件数据和插件代码。具体字段见 [core/sync.py](../core/sync.py)。DMS 恢复默认值后省略的偏好字段也可能从仓库中移除。

推送需要干净的 main 分支、与 origin/main 一致的提交，以及仓库写权限。匿名克隆可以预览，推送需要 Git 身份和 GitHub 授权。脚本拒绝部分可疑值和越界路径，但无法识别所有隐私内容。请特别核对自定义快捷键里的命令、应用名和文本。推送失败时检查 `git status` 和 `git log -1`，不会强制改写远端。

### 备份与恢复

备份位于 `~/.local/state/niriflow/backups/`，可能包含本机私有数据，请勿上传。安装前备份即将替换的项目，更新和手动备份还包含显示器布局及原机显卡选择脚本和服务片段。具体路径见 [core/backup.py](../core/backup.py) 的 TARGETS 和 UPDATE_TARGETS。未纳入管理的个人文件、第三方插件和软件包不在备份内。

恢复前退出 niri 和 DMS，核对备份名称。首次安装前的备份可能为空，恢复时会移除当时不存在的受管文件。恢复会创建一份新的「恢复前」备份，因此再次运行 `./restore.sh --latest` 可以撤销刚才的恢复。新格式校验文件内容与符号链接，旧格式只能检查清单。**恢复只影响配置，不能降级系统软件包。** 仍支持 `./install.sh --restore 备份完整路径`。

## 自动兼容性检查

[GitHub Actions](https://github.com/JinhuaXiao02/niriflow/actions/workflows/desktop.yml) 在推送到 main、提交拉取请求、手动触发及每周一北京时间 09:17 的计划任务中运行。检查 DMS 稳定版中插件依赖的接口名称，并使用 niri 最新稳定版的 niri-config 解析仓库主配置。在临时 Arch 容器里用软件源当前版本验证安装、恢复、实际部署的 niri 配置和 QML 语法。软件源版本滞后时会标注差异，实际测试版本以运行日志为准。流程只读，不会升级个人电脑。静态检查无法覆盖实际图形会话、显卡和远程连接。

根据 [GitHub 的定时任务规则](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)，公开仓库连续 60 天没有活动会被停用定时任务。届时在 Actions 中重新启用 Desktop compatibility 即可。

## 验证

运行 `bash tests/terminals.sh` 检查交互选择与软件包清单。运行 `bash tests/lamco.sh` 和 `bash tests/lamco-fix.sh` 可在模拟环境中检查各发行版的安装分支、默认关闭、升级保护和中断恢复。装好依赖后可运行 `bash tests/smoke.sh`。它在临时 HOME 测试首次安装、重复安装、已有设置、恢复及损坏的 JSON，最后一次故意提供无效 JSON，应以 PASS 结束。该测试不启动图形会话。

软件源参考 [DMS 安装指南](https://duxlabs.dev/docs/dms/installation)、[Dux 软件仓库](https://duxlabs.dev/docs/repo/) 和 [niri 快速开始](https://github.com/niri-wm/niri/blob/main/docs/wiki/Getting-Started.md)。
