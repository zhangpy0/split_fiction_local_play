"""Write a local immutable device packet from four explicit Raw Input paths."""
import argparse,json,struct
from pathlib import Path
from live_support import atomic_write
ROOT=Path(__file__).resolve().parents[1]
def encode(paths):
 if not isinstance(paths,list) or any(not isinstance(p,str) for p in paths):raise ValueError('paths must be strings')
 if len(paths)!=4 or len(set(p.casefold() for p in paths))!=4:raise ValueError('four distinct paths required')
 out=bytearray(struct.pack('<II',1,4))
 for p in paths:
  if len(p)<5 or not p.startswith('\\\\?\\') or any(ord(c)<32 or ord(c)>0xffff or 0xd800<=ord(c)<=0xdfff for c in p):raise ValueError('invalid device path')
  raw=p.encode('utf-16le')
  if len(raw)>2046:raise ValueError('path too long')
  out+=raw+b'\0'*(2048-len(raw))
 return bytes(out)
def main():
 parser=argparse.ArgumentParser();parser.add_argument('json',type=Path);parser.add_argument('--out',type=Path,default=ROOT/'config/devices.bin');a=parser.parse_args()
 obj=json.loads(a.json.read_text(encoding='utf8'));paths=[obj[k] for k in ['keyboard0','mouse0','keyboard1','mouse1']]
 packet=encode(paths);a.out.parent.mkdir(parents=True,exist_ok=True);atomic_write(a.out,packet)
 print(str(a.out.resolve()))
if __name__=='__main__':main()
