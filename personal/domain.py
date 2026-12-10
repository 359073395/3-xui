"""Bind HTTPS on a configured personal installation. Invoke via 3-xui."""
import contextlib
import json
import os
from pathlib import Path
import re
import signal
import shutil
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import time

STATE = Path("/var/lib/3x-ui-personal")
APP = Path("/opt/3x-ui-personal")
UNIT = "3x-ui-personal.service"
HOOK = Path("/etc/letsencrypt/renewal-hooks/deploy/90-3x-ui-personal")
MARK = "# 3x-ui-personal-v1"
KEYS = ("webListen", "webDomain", "webCertFile", "webKeyFile",
        "subDomain", "subCertFile", "subKeyFile")
HOOK_BODY = f"""#!/bin/sh
{MARK}
domain=$(cat {STATE}/domain) || exit 1
[ "$RENEWED_LINEAGE" = "/etc/letsencrypt/live/$domain" ] || exit 0
exec {APP}/renew-cert.sh
"""


def domain_name(text):
    text = text.strip().lower().rstrip(".")
    labels = text.split(".")
    if (len(text) > 253 or len(labels) < 2 or labels[-1].isdigit()
            or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", l) for l in labels)):
        raise ValueError("请输入完整域名，例如 panel.example.com，不要带 https://、端口或路径。")
    return text


def run(*args, **kw):
    return subprocess.run(args, check=True, **kw)


def db_step(db, action, data):
    """Executed under the service UID. Never open its live SQLite file as root."""
    def get(key, fallback=None):
        row = db.execute("select value from settings where key=?", (key,)).fetchone()
        return row[0] if row else fallback

    if action == "read":
        return {"before": {k: get(k) for k in KEYS}, "port": int(get("webPort", "2053")),
                "path": get("webBasePath", "/"), "subPort": int(get("subPort", "2096")),
                "subEnabled": get("subEnable", "true") == "true", "subListen": get("subListen", ""),
                "customURI": bool(get("subURI", ""))}
    if action != "write" or set(data) != set(KEYS):
        raise ValueError("无效的设置操作")
    with db:
        for k, v in data.items():
            if v is None:
                db.execute("delete from settings where key=?", (k,))
            elif not db.execute("update settings set value=? where key=?", (v, k)).rowcount:
                db.execute("insert into settings(key,value) values(?,?)", (k, v))


def service_db(action, data=None):
    p = run("runuser", "-u", "xui-personal", "--", "python3", "-I", str(APP / "domain.py"),
            "--db", action, input=json.dumps(data), stdout=subprocess.PIPE, text=True)
    return json.loads(p.stdout)


def atomic(path, data, mode, gid=0):
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            os.fchown(f.fileno(), 0, gid)
            os.fchmod(f.fileno(), mode)
        os.replace(name, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(name)


def certificate(domain):
    line = Path("/etc/letsencrypt/live") / domain
    cert, key = line / "fullchain.pem", line / "privkey.pem"
    if not (cert.is_file() and key.is_file()):
        socket.getaddrinfo(domain, 80)
        if not shutil.which("certbot"):
            if shutil.which("apt-get"):
                run("apt-get", "update")
                run("apt-get", "install", "-y", "certbot", env=dict(os.environ, DEBIAN_FRONTEND="noninteractive"))
            elif shutil.which("dnf"):
                run("dnf", "install", "-y", "certbot")
            else:
                raise ValueError("请先通过系统软件源安装 certbot。")
        print("正在验证域名；请确保 DNS 指向本机、TCP 80 可从公网访问且未被其他服务占用。", flush=True)
        run("certbot", "certonly", "--standalone", "--non-interactive", "--agree-tos",
            "--register-unsafely-without-email", "--cert-name", domain, "-d", domain)
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(str(cert), str(key))
    return cert.read_bytes(), key.read_bytes()


def probe(domain, listeners):
    ctx = ssl.create_default_context()
    for host, port in listeners:
        deadline = time.monotonic() + 15
        while True:
            try:
                with socket.create_connection((host, port), timeout=2) as tcp:
                    with ctx.wrap_socket(tcp, server_hostname=domain):
                        break
            except ssl.SSLCertVerificationError:
                raise
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.4)


@contextlib.contextmanager
def switch_lock():
    import fcntl
    with (STATE / ".domain.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def tls_directory(tls):
    import grp
    tls.mkdir(mode=0o750, exist_ok=True)
    gid = grp.getgrnam("xui-personal").gr_gid
    os.chown(tls, 0, gid)
    os.chmod(tls, 0o750)
    return gid


def bind(domain):
    domain = domain_name(domain)
    if not all(p.is_file() for p in (STATE / "configured", STATE / ".personal-v1", APP / ".personal-v1")):
        raise ValueError("未找到已配置的自用版面板。")
    if HOOK.is_symlink() or (HOOK.exists() and MARK not in HOOK.read_text().splitlines()[:2]):
        raise ValueError("证书续期目录已有同名文件，未修改。")
    run("systemctl", "is-active", "--quiet", UNIT)
    cert, key = certificate(domain)  # Do not stop an existing panel for an ACME failure.
    with switch_lock():
        tls = STATE / "tls"
        gid = tls_directory(tls)
        HOOK.parent.mkdir(parents=True, exist_ok=True)
        files = {tls / "fullchain.pem": (cert, 0o640, gid), tls / "privkey.pem": (key, 0o640, gid),
                 STATE / "domain": ((domain + "\n").encode(), 0o600, 0),
                 HOOK: (HOOK_BODY.encode(), 0o755, 0)}
        access = STATE / "access.txt"
        old_access = access.read_text(encoding="utf-8")
        old = {}
        for path in [*files, access]:
            if path.is_symlink():
                raise ValueError("拒绝修改符号链接：" + str(path))
            st = path.stat() if path.exists() else None
            old[path] = (path.read_bytes(), st.st_mode & 0o777, st.st_gid) if st else None
        before = None
        run("systemctl", "stop", UNIT)
        try:
            info = service_db("read")
            before = info["before"]
            port, base = info["port"], info["path"]
            if not base.startswith("/") or "\n" in base or "\r" in base:
                raise ValueError("面板入口路径异常")
            url = f"https://{domain}:{port}{base}"
            lines = [s for s in old_access.splitlines()
                     if not s.startswith(("面板地址：", "先在自己电脑建立 SSH 隧道：", "订阅端口："))]
            files[access] = (("\n".join(["面板地址：" + url, *lines, f"订阅端口：{info['subPort']}"]) + "\n").encode(), 0o600, 0)
            for path, vals in files.items():
                atomic(path, *vals)
            service_db("write", dict(zip(KEYS, ["0.0.0.0", domain, str(tls/"fullchain.pem"),
                                                str(tls/"privkey.pem"), domain, str(tls/"fullchain.pem"),
                                                str(tls/"privkey.pem")])))
            run("systemctl", "start", UNIT)
            listeners = [("127.0.0.1", port)]
            if info["subEnabled"]:
                host = info["subListen"]
                listeners.append(({"": "127.0.0.1", "0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host), info["subPort"]))
            probe(domain, listeners)
        except BaseException:
            print("域名切换未完成，正在恢复原配置。", file=sys.stderr)
            run("systemctl", "stop", UNIT)
            for path, saved in old.items():
                if saved is None:
                    with contextlib.suppress(FileNotFoundError):
                        path.unlink()
                else:
                    atomic(path, *saved)
            if before is not None:
                service_db("write", before)
            run("systemctl", "start", UNIT)
            raise
    print(f"绑定成功，面板地址：{url}\n请按需放行面板 TCP {port}（建议限自己的 IP）。")
    if info["subEnabled"]:
        print(f"订阅 TCP 端口：{info['subPort']}。请从面板重新复制订阅地址。")
    if info["customURI"]:
        print("你已有手动指定的订阅 URL，已保留；如需更换，请在订阅设置中修改。")


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["--db"] and os.geteuid() != 0:
            uri = (STATE / "db" / "x-ui.db").as_uri() + "?mode=rw"
            with sqlite3.connect(uri, uri=True) as conn:
                print(json.dumps(db_step(conn, sys.argv[2], json.load(sys.stdin))))
        elif len(sys.argv) == 2 and os.geteuid() == 0:
            def interrupted(*_):
                raise SystemExit("域名切换中断")
            signal.signal(signal.SIGTERM, interrupted)
            bind(sys.argv[1])
        else:
            sys.exit("请运行 sudo 3-xui，然后选择绑定域名。")
    except (OSError, ValueError, subprocess.CalledProcessError, sqlite3.Error) as exc:
        sys.exit("未完成：" + str(exc))
