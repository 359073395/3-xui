# 3X-UI 单机自用版

快速创建五种协议、统一订阅、扫码、单条 / 批量中转。面板仅在本机创建入口，没有推广位、远程部署选择或在线替换面板的更新器。

## Linux 一键安装

**VPS 没装 `gh`：** 在这台已登录 GitHub 的 Windows 电脑上双击 `personal\copy-vps-command.cmd`，然后在 VPS 的 SSH 终端粘贴并回车。不用在服务器安装 GitHub CLI 或输入 GitHub 密码。命令含两个安装包的临时下载链接，会选本机架构并核对 SHA-256；过期后重新双击生成。电脑需要 Python 3 和已登录的 GitHub CLI。请不要把临时下载命令发到公开页面。

适用于使用 systemd 的 x86_64 / ARM64 VPS。仓库是私有的：在 VPS 上用有仓库读取权限的账号登录 GitHub CLI（`gh auth login --hostname github.com`），然后运行：

```bash
bash <(gh release download -R 359073395/3-xui -p install-3-xui.sh -O - || echo 'exit 1')
```

**绑定域名：** 安装后在菜单选 **1 → 输入域名**，以后运行 `sudo 3-xui` 可随时绑定或更换。先把域名 A 记录指向 VPS 的公网 IPv4；没有现成证书时，公网 TCP 80 需要可达且空闲。菜单会申请或复用证书、配置面板和订阅、验证 HTTPS，再打印完整地址及需要放行的端口。管理员、节点、端口和面板路径保留。已有订阅请重新复制地址；手动指定的订阅 URL 不会覆盖。若不绑域名，初装管理页仅允许 SSH 隧道访问。

旧版 `personal.1` 也运行上面同一条命令：脚本检测到已有安装，只补装管理菜单，不重装面板。新版已安装时直接打开本机菜单。无人值守可用 `XUI_DOMAIN=你的域名` 或 `XUI_NONINTERACTIVE=1`；NAT 环境无域名时可传 `XUI_PUBLIC_HOST=公网IPv4`。脚本自动选择架构并核对固定 SHA-256。仓库是私有的，因此不能照搬原版公开仓库的匿名 `curl` 链接。

**不想在 VPS 登录 GitHub：** 在自己电脑打开[本版发行页](https://github.com/359073395/3-xui/releases/tag/v3.12.0-personal.2)，下载 `install-3-xui.sh` 和与 VPS 架构一致的 `.tar.gz`，放到 VPS 同一目录，运行 `bash ./install-3-xui.sh` 即可。加 `--verify-only` 只核验包；显式传 `install` 才会更新已有面板。卸载使用 `bash ./install-3-xui.sh purge`，按提示输入 `DELETE`。

- [安装和使用说明](自用版说明.md)（手工安装、域名、端口、更新及卸载）
- [固定来源、修改和依赖](personal/SOURCES.txt)
- [许可证](LICENSE)

本项目基于 MHSanaei/3x-ui v3.12.0（GPL-3.0），移植了 Teminuosi/3x-ui 的部分交互和模板。通用架构和组件文档在 `docs/`；旧版上游安装命令不适用于本发行包。
