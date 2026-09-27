"""Disk-only execution of bounded native instructions against synthetic memory.

No game process is opened. No DLL or EXE is loaded through the OS loader.
Axis/identity/type tests use original instructions without stubs. Modifier tests
stub only the pending-key collection insertion (explicitly logged), so they do
not establish full action publication or allocator/collection correctness.
"""
import json, struct, hashlib
from datetime import datetime, timezone
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86_const import X86_OP_MEM, X86_REG_RIP
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_MEM_UNMAPPED, UC_HOOK_CODE
from unicorn.x86_const import *
from audit_static import PE, ROOT, GAME, sha

EXPECTED_SHA='b5abb4d50776e557264b9436e842179d913b38263c8643eb943d04e8d04617d1'
ARENA=0x200000000; STACK=0x300000000; STOP=0x400000000
RANGES=[(0xb17eda0,0xb17ef8c),(0xb1a2790,0xb1a27ca),
        (0xb181160,0xb181172),(0xb181180,0xb18118d),(0x2a53a10,0x2a53a1a),
        (0xb180930,0xb180d4d),(0x557b020,0x557b083),(0x2e6a620,0x2e6a66d)]
class Replay:
    def __init__(self,pe):
        self.pe=pe;self.uc=Uc(UC_ARCH_X86,UC_MODE_64);self.pages=set();self.stub_calls=[];self.instructions=0
        self.uc.mem_map(ARENA,0x100000);self.uc.mem_map(STACK,0x100000);self.uc.mem_map(STOP,0x1000)
        self.uc.hook_add(UC_HOOK_MEM_UNMAPPED,self.unmapped)
        self.uc.hook_add(UC_HOOK_CODE,self.code)
    def load_page(self,address):
        page=address&~0xfff
        if page in self.pages:return
        rva=page-self.pe.base
        if not 0<=rva<self.pe.size:raise RuntimeError('Unexpected non-image memory '+hex(address))
        self.uc.mem_map(page,0x1000);self.pages.add(page)
        data=bytearray(0x1000)
        for sec in self.pe.sections:
            a=max(rva,sec['rva']);b=min(rva+0x1000,sec['rva']+sec['raw_size'])
            if a<b:
                off=sec['raw']+a-sec['rva'];data[a-rva:b-rva]=self.pe.data[off:off+b-a]
        self.uc.mem_write(page,bytes(data))
    def unmapped(self,uc,access,address,size,value,user):
        for p in range(address&~0xfff,((address+size-1)&~0xfff)+1,0x1000):self.load_page(p)
        return True
    def code(self,uc,address,size,user):
        rva=address-self.pe.base
        if rva==0x30ba3e0:
            # This helper would allocate/update a native collection. Record its
            # exact arguments but deliberately do not pretend to emulate it.
            pair=uc.reg_read(UC_X86_REG_R8);key,flag=self.unpack('<QQ',pair)
            self.stub_calls.append({'collection':hex(uc.reg_read(UC_X86_REG_RCX)),
                                    'key_name':hex(self.unpack('<Q',key)[0]),
                                    'pressed':self.unpack('<B',flag)[0]})
            rsp=uc.reg_read(UC_X86_REG_RSP);ret=self.unpack('<Q',rsp)[0]
            uc.reg_write(UC_X86_REG_RSP,rsp+8);uc.reg_write(UC_X86_REG_RIP,ret)
            return
        self.instructions+=1
        if not any(a<=rva<b for a,b in RANGES):raise RuntimeError('Unapproved instruction '+hex(rva))
    def write(self,addr,data):
        if self.pe.base<=addr<self.pe.base+self.pe.size:
            for p in range(addr&~0xfff,((addr+len(data)-1)&~0xfff)+1,0x1000):self.load_page(p)
        self.uc.mem_write(addr,data)
    def pack(self,fmt,addr,*args):self.write(addr,struct.pack(fmt,*args))
    def unpack(self,fmt,addr):return struct.unpack(fmt,self.uc.mem_read(addr,struct.calcsize(fmt)))
    def call(self,rva,rcx=0,rdx=0,r8=0,r9=0,delta=0.0,samples=0):
        rsp=STACK+0x80008
        self.pack('<Q',rsp,STOP);self.pack('<I',rsp+0x28,samples)
        for reg,val in [(UC_X86_REG_RSP,rsp),(UC_X86_REG_RCX,rcx),(UC_X86_REG_RDX,rdx),
                        (UC_X86_REG_R8,r8),(UC_X86_REG_R9,r9),(UC_X86_REG_RAX,0)]:self.uc.reg_write(reg,val)
        self.uc.reg_write(UC_X86_REG_XMM2,struct.unpack('<I',struct.pack('<f',delta))[0])
        self.uc.emu_start(self.pe.base+rva,STOP,count=10000)
        assert self.uc.reg_read(UC_X86_REG_RIP)==STOP,'instruction budget exhausted'
        return self.uc.reg_read(UC_X86_REG_RAX)&255

