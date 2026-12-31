# 版本兼容与升级

NiriFlow 的版本与上游独立。兼容基线以 [versions.json](../compatibility/versions.json) 为准。项目版本、插件集合版本及每个插件自身的版本号可以不同。安装器按[插件锁文件](../.config/dms/plugins.lock.json)选择共同提交。

## 上游检测

`./niriflow deps --upstream` 对比 Niri、DMS、Bibata、Kitty、Ghostty、Lamco、XWayland Satellite 和 open-vm-tools 的发布版本与项目基线。Ghostty 按正式版本标签筛选，其他项目读取 GitHub 稳定发布页。检查不需要令牌，不会切换下载来源，也不会安装软件。网络故障显示为无法读取，已验证的缓存仍然可用。

CI 会报告新版本。使用原生软件源的组件随系统维护。需要补丁或外部文件的组件在验证后再更新版本、提交和 SHA-256。旧版资源仍可按各版本的清单复用。具体操作见[外部资源](install.md#外部资源)。

## 通道

| 操作 | stable（默认） | experimental |
| --- | --- | --- |
| `./niriflow upgrade` | 选择最高的正式 vX.Y.Z 标签，并核对标签和矩阵版本 | 使用 origin 对应官方仓库的 main |
| `./niriflow update` | 预检未收录的 Niri 与 DMS 组合时停止 | 允许尚未验证的正式版本，仍检查 DMS 最低版本、插件、语法及备份 |
| `./niriflow doctor` | 未验证的组合返回失败 | 报告未验证状态，继续执行其余检查 |

通道参数只影响当次命令。例如 `./niriflow update --channel experimental`。首次安装会报告兼容性，不会锁定或降级系统包。项目升级要求干净的 main 分支且仅允许快进。升级代码后，可执行 `./install.sh --plugins-only` 同步插件。桌面配置和服务端补丁按需分别部署，不会随着一次系统更新重写。

## 检查和回退

1. 先运行 `./niriflow doctor`、`./niriflow update --dry-run` 和 `./niriflow update --candidates`。前两项不安装软件。单独检查 APT 候选使用本地索引，正式更新会先刷新索引。
2. Fedora 通过 DNF 查询可用版本。Arch 系使用 pacman-contrib 的 checkupdates 在独立数据库中查询，更新仍为完整的 pacman -Syu。候选结果可能随镜像或事务解析变化，最终以包管理器的事务清单为准。请先准备可用的系统快照或恢复介质。
3. 执行 `./niriflow update`。正常升级前会备份受管配置。升级后再次检查已安装版本。首次重登后用 `./niriflow doctor` 复查。若需恢复配置，请退出桌面，使用 `./restore.sh --list` 和 `./restore.sh 备份名`。项目不自动回滚内核、驱动或发行版软件包。

## 验证范围

1.0.0 以 Niri 26.12 搭配 DMS 2.2.1（CachyOS 实体机）和 2.2.2（Fedora 45 虚拟机）为基线。Fedora 使用隔离 HOME、显示器和会话总线运行 Niri 与 DMS，测试两个终端、插件布局、插件同步和备份恢复。实体机采用原会话校验，不为测试强制升级软件、解锁或注销。版本匹配只说明组合有验证记录，不保证每种显卡、热插拔或输入设备的表现。

每周 CI 检查上游发布、DMS 插件接口、Niri 配置解析和 Arch 软件包。新组合先在虚拟机验证登录、顶栏、显示器、锁屏、远程连接及备份恢复，再由维护者更新矩阵和发布标签。自动检测不直接改写已验证名单。
