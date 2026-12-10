#!/usr/bin/env bash
set -euo pipefail
state=/var/lib/3x-ui-personal
exec 9>>"$state/.domain.lock"
flock -x 9
domain=$(cat "$state/domain")
[[ $domain =~ ^[a-zA-Z0-9.-]+$ && $domain != *..* ]]
install -d -m 0750 -o root -g xui-personal "$state/tls"
for name in fullchain privkey; do
  install -m 0640 -o root -g xui-personal "/etc/letsencrypt/live/$domain/$name.pem" "$state/tls/$name.new"
  mv -f -- "$state/tls/$name.new" "$state/tls/$name.pem"
done
if systemctl is-active --quiet 3x-ui-personal.service; then systemctl restart 3x-ui-personal.service; fi
