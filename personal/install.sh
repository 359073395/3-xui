#!/usr/bin/env bash
# For the locally built personal release only. Never downloads a panel.
set -Eeuo pipefail
umask 077
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
app=/opt/3x-ui-personal
state=/var/lib/3x-ui-personal
unit=/etc/systemd/system/3x-ui-personal.service
marker=.personal-v1
hook=/etc/letsencrypt/renewal-hooks/deploy/90-3x-ui-personal
[[ $EUID == 0 ]] || { echo '请使用 sudo 运行。' >&2; exit 1; }
for target in "$app" "$state" "$unit"; do
  [[ ! -L "$target" ]] || { echo "拒绝操作符号链接：$target" >&2; exit 1; }
done
for target in "$app" "$state"; do
  [[ ! -e "$target" || -f "$target/$marker" ]] || { echo "目录不属于此安装器：$target" >&2; exit 1; }
done
[[ ! -e "$unit" ]] || grep -Fxq '# 3x-ui-personal-v1' "$unit" || { echo '已有同名服务不属于此安装器'; exit 1; }
if [[ ${1:-install} == purge ]]; then
  [[ -d "$app" || -d "$state" || -e "$unit" ]] || { echo '没有找到自用版。'; exit 0; }
  echo '永久删除本自用版的节点、账号、证书副本、数据库与安装文件。其他面板不受影响。'
  read -r -p '输入 DELETE 确认：' reply; [[ $reply == DELETE ]] || exit 1
  if [[ -e "$unit" ]]; then systemctl disable --now 3x-ui-personal.service; fi
  rm -f -- "$unit"
  if [[ -f $hook ]] && grep -Fxq '# 3x-ui-personal-v1' "$hook"; then rm -f -- "$hook"; fi
  # Only the two fixed paths checked above; no dynamically constructed target.
  rm -rf -- /opt/3x-ui-personal /var/lib/3x-ui-personal
  systemctl daemon-reload
  echo '自用版已清除。certbot 管理的证书原件不属于本程序，未删除。'
  exit 0
fi
[[ ${1:-install} == install ]] || { echo '用法：install.sh [install|purge]'; exit 2; }
for cmd in systemctl python3 sha256sum runuser install useradd; do command -v "$cmd" >/dev/null || { echo "缺少依赖：$cmd"; exit 1; }; done
(cd "$here" && sha256sum -c SHA256SUMS >/dev/null)
case $(uname -m) in x86_64) arch=amd64;; aarch64|arm64) arch=arm64;; *) echo '不支持的 CPU 架构'; exit 1;; esac
[[ -f "$here/bin/xray-linux-$arch" ]] || { echo "请使用 linux-$arch 安装包。"; exit 1; }
domain=${XUI_DOMAIN:-}; public=${XUI_PUBLIC_HOST:-}
if [[ -n $domain ]]; then
  [[ $domain =~ ^[a-zA-Z0-9]([a-zA-Z0-9.-]*[a-zA-Z0-9])?$ && $domain == *.* && $domain != *..* ]] || { echo '域名格式错误'; exit 2; }
fi
if [[ -n $public ]]; then
  [[ $public =~ ^[a-zA-Z0-9.-]+$ ]] || { echo 'XUI_PUBLIC_HOST 需填写 IPv4 或主机名'; exit 2; }
fi
fresh=1; [[ ! -f "$state/configured" ]] || fresh=0
if (( fresh )) && [[ -n "$domain" && ! -s "/etc/letsencrypt/live/$domain/fullchain.pem" ]]; then
  if ! command -v certbot >/dev/null; then
    if command -v apt-get >/dev/null; then apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y certbot
    elif command -v dnf >/dev/null; then dnf install -y certbot
    else echo '域名模式需要 certbot，请先安装。'; exit 1; fi
  fi
  certbot certonly --standalone --non-interactive --agree-tos --register-unsafely-without-email -d "$domain"
fi
# Reserve the namespace before changing services; partial installs can be purged.
install -d -m 0755 "$app"; touch "$app/$marker"
if ! id xui-personal >/dev/null 2>&1; then useradd --system --user-group --no-create-home --home-dir "$state" --shell /usr/sbin/nologin xui-personal; fi
install -d -m 0750 -o root -g xui-personal "$state"; touch "$state/$marker"
install -d -m 0700 -o xui-personal -g xui-personal "$state/db" "$state/run" "$state/log"
install -d -m 0755 "$app/bin"
if [[ -e "$unit" ]]; then systemctl stop 3x-ui-personal.service; fi
if (( ! fresh )); then
  python3 - "$state" <<'PY'
