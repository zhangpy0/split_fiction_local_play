"""Read-only static evidence collector. Never opens or launches a game process."""
import argparse, bisect, hashlib, json, os, re, struct
from pathlib import Path
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[1]
GAME=Path(os.environ.get('SPLIT_FICTION_GAME_ROOT','E:/SteamLibrary/steamapps/common/Split Fiction'))

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

class PE:
    def __init__(self,path):
        self.path=Path(path);self.data=self.path.read_bytes();d=self.data
        nt=struct.unpack_from('<I',d,0x3c)[0]
        assert d[:2]==b'MZ' and d[nt:nt+4]==b'PE\0\0'
        self.machine,n,self.timestamp=struct.unpack_from('<HHI',d,nt+4)
        opt=nt+24;assert struct.unpack_from('<H',d,opt)[0]==0x20b
        self.base=struct.unpack_from('<Q',d,opt+24)[0];self.size=struct.unpack_from('<I',d,opt+56)[0]
        self.entry=struct.unpack_from('<I',d,opt+16)[0]
        self.directories=[struct.unpack_from('<II',d,opt+112+i*8) for i in range(16)]
        table=opt+struct.unpack_from('<H',d,nt+20)[0];self.sections=[]
        for i in range(n):
            off=table+i*40;name=d[off:off+8].rstrip(b'\0').decode('ascii','replace')
            vs,rva,rs,raw=struct.unpack_from('<IIII',d,off+8);flags=struct.unpack_from('<I',d,off+36)[0]
            self.sections.append(dict(name=name,rva=rva,virtual_size=vs,raw=raw,raw_size=rs,flags=hex(flags),executable=bool(flags&0x20000000)))
        rva,size=self.directories[3];self.functions=list(struct.iter_unpack('<III',self.read(rva,size)))
        self.starts=[x[0] for x in self.functions]
    def offset(self,rva):
        for s in self.sections:
            if s['rva']<=rva<s['rva']+s['raw_size']:return s['raw']+rva-s['rva']
        raise ValueError(hex(rva))
    def rva(self,off):
        for s in self.sections:
            if s['raw']<=off<s['raw']+s['raw_size']:return s['rva']+off-s['raw']
        return None
    def read(self,rva,size):
        off=self.offset(rva);return self.data[off:off+size]
    def string(self,rva):
        off=self.offset(rva);return self.data[off:self.data.index(b'\0',off)].decode('ascii','replace')
    def function(self,rva):
        i=bisect.bisect_right(self.starts,rva)-1
        return self.functions[i] if i>=0 and rva<self.functions[i][1] else None
    def imports(self):
        result=[];rva,_=self.directories[1]
        if not rva:return result
        for i in range(1000):
            oft,_,_,name,ft=struct.unpack('<IIIII',self.read(rva+i*20,20))
            if not name:break
            dll=self.string(name)
            for j in range(10000):
                item=struct.unpack('<Q',self.read((oft or ft)+j*8,8))[0]
                if not item:break
                symbol='#'+str(item&0xffff) if item>>63 else self.string(item+2)
                result.append(dict(dll=dll,symbol=symbol,iat_rva=ft+j*8))
        return result
    def find(self,text):
        result=[]
        for enc in ['ascii','utf-16le']:
            pattern=text.encode(enc);at=0
            while True:
                off=self.data.find(pattern,at)
                if off<0:break
                rva=self.rva(off)
                if rva is not None:result.append(dict(encoding=enc,offset=off,rva=rva))
                at=off+len(pattern)
                if len(result)>=100:break
        return result

