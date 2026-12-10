#!/usr/bin/env bash
set -euo pipefail
app=/opt/3x-ui-personal
if (( EUID != 0 )); then exec sudo -- "$app/menu.sh" "$@"; fi
bind_domain() {
  local domain=${1:-}
  if [[ -z $domain ]]; then
    printf '%s\n' '请先将域名 A 记录指向本 VPS 的公网 IPv4。自动申请证书需要公网 TCP 80 可达且空闲。'
    read -r -p '输入面板和订阅要使用的域名（回车取消）：' domain || return 1
  fi
  [[ -n $domain ]] || return 0
  python3 -I "$app/domain.py" "$domain"
}
case ${1:-menu} in
  bind-domain) bind_domain "${2:-}"; exit ;;
  menu) ;;
  *) echo '用法：3-xui [bind-domain [域名]]' >&2; exit 2 ;;
esac
while :; do
  printf '\n%s\n' '3X-UI 自用版' '  1. 绑定或更换域名（面板和订阅启用 HTTPS）' '  2. 查看登录地址和账号' '  3. 查看服务状态' '  0. 退出'
  read -r -p '请选择：' choice || exit 0
  case $choice in
    1) bind_domain || echo '未完成绑定，可以修正后重试。' >&2 ;;
    2) cat /var/lib/3x-ui-personal/access.txt ;;
    3) systemctl --no-pager status 3x-ui-personal.service || : ;;
    0|'') exit 0 ;;
    *) echo '请输入 0、1、2 或 3。' ;;
  esac
done
