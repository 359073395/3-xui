"""Make a temporary paste-in-VPS command on the owner's authenticated computer."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

REPO = "359073395/3-xui"
TAG = "v3.12.0-personal.2"
DIGESTS = {
    "amd64": "881e4fcb297824902670b8da2908c0fb1780251b681153843854ec2670e1449d",
    "arm64": "065e493908d4f775cd231ae2024919536b84de9394aa2c79b55c5af9a887e211",
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def gh(*args):
    proc = subprocess.run(["gh", *args], capture_output=True)
    if proc.returncode:
        raise ValueError("请先在本机运行 gh auth login，并确认该账号能读取私有仓库。")
    return proc.stdout.decode("utf-8").strip()


def get_url(arch, assets, token):
    name = f"3x-ui-personal-linux-{arch}.tar.gz"
    asset = assets[name]
    if asset["digest"] != "sha256:" + DIGESTS[arch]:
        raise ValueError(f"GitHub 上的 {arch} 安装包与固定校验值不符。")
    api = f"https://api.github.com/repos/{REPO}/releases/assets/{int(asset['id'])}?n={secrets.token_hex(8)}"
    req = urllib.request.Request(api, headers={
        "Accept": "application/octet-stream", "Authorization": "Bearer " + token,
        "User-Agent": "3-xui-personal-installer",
    })
    # Do not forward the user's authorization to the storage host.
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=20):
            raise ValueError("GitHub 未返回临时下载链接。")
    except urllib.error.HTTPError as exc:
        with exc:
            if exc.code != 302:
                raise ValueError(f"GitHub 下载授权失败：HTTP {exc.code}") from None
            url = exc.headers["Location"]
    parts = urllib.parse.urlsplit(url)
    if (parts.scheme, parts.netloc) != ("https", "release-assets.githubusercontent.com"):
        raise ValueError("下载地址不是预期的 GitHub Release 存储主机。")
    params = urllib.parse.parse_qs(parts.query)
    exp = int(json.loads(base64.urlsafe_b64decode(params["jwt"][0].split(".")[1] + "==="))["exp"])
    end = min(exp, int(datetime.fromisoformat(params["se"][0].replace("Z", "+00:00")).timestamp()))
    if end < time.time() + 120:
        raise ValueError("GitHub 返回的临时链接即将过期，请重新生成。")
    return arch, url, end


def make_command(urls):
    branches = []
    for arch, prefix in (("amd64", "x86_64|amd64"), ("arm64", "aarch64|arm64")):
        branches.append(f"{prefix}) u={shlex.quote(urls[arch])}; h={DIGESTS[arch]};;")
    return (
        '(set -eu; umask 077; '
        'if [ -f /opt/3x-ui-personal/.personal-v1 ] && [ -x /opt/3x-ui-personal/menu.sh ]; then exec /opt/3x-ui-personal/menu.sh; fi; '
        '[ -d /run/systemd/system ] || { echo "Requires Linux with systemd" >&2; exit 1; }; '
        'case "$(uname -m)" in ' + " ".join(branches) + ' *) echo "Unsupported CPU" >&2; exit 1;; esac; '
        'd=$(mktemp -d); trap \'rm -rf -- "$d"\' EXIT; cd "$d"; '
        'if command -v curl >/dev/null; then curl -fLsS --proto "=https" --proto-redir "=https" --retry 2 "$u" -o panel.tgz; '
        'elif command -v wget >/dev/null; then wget -q -O panel.tgz "$u"; '
        'else python3 -c \'import sys,urllib.request;urllib.request.urlretrieve(sys.argv[1],"panel.tgz")\' "$u"; fi; '
        'printf "%s  panel.tgz\\n" "$h" | sha256sum -c -; tar -xzf panel.tgz; '
        'a=install; if [ -f /opt/3x-ui-personal/.personal-v1 ]; then a=setup-menu; fi; '
        'if [ "$(id -u)" = 0 ]; then bash ./3x-ui-personal/install.sh "$a"; else sudo bash ./3x-ui-personal/install.sh "$a"; fi)'
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--copy", action="store_true")
    args = parser.parse_args()
    data = json.loads(gh("api", f"repos/{REPO}/releases/tags/{TAG}"))
    assets = {a["name"]: a for a in data["assets"]}
    token = gh("auth", "token", "--hostname", "github.com")
    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(lambda arch: get_url(arch, assets, token), DIGESTS))
    command = make_command({a: url for a, url, _ in result})
    if len(command.encode("ascii")) >= 4050:
        raise ValueError("命令超过常见终端的一行长度限制。")
    if token in command:
        raise ValueError("命令中包含账号凭据，拒绝输出。")
    tmp = args.out.with_name(args.out.name + "." + secrets.token_hex(4) + ".tmp")
    with tmp.open("x", encoding="ascii") as fh:
        os.chmod(tmp, 0o600)
        fh.write(command)  # No final newline: pasting does not submit it.
    os.replace(tmp, args.out)
    end = datetime.fromtimestamp(min(v[2] for v in result), timezone.utc).astimezone()
    print("本次安装命令有效至", end.strftime("%Y-%m-%d %H:%M:%S %z"))
    if args.copy:
        # Windows clip.exe accepts UTF-16LE on redirected stdin.
        subprocess.run(["clip.exe"], input=command.encode("utf-16le"), check=True)
        print("命令已复制。粘贴到 VPS 终端后按回车。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as problem:
        # Do not echo signed storage URLs or tokens in case of network errors.
        sys.exit(str(problem) if isinstance(problem, ValueError) else "生成失败；请检查本机网络和 GitHub CLI 登录。")
