# 参与 NiriFlow

变更前请核对 [来源与许可范围](NOTICE.md)，仅提交有权公开的内容。保留第三方原始署名、许可与修改记录。不要提交运行日志、认证材料、本机输出标识、编译产物或个人会话。

入口在项目根目录，安装、回滚和版本策略在 core，发行版包管理在 distros，独立能力在 modules。插件在 [NiriFlow Plugins](https://github.com/JinhuaXiao02/niriflow-plugins) 维护。更换插件提交时同步检查锁文件和远程桌面构建工具的校验值。

第三方文件的来源和 SHA-256 放在 [downloads.json](compatibility/downloads.json)，组件基线和版本检查来源放在 [versions.json](compatibility/versions.json)。更改补丁基线时同时复验独立运行的启动脚本、构建配方和回退行为。不要提交下载缓存。

提交前运行 `bash tests/terminals.sh`、`python3 -B tests/test_compatibility.py`、`python3 -B tests/test_maintenance.py` 以及受影响模块的测试。完整命令见 [CI](.github/workflows/desktop.yml)。涉及桌面运行行为时先在隔离用户或虚拟机验证，再更新兼容矩阵。请记录版本、验证范围和已知限制。
