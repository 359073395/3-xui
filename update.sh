#!/usr/bin/env bash
set -euo pipefail
# Source tree convenience entry. The release tarball contains the installing script.
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
if [[ ${1:-} == purge ]]; then exec bash "$root/personal/install.sh" purge; fi
printf '%s\n' '这是自用版源码。请解压本地发行包，在包内运行 sudo bash ./install.sh。' '从源码打包见 自用版说明.md；本入口不会下载远程脚本。' >&2
exit 2
