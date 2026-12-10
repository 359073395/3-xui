"""Assemble a Linux release from a locally built panel and the pinned official Xray zip."""
from pathlib import Path
import argparse, hashlib, io, tarfile, zipfile, struct

root=Path(__file__).resolve().parents[1]
cores={'amd64':('Xray-linux-64.zip','b651f7e1d9966ee2c1b1ee1bf8b52c72771824d3065dce96bbc8bcc19ed95f82',62),
       'arm64':('Xray-linux-arm64-v8a.zip','64ed6858982a7f5eb85d88b811089063bd4f17561f4c8f44e0f1dc8e6f6430be',183)}
def digest(b):return hashlib.sha256(b).hexdigest()
def run():
    p=argparse.ArgumentParser();p.add_argument('arch',choices=cores);p.add_argument('panel',type=Path);p.add_argument('core_zip',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();name,expected,machine=cores[a.arch]
    panel=a.panel.read_bytes()
    if panel[:6]!=b'\x7fELF\x02\x01' or struct.unpack_from('<H',panel,18)[0]!=machine:raise ValueError('Panel ELF does not match target architecture')
    raw=a.core_zip.read_bytes()
    if digest(raw)!=expected:raise ValueError('Official Xray zip checksum mismatch')
    files={'x-ui':panel,'LICENSE':(root/'LICENSE').read_bytes(),'使用说明.md':(root/'自用版说明.md').read_bytes()}
    for f in ['install.sh','menu.sh','domain.py','renew-cert.sh','3x-ui-personal.service','SOURCES.txt']:files[f]=(root/'personal'/f).read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for src,dst in [('xray','bin/xray-linux-'+a.arch),('geoip.dat','bin/geoip.dat'),('geosite.dat','bin/geosite.dat'),('LICENSE','Xray-LICENSE'),('README.md','Xray-README.md')]:
            files[dst]=z.read(src)
    files['SHA256SUMS']=''.join(f'{digest(b)}  {k}\n' for k,b in sorted(files.items())).encode()
    with tarfile.open(a.output,'w:gz',compresslevel=6) as t:
        for k,b in files.items():
            m=tarfile.TarInfo('3x-ui-personal/'+k);m.size=len(b);m.mode=0o755 if k=='x-ui' or k.startswith('bin/xray-') or k.endswith('.sh') else 0o644
            t.addfile(m,io.BytesIO(b))
if __name__=='__main__':run()
