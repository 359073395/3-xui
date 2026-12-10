#!/usr/bin/env bash
set -euo pipefail
umask 077
repo=github.com/359073395/3-xui
tag=v3.12.0-personal.1
die() { printf '%s\n' "$*" >&2; exit 1; }
usage() {
  printf '%s\n' \
    '用法：bash install-3-xui.sh [install|--verify-only|purge]' \
    '默认优先使用脚本同目录的对应安装包，否则使用当前用户的 GitHub CLI 登录下载。' \
    '首次安装可设置 XUI_PUBLIC_HOST=公网IPv4 或 XUI_DOMAIN=域名；--verify-only 只校验不安装。'
}
(( $# <= 1 )) || { usage >&2; exit 2; }
mode=${1:-install}
case "$mode" in
  --help|-h) usage; exit 0 ;;
  install|--verify-only|purge) ;;
  *) usage >&2; exit 2 ;;
esac
[[ $(uname -s) == Linux ]] || die '此脚本需要 Linux VPS。'
if [[ $mode == purge ]]; then
  manage=/opt/3x-ui-personal/manage.sh
  [[ -f /opt/3x-ui-personal/.personal-v1 && -f $manage ]] || die '未找到已安装的自用版。'
  if (( EUID == 0 )); then exec bash "$manage" purge; else exec sudo -- bash "$manage" purge; fi
fi
case "$(uname -m)" in
  x86_64|amd64) arch=amd64; sha=e31f5fd5106a43efda6412f30824cdca88d6675bc24cdd17600e0bd228d3bb02 ;;
  aarch64|arm64) arch=arm64; sha=b6524908923a7cd6a11a7e08da54829a2829435746b86d19b55bf972708ac49b ;;
  *) die '仅支持 Linux x86_64 和 ARM64。' ;;
esac
if [[ $mode == install ]]; then
  [[ -d /run/systemd/system ]] || die '安装需要以 systemd 启动的 Linux VPS。'
fi
asset="3x-ui-personal-linux-$arch.tar.gz"
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
if [[ -f $here/$asset ]]; then
  cp -- "$here/$asset" "$tmp/$asset"
else
  command -v gh >/dev/null || die "未找到本地包 $asset。请使用 gh auth login 登录，或将该包放在脚本旁边。"
  printf '正在从 %s 下载 %s（%s）…\n' "$repo" "$asset" "$tag"
  gh release download "$tag" --repo "$repo" --pattern "$asset" --dir "$tmp" ||
    die '下载失败。请检查网络和当前 gh 账号是否有此私有仓库的读取权限。'
fi
(cd "$tmp" && printf '%s  %s\n' "$sha" "$asset" | sha256sum -c -) || die 'SHA-256 校验失败；未解压或安装。'
[[ $mode != --verify-only ]] || exit 0
tar -xzf "$tmp/$asset" -C "$tmp"
installer="$tmp/3x-ui-personal/install.sh"
if (( EUID == 0 )); then
  bash "$installer" install
else
  sudo -- env "XUI_DOMAIN=${XUI_DOMAIN:-}" "XUI_PUBLIC_HOST=${XUI_PUBLIC_HOST:-}" bash "$installer" install
fi
