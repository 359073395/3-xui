# 3X-UI 单机自用版

快速创建五种协议、统一订阅、扫码、单条 / 批量中转。面板仅在本机创建入口，没有推广位、远程部署选择或在线替换面板的更新器。

## Linux 一键安装

适用于使用 systemd 的 x86_64 / ARM64 VPS。仓库是私有的：在 VPS 上用有仓库读取权限的账号登录 GitHub CLI（`gh auth login --hostname github.com`），然后运行：

```bash
gh release download v3.12.0-personal.1 -R github.com/359073395/3-xui -p install-3-xui.sh -O install-3-xui.sh --clobber && bash ./install-3-xui.sh
```

脚本自动选择架构，并在解压、请求 sudo 或更改系统前核对安装包的固定 SHA-256。默认只允许通过 SSH 隧道访问管理面板。若服务器位于 NAT 后面，在最后一个 `bash` 前加 `XUI_PUBLIC_HOST=你的公网IPv4`；若要启用域名 HTTPS，加 `XUI_DOMAIN=你的域名`，并先配置 DNS 和 80/TCP。完成后运行 `sudo cat /var/lib/3x-ui-personal/access.txt` 查看地址、账号及连接方式。

**不想在 VPS 登录 GitHub：** 在自己电脑打开[本版发行页](https://github.com/359073395/3-xui/releases/tag/v3.12.0-personal.1)，下载 `install-3-xui.sh` 和与 VPS 架构一致的 `.tar.gz`，原样放到 VPS 同一目录，运行 `bash ./install-3-xui.sh` 即可。加 `--verify-only` 可以只核验包；重新运行安装会先备份已配置的数据库。卸载使用 `bash ./install-3-xui.sh purge`，按提示输入 `DELETE`。

- [安装和使用说明](自用版说明.md)（手工安装、域名、端口、更新及卸载）
- [固定来源、修改和依赖](personal/SOURCES.txt)
- [许可证](LICENSE)

本项目基于 MHSanaei/3x-ui v3.12.0（GPL-3.0），移植了 Teminuosi/3x-ui 的部分交互和模板。通用架构和组件文档在 `docs/`；旧版上游安装命令不适用于本发行包。
