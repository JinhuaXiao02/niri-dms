# NiriFlow 远程桌面

请先阅读 [Lamco 许可与使用条件](../NOTICE.md)。

## 远程桌面

**完整安装会部署原生 Lamco 1.4.6、当前用户的主动断开及采集恢复修正版和 DMS 插件。首次安装后，插件可见，远程桌面与登录自启均关闭。** 已有 Lamco 的设备保留原来的运行状态及自启选择。仅安装配置时用 `./install.sh --config-only`，它不安装服务端，也不操作 Lamco 服务。

在 **DMS 设置 → 插件 → 远程桌面 → 齿轮** 中管理 [Lamco RDP Server](https://lamco.ai/products/lamco-rdp-server/docs/v1/niri/)。上方开关控制插件本身，下方「远程桌面」开关控制当前服务，「登录后自动启动」单独控制下一次登录。也可按 Super + S 打开控制中心，点击「远程桌面」切换服务，展开详情查看或复制地址。有连接时，顶栏左侧的工作区切换器与当前窗口标题之间显示橙色共享按钮，点击一次即可断开当前连接，保留监听和自启。没有连接时自动隐藏。单独安装插件会保留现有布局。如果顶栏缺少入口，请在顶栏编辑器中添加「远程桌面」并重新加载 DMS。

## 选择远程模块

| 功能 | 官方 Niri | 可选 Biri |
| --- | --- | --- |
| 顶栏断开当前会话、Ctrl+Alt+Esc、采集恢复 | 支持 | 支持 |
| 按客户端切换指针、远程结束后自动锁屏 | 支持 | 支持 |
| 本机纯黑、远端继续操作 | 不提供 | 有，需在本次登录中开启 |
| 锁屏未确认时临时遮挡 | 仅重试锁屏 | 黑屏并重试 |

完整安装默认保留已有选择，新机器使用官方 Niri。也可在安装菜单选择 Biri。首次安装不会自动开放端口或开启服务。用普通账户在没有远程连接、没有共享的情况下操作，推荐先注销到 TTY。变更在下次登录时生效。

```bash
# 按已有选择安装或更新远程模块
./niriflow rdp

# 选装纯黑防窥，或切回官方 Niri，二选一
./niriflow rdp --rdp-backend biri
./niriflow rdp --rdp-backend niri

# 恢复最近一次有改动的远程模块安装前的文件
./niriflow rdp --rollback
```

已有桌面单独同步界面时先执行 `./install.sh --plugins-only`。它会同步三个锁定的插件，保留插件设置。`./niriflow rdp` 等价于 `./install.sh --lamco-only`，只处理服务端和会话监控，不改防火墙。旧项目配置若缺少 `include optional=true "niriflow-rdp.kdl"`，先将这一行加到 `~/.config/niri/config.kdl` 顶层，再运行远程模块安装。新版完整安装自带该入口。仅选择 `--config-only` 不安装服务端。

## 使用和回退

在 DMS 控制中心展开「远程桌面」，可分别设置服务、登录自启、远程结束后自动锁屏以及可选防窥。自动锁屏默认开启。最后一个进入桌面的会话退出后会请求 DMS 锁屏，未完成认证的连接不触发。客户端卡住时需要等服务端发现掉线。监控重启会核对当前图形登录内记录的会话序号和待处理状态。异常时可能断开受影响的会话，保留监听。手动停服不会被监控重新开启。

**Ctrl+Alt+Esc** 和顶栏按钮只断开当前连接。空闲时按键没有操作，预览期间只取消预览。关闭整个服务请使用控制中心。修正版在主动断开时发送 Deactivate All，按客户端能力发送断开原因和结束通知。客户端仍可发起新的登录。

鼠标根据握手平台和兼容提示选择绘制方式。通常 Android、iOS 使用画面内指针，桌面端由客户端绘制。识别结果仅影响显示，可能受客户端报告影响。运行时使用 `NIRIFLOW_RDP_CURSOR=platform`，不改写个人 TOML 或认证设置。

**纯黑防窥** 使用 [Biri](https://github.com/barrulus/biri) 的输出着色器。选装后重新登录，先点眼睛按钮预览约 5 秒并在实体屏幕确认。预览中有人连入只遮挡本次连接。开启防窥后，本机显示纯黑，远端仍可操作。背光可能亮着，遮挡有延迟，无法防止本地键鼠输入或其他程序截图。不要开启 `shaders-in-capture`。锁屏未确认时 Biri 会尝试保持黑屏，但黑屏不能代替安全锁屏。官方 Niri 没有此着色器接口。

**兼容与更新**　系统 Niri 的程序包不替换。可选 Biri 26.12 (5812d9e) 独立放在用户目录，系统 Niri 更新不会升级 Biri。Biri 每次登录都会校验现有配置，校验失败回到官方 Niri。启动失败时下一次登录也会优先恢复官方版，此时防窥不可用。独立发布包只支持 x86_64。Fedora 45 验证了上游 Fedora 44 包，Arch 系使用 Arch 包，Debian 系尝试 Debian 13 包，需要满足该包的动态库依赖。上游 development 附件可变，安装器锁定 SHA-256。校验或依赖检查失败时停止安装，不使用未经验证的文件。可选择官方 Niri，等待验证后更新下载清单。

**回退范围**　远程模块回退会核对备份和当前文件，遇到已修改的文件或活动连接会停止。它保留系统软件包、认证、防火墙和桌面布局。DMS 插件和桌面属于主安装备份，恢复它们使用 `./restore.sh 备份目录`。若只想停用 Lamco 修正，可以运行 `~/.local/bin/lamco-rdp-rollback`，这也会使依赖修正版的会话检测和鼠标适配失效。完整重装会保留手动停用选择。要重新启用，执行 `./niriflow rdp`。

完整安装在本机编译[锁定的修正工具](https://github.com/JinhuaXiao02/niriflow-plugins/tree/dc7af6cb8a7e9b300aae5b63cd9d277fc9fc6741/tools)。需要数 GB 临时空间。已有 Rust 1.95+ 和 Cargo 时直接使用，否则在临时目录准备 Rust 工具链。已有其他 Lamco 版本时不会自动降级。系统升级 Lamco 后若版本不匹配，启动器将在下次启动时使用发行版原版，需要重新检查兼容性。

**断开后恢复通知**

在 Niri 下，Lamco 待机监听时不持续采集屏幕。最后一个 RDP 客户端离开后，服务释放相应的 Wayland 采集。启用屏幕共享自动勿扰时，DMS 会在其他共享也结束后恢复通知。Fedora 45 实测等待约 5 秒。手动、定时开启的勿扰不会被服务关闭。

升级已有修正版可运行 `./niriflow rdp`。确认没有正在使用的连接后，从控制中心关闭再开启服务，或在被控端执行 `systemctl --user restart app-io.lamco.rdp-server.service`。只更新插件无法改变服务端的采集行为。

**锁屏与采集恢复**

在 Niri 会话中，远程登录不会自动解锁已锁定的桌面。请在实时锁屏界面输入密码。若时钟不再更新，请先停止输入。修正版在原显示器消失时暂停远程输入，等待同名输出返回，重建采集并发出新画面后恢复输入。RDP 重新连接也会刷新采集。不会自动换到其他显示器。

运行 `./install.sh --lamco-only` 可单独安装或更新 Lamco。构建成功后，旧版用户程序备份到 `${XDG_STATE_HOME:-~/.local/state}/niri-dms/lamco-capture.*`，安装器保留自启状态，不强制重启正在使用的服务。确认可以断开现有连接后，在控制中心关闭再开启远程桌面即可生效。

**原生包与服务设置**

- 新装时脚本会取消 Lamco 安装包给所有用户设置的默认自启，停止并禁用当前用户的 `app-io.lamco.rdp-server.service` 和 `app-io.lamco.rdp-server.socket`，逐项检查已加载、未运行、未启用。不会屏蔽单元或修改监听地址、登录密码。防火墙单独选择，默认保留现状。若安装在这一步中断，重新运行完整安装即可重试检查。
- Fedora 回退到下载本地 RPM 时，安装器先校验包和 [Lamco 发布公钥](https://lamco.ai/products/lamco-rdp-server/download/) 的 SHA-256，核对主密钥指纹 `CA11F781516743D5D9A1A12F17B95B68A50CD3A7`，再用临时 RPM 密钥库验证签名和摘要。签名缺失或验证失败会在安装 RPM 前停止。系统密钥库不导入此密钥。DNF 仍可能报告它跳过本地文件的 OpenPGP 检查，签名检查已在调用 DNF 前独立完成。通过软件源安装的包沿用软件源签名策略。
- [官方发布包](https://github.com/lamco-admin/lamco-rdp-server/releases/tag/v1.4.6)固定为 1.4.6，支持 x86_64 和 ARM64，下载后校验 SHA-256。AUR 路径校验固定版本的构建文件并通过 makepkg 校验源码，编译需要较多内存和磁盘空间。直接安装 DEB/RPM 不添加 Lamco 更新源，后续请自行关注版本更新。
- [Lamco 原生包](https://lamco.ai/products/lamco-rdp-server/docs/v1/installation/)使用系统用户认证。DEB 和 RPM 安装脚本可能在 `/etc/fuse.conf` 开启 `user_allow_other`，供剪贴板文件传输使用。恢复桌面配置不会撤销系统软件包的改动。
- 地址由本机监听端口和网卡动态生成，优先显示 Tailscale。能否连接还取决于路由及防火墙。显示「监听所有接口」时，其他网络也可能访问该端口。
- 组件管理当前用户的 `app-io.lamco.rdp-server.service`。检测到已有连接或连接数未知时，关闭前需在 8 秒内再次点击。按需启动的 socket 处于活动状态时，控制中心禁用服务开关，顶栏仍可单独断开连接。
- 如果只需读状态，可运行 `python3 -I ~/.config/dms/plugins/remoteDesktop/rdp.py status`。在 [niriflow-plugins](https://github.com/JinhuaXiao02/niriflow-plugins) 中运行 `python3 -B tests/test_rdp.py` 可执行隔离测试，测试不会操作真实服务。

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
