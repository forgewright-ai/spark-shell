"""From a candidate checkout, run with python3 -I."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

def chunk(tag, body):
    return struct.pack('>I',len(body))+tag+body+struct.pack('>I',zlib.crc32(tag+body))

def png(w,h):
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))
            +chunk(b'IDAT',zlib.compress((b'\0'+bytes([255,0,0,128])*w)*h))+chunk(b'IEND',b''))

with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    f=root/'proof425.png'
    def lookup():
        return subprocess.run([sys.executable,'-I','lib/apps.py','--tray-icon','proof425',d],
                              env=dict(PATH=os.environ['PATH'],HOME=d,XDG_RUNTIME_DIR=d),check=True,
                              stdout=subprocess.PIPE,timeout=5).stdout
    for n in [1,32,128]:
        f.write_bytes(png(n,n))
        assert lookup()==bytes([n,n])+bytes([128,255,0,0])*(n*n)
    for data in [png(129,1),png(32,32)[:26],png(1,1)[:21],b'j'*262145]:
        f.write_bytes(data)
        assert not lookup()
    f.replace(root/'other')
    f.symlink_to(root/'other')
    (root/'other').write_bytes(png(1,1))
    assert not lookup()
    f.unlink()
    os.mkfifo(f)
    assert not lookup()
print('PNG PASS')