import sqlite3,sys,time,os
from pathlib import Path
s=Path(sys.argv[1]); orig=s/'db'/'x-ui.db'; assert orig.is_file()
backup=s/('before-update-'+str(time.time_ns())+'.db')
with sqlite3.connect(orig) as r,sqlite3.connect(backup) as w:r.backup(w)
os.chmod(backup,0o600)
PY
fi
install -m 0755 "$here/x-ui" "$app/x-ui"
install -m 0755 "$here/bin/xray-linux-$arch" "$app/bin/xray-linux-$arch"
install -m 0644 "$here/bin/"*.dat "$app/bin/"
install -m 0755 "$here/install.sh" "$app/manage.sh"
install -m 0755 "$here/renew-cert.sh" "$app/renew-cert.sh"
if (( fresh )); then
  if [[ -n "$domain" ]]; then
    printf '%s\n' "$domain" >"$state/domain"
    "$app/renew-cert.sh"
  fi
  # Separate ports for panel and subscription. Plain HTTP management stays on loopback.
  readarray -t values < <(python3 - <<'PY'
import socket,secrets
a=socket.socket();b=socket.socket();a.bind(('',0));b.bind(('',0))
print(a.getsockname()[1]);print(b.getsockname()[1]);print("u"+secrets.token_hex(5));print(secrets.token_urlsafe(24));print(secrets.token_hex(12))
PY
)
  [[ ${#values[@]} == 5 ]] || exit 1
  port=${values[0]}; sport=${values[1]}; admin=${values[2]}; pass=${values[3]}; base=${values[4]}
  listen=127.0.0.1; scheme=http; host=127.0.0.1; tlsargs=()
  if [[ -n "$domain" ]]; then listen=0.0.0.0; scheme=https; host=$domain; tlsargs=(-webCert "$state/tls/fullchain.pem" -webCertKey "$state/tls/privkey.pem"); fi
  runuser -u xui-personal -- env XUI_PERSONAL_ISOLATED=1 XUI_DB_FOLDER="$state/db" XUI_LOG_FOLDER="$state/log" "$app/x-ui" setting \
    -username "$admin" -password "$pass" -webBasePath "/$base/" -port "$port" -listenIP "$listen" "${tlsargs[@]}" >/dev/null
  runuser -u xui-personal -- python3 - "$state" "$sport" "$domain" "$public" "$admin" <<'PY'
from pathlib import Path
import sqlite3,sys,socket,ipaddress
s,port,domain,pub,admin=sys.argv[1:]; path=Path(s)/'db'/'x-ui.db'
if not domain and not pub:
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as route:
            route.connect(('192.0.2.1',9)); candidate=route.getsockname()[0]
            if ipaddress.ip_address(candidate).is_global:pub=candidate
    except OSError: pass
    if not pub:print('未检测到公网 IPv4。请在面板的订阅设置里填写公网域名或 IP，再生成分享链接。',file=sys.stderr)
with sqlite3.connect(path.as_uri()+'?mode=rw',uri=True) as db:
    if not db.execute('select 1 from users where username=?',(admin,)).fetchone():raise SystemExit('管理员初始化失败；未启动服务')
    vals={'subEnable':'true','subPort':port,'webDomain':domain,'subDomain':domain or pub}
    if domain:vals.update(subCertFile=s+'/tls/fullchain.pem',subKeyFile=s+'/tls/privkey.pem')
    for k,v in vals.items():
        if not db.execute('update settings set value=? where key=?',(v,k)).rowcount:db.execute('insert into settings (key,value) values (?,?)',(k,v))
PY
  {
    printf '面板地址：%s://%s:%s/%s/\n账号：%s\n密码：%s\n订阅端口：%s\n' "$scheme" "$host" "$port" "$base" "$admin" "$pass" "$sport"
    [[ -n "$domain" ]] || printf '先在自己电脑建立 SSH 隧道：ssh -N -L %s:127.0.0.1:%s 你的SSH用户@服务器IP\n' "$port" "$port"
  } >"$state/access.txt"
  touch "$state/configured"
fi
install -m 0644 "$here/3x-ui-personal.service" "$unit"
if [[ -s "$state/domain" ]]; then
  install -d -m 0755 "$(dirname "$hook")"
  [[ ! -L $hook && ( ! -e $hook || $(sed -n '2p' "$hook") == '# 3x-ui-personal-v1' ) ]] || { echo '同名证书续期钩子已存在；未覆盖。'; exit 1; }
  cat >"$hook" <<'HOOK'
#!/bin/sh
# 3x-ui-personal-v1
domain=$(cat /var/lib/3x-ui-personal/domain) || exit 1
[ "$RENEWED_LINEAGE" = "/etc/letsencrypt/live/$domain" ] || exit 0
exec /opt/3x-ui-personal/renew-cert.sh
HOOK
  chmod 0755 "$hook"
fi
systemctl daemon-reload
systemctl enable --now 3x-ui-personal.service
systemctl is-active --quiet 3x-ui-personal.service
echo "面板已启动。用 sudo cat $state/access.txt 查看登录信息。"
