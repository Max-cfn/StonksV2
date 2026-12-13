"""Create app icons without a raster dependency."""
import zlib,struct
from pathlib import Path

def chunk(tag,body):
    return struct.pack('!I',len(body))+tag+body+struct.pack('!I',zlib.crc32(tag+body))
def icon(n):
    def pixel(x,y):
        for a,b in [(12,33),(27,22),(42,26)]:
            if a<=x<a+10 and b-(x-a)*.6<=y<47:
                return bytes.fromhex('bbf676')
        return bytes.fromhex('192d28')
    raw=b''.join(b'\0'+b''.join(pixel(x*64/n,y*64/n) for x in range(n)) for y in range(n))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!IIBBBBB',n,n,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b'')

if __name__=='__main__':
    Path('public/icon.png').write_bytes(icon(192))
    Path('public/icon512.png').write_bytes(icon(512))
