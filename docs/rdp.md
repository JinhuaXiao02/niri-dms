# NiriFlow 远程桌面

请先阅读 [Lamco 许可与使用条件](../NOTICE.md)。

## 远程桌面

**完整安装会部署原生 Lamco 1.4.6、当前用户的主动断开及采集恢复修正版和 DMS 插件。首次安装后，插件可见，远程桌面与登录自启均关闭。** 已有 Lamco 的设备保留原来的运行状态及自启选择。仅安装配置时用 `./install.sh --config-only`，它不安装服务端，也不操作 Lamco 服务。

在 **DMS 设置 → 插件 → 远程桌面 → 齿轮** 中管理 [Lamco RDP Server](https://lamco.ai/products/lamco-rdp-server/docs/v1/niri/)。上方开关控制插件本身，下方「远程桌面」开关控制当前服务，「登录后自动启动」单独控制下一次登录。也可按 Super + S 打开控制中心，点击「远程桌面」切换服务，展开详情查看或复制地址。有连接时，顶栏左侧的工作区切换器与当前窗口标题之间显示橙色共享按钮，点击一次即可断开当前连接，保留监听和自启。没有连接时自动隐藏。单独安装插件会保留现有布局。如果顶栏缺少入口，请在顶栏编辑器中添加「远程桌面」并重新加载 DMS。

**主动断开与自动重连**

完整安装会在本机编译[插件仓库提供的服务端修正](https://github.com/JinhuaXiao02/niriflow-plugins/tree/713623f383ddd89b1c378bb9afd8a9b5d994da47/remoteDesktop)。点击断开后，服务端先发送 `Deactivate All`，再根据客户端能力发送断开原因和结束通知。已在 Fedora 虚拟机上用 RDM 和开启自动重连的 FreeRDP 验证。Android Windows App 尚未实测。客户端仍可发起新的登录。

- 安装器校验构建脚本和上游源码的 SHA-256，安装系统编译依赖。已有 Rust 1.95+ 和 Cargo 时直接使用，否则在临时目录准备 Rust 1.95。首次构建需要数 GB 临时空间，可用 `CARGO_BUILD_JOBS=2 ./install.sh` 降低并发。构建完成后清理临时目录，系统编译依赖会保留。
- 修正版放在 `~/.local/lib/dms-lamco-1.4.6`，由当前用户的 systemd 服务启动。原生包、PAM 认证和 GUI 保留。重复安装时检查修正版与服务启动路径，验证通过就跳过编译。已有其他版本时会提示不兼容，避免自动降级。系统包升级到其他版本后，启动器会在下次启动服务时使用系统版。
- 单独补装或重试可运行 `./install.sh --lamco-only`，不修改桌面配置和防火墙。若原版服务正在运行，请先在被控机关闭远程桌面。仅运行 `--config-only`、`--plugins-only` 或日常更新不会部署此修正。
- 运行 `~/.local/bin/lamco-rdp-rollback` 回到系统版。完整重装会保留手动回退选择。要恢复修正版，运行 `./install.sh --lamco-only`，下次启动服务时生效。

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