def main():
    exe=GAME/'Split/Binaries/Win64/SplitFiction.exe';digest=sha(exe)
    assert digest==EXPECTED_SHA,'Build mismatch: rederive addresses first'
    pe=PE(exe);m=Replay(pe);checks=[]
    def check(name,actual,expected,**extra):
        row={'name':name,'actual':actual,'expected':expected,'passed':actual==expected,**extra};checks.append(row)
        assert row['passed'],row
    ident=ARENA+0x1000
    cases=[('inactive',0,0,0,0,0),('keyboard_latest',1,0,36,0,1),
           ('first_gamepad_range',1,0,0,1,2),('second_gamepad_range',1,0,0,18,3),
           ('third_gamepad_range',1,0,0,36,4),('old_minus_one_is_not_keyboard',1,0,0,-1,2),
           ('primary_mode_keyboard',1,1,0,36,1),('primary_mode_gamepad',1,1,1,0,2),
           ('forced_keyboard_mode',1,2,36,36,1)]
    for name,active,mode,primary,latest,want in cases:
        m.pack('<BB',ident+0x30,active,mode);m.pack('<ii',ident+0x34,primary,latest)
        check(name,m.call(0xb1a2790,ident),want,scope='native instructions; synthetic identity')
    out=ARENA+0x1100;m.pack('<I',out,0xffffffff);m.call(0x2a53a10,out)
    check('KeyboardInputDevice_getter',m.unpack('<I',out)[0],0)
    components=[ARENA+0x10000,ARENA+0x20000]
    for i,c in enumerate(components):
        m.pack('<BB',c+0xd8,0x55,0xaa);m.pack('<BB',c+0x120,0,0)
        check('component_default_type_'+str(i),m.call(0xb181160,c),2)
    m.call(0xb181180,components[1],1)
    check('P2_keyboard_type_and_sync',list(m.unpack('<BB',components[1]+0x120)),[1,1])
    check('P1_type_unmodified',list(m.unpack('<BB',components[0]+0x120)),[0,0])
    check('old_offsets_untouched',list(m.unpack('<BB',components[1]+0xd8)),[0x55,0xaa])
    check('P2_type_getter',m.call(0xb181160,components[1]),1)
    # Disable per-player input inversion in synthetic image data.
    for rva in [0xfb8d5fc,0xfb8d5f8]:m.pack('<I',pe.base+rva,0)
    fname=0x12340056;key=ARENA+0x30000;refs=ARENA+0x30100
    m.pack('<QQQ',key,fname,0,refs);m.pack('<II',refs+8,100,10)
    entries=[ARENA+0x40000,ARENA+0x41000]
    for c,e in zip(components,entries):
        m.pack('<Q',c+0x1e8,e);m.pack('<I',c+0x1f0,1);m.pack('<I',c+0x21c,0)
        m.pack('<i',c+0x220,0);m.pack('<Q',c+0x228,0);m.pack('<I',c+0x230,1)
        m.pack('<Q',e,fname);m.pack('<fi',e+0x4c,0.0,0);m.pack('<i',e+0x60,-1)
    events=[(0,3.5,2),(1,-7.0,1),(0,0.0,1),(1,2.0,3)]
    for i,(player,delta,samples) in enumerate(events):
        check('axis_return_'+str(i),m.call(0xb17eda0,components[player],key,delta=delta,samples=samples),1)
    check('P1_axis_independent',list(m.unpack('<fi',entries[0]+0x4c)),[3.5,3])
    check('P2_axis_independent',list(m.unpack('<fi',entries[1]+0x4c)),[-5.0,4])
    check('axis_owned_key_releases',m.unpack('<I',refs+8)[0],96)
    m.pack('<Q',key,fname+1)
    check('axis_unknown_key_return',m.call(0xb17eda0,components[0],key,delta=88.0,samples=7),0)
    check('axis_unknown_key_no_mutation',list(m.unpack('<fi',entries[0]+0x4c)),[3.5,3])
    check('axis_unknown_key_released',m.unpack('<I',refs+8)[0],95)
    # Derive the eight EKeys name addresses directly from the modifier compares.
    md=Cs(CS_ARCH_X86,CS_MODE_64);md.detail=True;modifier_globals=[]
    for ins in md.disasm(pe.read(0xb1809be,0x85),pe.base+0xb1809be):
        for op in ins.operands:
            if ins.mnemonic=='cmp' and op.type==X86_OP_MEM and op.mem.base==X86_REG_RIP:
                modifier_globals.append(ins.address+ins.size+op.mem.disp)
    assert len(modifier_globals)==8
    for i,a in enumerate(modifier_globals):m.pack('<Q',a,0x70000000+i)
    for i in range(8):
        m.pack('<Q',key,0x70000000+i)
        m.call(0xb180930,components[1],key,r8=0,r9=0xa5)
        check('P2_modifier_press_'+str(i),m.unpack('<B',components[1]+0x328+i)[0],1)
        check('P1_modifier_isolation_'+str(i),m.unpack('<B',components[0]+0x328+i)[0],0)
        m.call(0xb180930,components[1],key,r8=1,r9=0x5a)
        check('P2_modifier_release_'+str(i),m.unpack('<B',components[1]+0x328+i)[0],0)
    check('modifier_collection_stub_calls',len(m.stub_calls),16)
    check('modifier_owned_key_releases',m.unpack('<I',refs+8)[0],79)
    check('modifier_pending_states',[x['pressed'] for x in m.stub_calls],[1,0]*8)
    check('modifier_pending_collection_is_P2',all(x['collection']==hex(components[1]+0x238) for x in m.stub_calls),True)
    before=len(m.stub_calls)
    check('repeat_event_not_accepted',m.call(0xb180930,components[1],key,r8=2),0)
    check('repeat_no_pending_mutation',len(m.stub_calls),before)
    check('repeat_owned_key_release',m.unpack('<I',refs+8)[0],78)
    result={'created_utc':datetime.now(timezone.utc).isoformat(),'exe_sha256':digest,
            'scope':'disk-only Unicorn; synthetic objects; no Windows loader or live process',
            'passed':all(x['passed'] for x in checks),'check_count':len(checks),
            'instructions_executed':m.instructions,'image_pages_mapped':len(m.pages),
            'checks':checks,'stubs':{'0x30ba3e0':{'purpose':'pending-key collection insert','calls':m.stub_calls}},
            'limitations':['Synthetic initialized FName/map/identity data, not real engine object construction.',
                           'Axis/identity/type have no helper stubs; modifier checks stub collection insertion.',
                           'No full action map, frame publication, allocation, last-ref destruction, unwind, UI, device enumeration or gameplay tested.',
                           'No live P2 identity/engagement or dual-device support established.']}
    (ROOT/'reports/native_replay.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ['passed','check_count','instructions_executed','image_pages_mapped']},indent=2))
if __name__=='__main__':main()