def cache_strings(data):
    out=[]
    for m in re.finditer(rb'[\x20-\x7e]{2,2048}\x00',data):
        off=m.start();raw=m.group()
        if off>=4 and struct.unpack_from('<i',data,off-4)[0]==len(raw):
            out.append(dict(offset=off,text=raw[:-1].decode('ascii')))
    return out

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--game-root',type=Path,default=GAME);args=parser.parse_args()
    game=args.game_root;out=ROOT/'reports';out.mkdir(exist_ok=True)
    files=list(game.rglob('*'));files=[p for p in files if p.is_file()]
    counts={}
    for p in files:counts[p.suffix.lower()]=counts.get(p.suffix.lower(),0)+1
    selected=['Split/Binaries/Win64/SplitFiction.exe','Split/Script/Binds.Cache','Split/Script/Binds.Cache.Headers','Split/Script/PrecompiledScript.Cache','Split/steam_appid.txt']
    artifacts={x:{'size':(game/x).stat().st_size,'sha256':sha(game/x)} for x in selected}
    pe=PE(game/selected[0]);imports=pe.imports()
    debug=[];rva,size=pe.directories[6]
    for offset in range(0,size,28):
        row=struct.unpack('<IIHHIIII',pe.read(rva+offset,28));kind,length,_,pointer=row[4:]
        raw=pe.data[pointer:pointer+length]
        if kind==2 and raw.startswith(b'RSDS'):debug.append({'kind':'RSDS','guid_hex':raw[4:20].hex(),'age':struct.unpack_from('<I',raw,20)[0],'pdb':raw[24:].rstrip(b'\0').decode('utf8','replace')})
    terms=['HazeViewportClient','HazeInputComponent','HazePlayerIdentity','GetControllerType','NetSyncControlType','InputKey','InputAxis','ResetAllInput','OnInputTakenFromController','KeyboardInputDevice','as-ignore-precompiled-data','Haze.SendAllInputToBothPlayers','FInputKeyEventArgs','FInputDeviceId','GetLocalIdentityAssociatedWithInputDevice','GetKeyFromCodes','5.2.','5.3.','5.4.','5.5.','++UE5','HazeInput','RegisterRawInputDevices']
    strings={t:pe.find(t) for t in terms}
    evidence={'created_utc':datetime.now(timezone.utc).isoformat(),'scope':'disk only; no process access; no game file writes','game_root':str(game),'file_count':len(files),'extensions':counts,'artifacts':artifacts,'pe':{'machine':hex(pe.machine),'preferred_base':hex(pe.base),'size_of_image':hex(pe.size),'entry_rva':hex(pe.entry),'timestamp':pe.timestamp,'sections':pe.sections,'runtime_function_count':len(pe.functions),'debug':debug},'imports':imports,'string_locations':strings}
    (out/'binary_inventory.json').write_text(json.dumps(evidence,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    cache=cache_strings((game/'Split/Script/Binds.Cache').read_bytes())
    (out/'binds_strings.json').write_text(json.dumps(cache,indent=2)+'\n')
    interesting=re.compile(r'HazeInput|HazeViewport|HazePlayerIdentity|FInputDeviceId|HazeLobby|InputKey|InputAxis|KeyboardInputDevice|AllocateNewInputDeviceId|GetLocalIdentityAssociatedWithInputDevice|PressKey|InjectInput|InputDeviceMapper|HazePlayerControllerType|SaveGameToSlot|ParseParamValue|GetSingleton')
    hits=[(i,x) for i,x in enumerate(cache) if interesting.search(x['text'])]
    rows=[]
    for i,row in hits:
        rows.append({'index':i,**row})
    (out/'binds_candidates.json').write_text(json.dumps(rows,indent=2)+'\n')
    header=cache_strings((game/'Split/Script/Binds.Cache.Headers').read_bytes())
    related=[]
    for i,row in enumerate(header):
        if re.search(r'HazeInput|HazeViewport|HazePlayerIdentity|InputDevice|HazeLobby',row['text']):related.append(header[max(0,i-1):i+2])
    (out/'header_candidates.json').write_text(json.dumps(related,indent=2)+'\n')
    print(json.dumps({'artifacts':artifacts,'pe':evidence['pe'],'imports_selected':[x for x in imports if re.search(r'RawInput|XInput|DirectInput|GameInput',x['symbol'])],'strings_selected':{k:v for k,v in strings.items() if k in ['HazeViewportClient','as-ignore-precompiled-data','++UE5']},'cache_string_count':len(cache),'cache_candidate_count':len(rows)},indent=2))
if __name__=='__main__':main()
