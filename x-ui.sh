#!/usr/bin/env bash
set -euo pipefail
case ${1:-status} in
  status|start|stop|restart) exec systemctl "${1:-status}" 3x-ui-personal.service ;;
  purge) exec bash /opt/3x-ui-personal/manage.sh purge ;;
  *) echo '用法：x-ui.sh [status|start|stop|restart|purge]；更新请使用完整本地发行包。' >&2; exit 2 ;;
esac
