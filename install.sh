#!/usr/bin/env bash
set -euo pipefail
umask 077
repo=github.com/359073395/3-xui
tag=v3.12.0-personal.2
die() { printf '%s\n' "$*" >&2; exit 1; }
usage() {
  printf '%s\n' \
    '用法：bash install-3-xui.sh [menu|install|--verify-only|purge]' \
    '默认优先使用脚本同目录的对应安装包，否则使用当前用户的 GitHub CLI 登录下载。' \
    '默认新装或打开菜单；旧版仅补装菜单。显式 install 可更新安装包。'
}
# With bash <(...), parse the whole installer before doing any work.
main() {
(( $# <= 1 )) || { usage >&2; exit 2; }
mode=${1:-menu}
case "$mode" in
  --help|-h) usage; exit 0 ;;
  menu|install|--verify-only|purge) ;;
  *) usage >&2; exit 2 ;;
esac
[[ $(uname -s) == Linux ]] || die '此脚本需要 Linux VPS。'
if [[ $mode == menu && -f /opt/3x-ui-personal/.personal-v1 && -x /opt/3x-ui-personal/menu.sh ]]; then
  if [[ -n ${XUI_DOMAIN:-} ]]; then exec /opt/3x-ui-personal/menu.sh bind-domain "$XUI_DOMAIN"; fi
  exec /opt/3x-ui-personal/menu.sh
fi
if [[ $mode == purge ]]; then
  manage=/opt/3x-ui-personal/manage.sh
  [[ -f /opt/3x-ui-personal/.personal-v1 && -f $manage ]] || die '未找到已安装的自用版。'
  if (( EUID == 0 )); then exec bash "$manage" purge; else exec sudo -- bash "$manage" purge; fi
fi
case "$(uname -m)" in
  x86_64|amd64) arch=amd64; sha=881e4fcb297824902670b8da2908c0fb1780251b681153843854ec2670e1449d ;;
  aarch64|arm64) arch=arm64; sha=065e493908d4f775cd231ae2024919536b84de9394aa2c79b55c5af9a887e211 ;;
  *) die '仅支持 Linux x86_64 和 ARM64。' ;;
esac
if [[ $mode != --verify-only ]]; then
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
action=install
if [[ $mode == menu && -f /opt/3x-ui-personal/.personal-v1 ]]; then action=setup-menu; fi
if (( EUID == 0 )); then
  bash "$installer" "$action"
else
  sudo -- env "XUI_DOMAIN=${XUI_DOMAIN:-}" "XUI_PUBLIC_HOST=${XUI_PUBLIC_HOST:-}" "XUI_NONINTERACTIVE=${XUI_NONINTERACTIVE:-0}" bash "$installer" "$action"
fi
}
main "$@"
