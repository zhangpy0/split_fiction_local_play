"""Offline execution of Split Fiction input ingress, containers and frame publication.

This harness executes unmodified EXE instructions in Unicorn only. Engine objects,
maps, key names and settings are synthetic. World/settings access, platform modifier
query, optional console response, CRT memory and allocation are explicit boundaries.
No process, OS DLL loader, game file mutation or game launch is used.
"""
import collections, json, struct
from pathlib import Path
from datetime import datetime, timezone
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
from capstone.x86_const import X86_OP_MEM,X86_REG_RIP
from unicorn.x86_const import *
from replay_native import Replay,ARENA,STACK,STOP,EXPECTED_SHA
from audit_static import PE,GAME,ROOT,sha

KEY=101;OTHER_KEY=116;CTRL=102;MOUSE_X=2;MOUSE_Y=3;MOVE=105
ACTION=201;ATTR_X=301;ATTR_Y=302;ATTR_MOVE=303
class Pipeline(Replay):
    def __init__(self,pe,keyboard_role=0):
        self.handlers={};self.visited=collections.Counter();self.boundaries=collections.Counter()
        self.recent=collections.deque(maxlen=20);self.trace=[];self.allocations={};self.cursor=ARENA+0x10000;self.freed=set()
        self.frame_index=0;self.elapsed=0.0;self.keyboard_role=keyboard_role;self.control=[0,0];self.console_consumes=False
        super().__init__(pe)
        self.uc.mem_map(ARENA+0x100000,0xf00000)
        self.prepare()
    def alloc(self,n,alignment=16):
        p=(self.cursor+alignment-1)&-alignment;self.cursor=p+max(n,16)
        assert self.cursor<ARENA+0x1000000
        self.allocations[p]=n;return p
    def w(self,p,fmt,*v):self.pack('<'+fmt,p,*v)
    def r(self,p,fmt):
        if self.pe.base<=p<self.pe.base+self.pe.size:
            for page in range(p&~0xfff,((p+struct.calcsize('<'+fmt)-1)&~0xfff)+1,0x1000):self.load_page(page)
        return self.unpack('<'+fmt,p)[0]
    def reg(self,name):return self.uc.reg_read(globals()['UC_X86_REG_'+name])
    def ret(self,value=0):
        sp=self.reg('RSP');target=self.r(sp,'Q')
        self.uc.reg_write(UC_X86_REG_RAX,value);self.uc.reg_write(UC_X86_REG_RSP,sp+8);self.uc.reg_write(UC_X86_REG_RIP,target)
    def boundary(self,rva,name,fn):self.handlers[self.pe.base+rva]=(name,fn)
    def stub(self,name,fn):
        p=self.alloc(16);self.write(p,b'\xc3');self.handlers[p]=(name,fn);return p
    def code(self,uc,address,size,user):
        self.recent.append(hex(address-self.pe.base))
        if address in self.handlers:
            name,fn=self.handlers[address];self.boundaries[name]+=1;fn();return
        rva=address-self.pe.base
        if not any(s['executable'] and s['rva']<=rva<s['rva']+s['virtual_size'] for s in self.pe.sections):
            raise RuntimeError('Unexpected code '+hex(address))
        self.instructions+=1;self.visited[rva]+=1
        if self.instructions>15000000:raise RuntimeError('total instruction budget')
    def invoke(self,rva,rcx=0,rdx=0,r8=0,r9=0,stack=(),xmm=None):
        sp=STACK+0x80008;self.write(sp-0x2000,b'\0'*0x2400);self.w(sp,'Q',STOP)
        for i,v in enumerate(stack):self.write(sp+0x28+i*8,v)
        for n,v in [('RSP',sp),('RCX',rcx),('RDX',rdx),('R8',r8),('R9',r9),('RAX',0)]:self.uc.reg_write(globals()['UC_X86_REG_'+n],v)
        for i in range(4):self.uc.reg_write(globals()['UC_X86_REG_XMM'+str(i)],0)
        for i,v in (xmm or {}).items():self.uc.reg_write(globals()['UC_X86_REG_XMM'+str(i)],struct.unpack('<I',struct.pack('<f',v))[0])
        self.uc.emu_start(self.pe.base+rva,STOP,count=2000000)
        if self.reg('RIP')!=STOP:raise RuntimeError('Invocation budget '+hex(rva))
        return self.reg('RAX')&255
    def memcpy(self):
        d,s,n=self.reg('RCX'),self.reg('RDX'),self.reg('R8')
        assert n<0x100000;self.write(d,bytes(self.uc.mem_read(s,n)));self.ret(d)
    def rip_target(self,rva):
        md=Cs(CS_ARCH_X86,CS_MODE_64);md.detail=True
        i=next(md.disasm(self.pe.read(rva,16),self.pe.base+rva))
        op=next(x for x in i.operands if x.type==X86_OP_MEM and x.mem.base==X86_REG_RIP)
        return i.address+i.size+op.mem.disp
    def map_init(self,c,names,stride,next_offset,key_details=False,capacity=64,buckets=16):
        e=self.alloc(capacity*stride);bs=self.alloc(buckets*4)
        self.w(c,'Qii',e,len(names),capacity)
        self.w(c+0x10,'I',(1<<len(names))-1);self.w(c+0x20,'Q',0)
        self.w(c+0x28,'ii',len(names),128);self.w(c+0x30,'ii',-1,0)
        self.write(bs,b'\xff'*(buckets*4));self.w(c+0x40,'Q',bs);self.w(c+0x48,'i',buckets)
        for i,name in enumerate(names):
            at=e+i*stride;self.w(at,'Q',name)
            if key_details:self.w(at+8,'QQ',self.details[name],self.ref)
            h=self.hash(name)&(buckets-1)
            self.w(at+next_offset,'i',self.r(bs+h*4,'i'));self.w(at+next_offset+4,'i',h);self.w(bs+h*4,'i',i)
        return e
    @staticmethod
    def hash(n):
        lo=n&0xffff;hi=(n&0xffffffff)>>16;upper=n>>32
        return ((lo+(hi<<3))*(1<<16)+hi+upper+(lo>>4)+lo)&0xffffffff
    def prepare(self):
        self.world=self.alloc(0x1000);self.gi=self.alloc(0x600);self.lobby=self.alloc(0x600)
        self.viewport=self.alloc(0x600);self.iface=self.viewport+0x28;self.scene=self.alloc(0x100)
        self.players=[self.alloc(0x700),self.alloc(0x700)]
        self.components=[self.alloc(0x400),self.alloc(0x400)]
        self.identities=[self.alloc(0x100),self.alloc(0x100)]
        self.ref=self.alloc(0x100);self.w(self.ref+8,'ii',10000,1)
        self.details={}
        for name in [KEY,OTHER_KEY,CTRL,MOUSE_X,MOUSE_Y,MOVE]:
            p=self.alloc(0x100);self.w(p+0x40,'BBB',0x28 if name in [MOUSE_X,MOUSE_Y] else 0,0,2 if name in [MOUSE_X,MOUSE_Y] else 0)
            self.details[name]=p
        self.tempkey=self.alloc(24);self.event=self.alloc(0x40)
        ivt=self.alloc(0x500);pvt=self.alloc(0x500);cvt=self.alloc(0x500);vvt=self.alloc(0x500)
        self.w(self.viewport,'Q',vvt)
        world_access=self.stub('synthetic_world_virtual',lambda:self.ret(self.world))
        local_control=self.stub('synthetic_control_virtual',lambda:self.ret(self.control[self.components.index(self.reg('RCX'))] if self.reg('RCX') in self.components else self.control[self.players.index(self.reg('RCX'))]))
        for vt in [pvt,cvt,vvt]:self.w(vt+0x188,'Q',world_access)
        for vt in [pvt,cvt]:self.w(vt+0x2a0,'Q',local_control)
        for slot,rva in [(0x2e0,0xb1a1e70),(0x308,0xb1a2790),(0x328,0xb1a2440),(0x330,0xb1a2450)]:self.w(ivt+slot,'Q',self.pe.base+rva)
        self.w(ivt+0x310,'Q',self.stub('synthetic_force_feedback_sink',lambda:self.ret(0)))
        member=self.alloc(0x40);players=self.alloc(0x20)
        self.w(self.gi+0x300,'Qii',players,2,2);self.w(self.gi+0x330,'Q',self.lobby)
        self.w(self.lobby+0x40,'Qii',member,2,2)
        self.binding_arrays=[];self.actions=[];self.axes=[];self.outputs=[];self.poll_contexts=[]
        self.poll_name=self.alloc(8);self.poll_output=self.alloc(16)
        for role,(p,c,ident) in enumerate(zip(self.players,self.components,self.identities)):
            self.w(p,'Q',pvt);self.w(p+0x3d0,'B',role);self.w(p+0x428,'Q',c)
            klass=self.alloc(0x100);self.w(klass+0xd4,'I',0x80);self.w(c+0x10,'Q',klass)
            self.w(c+0x124,'f',1000.0) # Defer reflected network type RPC in this offline fixture.
            self.w(c,'Q',cvt);self.w(c+0xe0,'Q',p);self.w(c+0x118,'Q',p);self.w(c+0x120,'BB',2,2)
            self.w(ident,'Q',ivt);self.w(ident+0x30,'BB',1,1)
            device=0 if role==self.keyboard_role else 1
            self.w(ident+0x34,'ii',device,device)
            self.w(self.lobby+0x28+role*8,'Q',ident);self.w(member+role*16,'Q',ident);self.w(players+role*8,'Q',p)
            context=self.alloc(0x100);record=self.alloc(0x200)
            self.w(context+0x80,'Q',record);self.w(record+0x138,'Q',c);self.poll_contexts.append(context)
            binding=self.map_init(c+0x128,[KEY,OTHER_KEY],0x30,0x28,True)
            barr=[]
            for i in range(2):
                b=self.alloc(0x30);self.w(b,'QB',ACTION,0);self.w(binding+i*0x30+0x18,'Qii',b,1,1);barr.append(b)
            self.binding_arrays.append(barr)
            a=self.map_init(c+0x188,[ACTION],0x1c,0x14);self.actions.append(a)
            self.w(c+0x1d8,'Qii',self.alloc(64*8),0,64)
            ax=self.map_init(c+0x1e8,[MOUSE_X,MOUSE_Y,MOVE],0x68,0x60,True);self.axes.append(ax)
            for i,attr in enumerate([ATTR_X,ATTR_Y,ATTR_MOVE]):
                b=self.alloc(0x38);self.w(b,'Qf',attr,1.0)
                self.w(ax+i*0x68+0x18,'Qii',b,1,1)
                self.w(ax+i*0x68+0x28,'fff',0.0,1.0,1.0);self.w(ax+i*0x68+0x38,'f',1.0)
            self.map_init(c+0x238,[],0x28,0x20,True)
            self.outputs.append(self.map_init(c+0x288,[ATTR_X,ATTR_Y,ATTR_MOVE],0x18,0x10))
        # Set only synthetic named EKeys globals referenced by the tested functions.
        for ins_rva,name in [(0xb180157,MOUSE_X),(0xb18022c,MOUSE_Y),(0xb17f51a,MOUSE_X),(0xb17f546,MOUSE_Y)]:
            a=self.rip_target(ins_rva);self.w(a,'QQQ',name,self.details[name],self.ref)
        md=Cs(CS_ARCH_X86,CS_MODE_64);md.detail=True
        mods=[]
        for i in md.disasm(self.pe.read(0xb1809be,0x85),self.pe.base+0xb1809be):
            for op in i.operands:
                if i.mnemonic=='cmp' and op.type==X86_OP_MEM and op.mem.base==X86_REG_RIP:mods.append(i.address+i.size+op.mem.disp)
        for idx,a in enumerate(mods):self.w(a,'Q',CTRL if idx==4 else 1000+idx)
        for r in [0xfb8d5fc,0xfb8d5f8,0xfb8d7b8]:self.w(self.pe.base+r,'I',0)
        self.w(self.pe.base+0xf510720,'Q',0x123456789abc)
        self.settings=self.alloc(0x800);settingsdata=self.alloc(0x300);self.w(self.settings+0x170,'Q',settingsdata)
        self.boundary(0x547a190,'synthetic_input_settings',lambda:self.ret(self.settings))
        self.boundary(0x5c2c550,'synthetic_reset_settings',lambda:self.ret(self.settings))
        def timescale():
            self.uc.reg_write(UC_X86_REG_XMM0,0x3f800000);self.ret(0)
        self.w(pvt+0x380,'Q',self.stub('synthetic_actor_timescale_one',timescale))
        for r in [0xb107b60,0x3c2b620,0x5264020]:self.boundary(r,'synthetic_world_accessor',lambda:self.ret(self.world))
        self.boundary(0xb107090,'synthetic_game_instance_accessor',lambda:self.ret(self.gi))
        for r in [0xcb87fa8,0xcb87fba]:self.boundary(r,'CRT_memcpy',self.memcpy)
        # Global debug state off, global modifiers zero. Do not bypass the actual viewport.
        dbg=self.alloc(0x100);dvt=self.alloc(0x100);self.w(dbg,'Q',dvt)
        self.w(dvt+0xa0,'Q',self.stub('synthetic_debug_disabled',lambda:self.ret(0)))
        self.w(self.rip_target(0xb2911db),'Q',dbg)
        app=self.alloc(0x100);avt=self.alloc(0x100);self.w(app,'Q',avt)
        def modifiers():
            self.w(self.reg('RDX'),'Q',0);self.ret(self.reg('RDX'))
        self.w(avt+0x58,'Q',self.stub('synthetic_global_modifiers_zero',modifiers));self.w(self.rip_target(0xb291238),'Q',app)
        allocator=self.alloc(0x100);allocvt=self.alloc(0x100);self.w(allocator,'Q',allocvt)
        def realloc():
            old,n=self.reg('RDX'),self.reg('R8')
            assert n<0x100000
            p=self.alloc(n) if n else 0
            if old:
                assert old in self.allocations and old not in self.freed,('unknown reallocation',hex(old))
                if p:self.write(p,bytes(self.uc.mem_read(old,min(n,self.allocations[old]))))
            if old:self.freed.add(old)
            self.ret(p)
        def free():
            p=self.reg('RDX');assert not p or (p in self.allocations and p not in self.freed)
            if p:self.freed.add(p)
            self.ret(0)
        self.w(allocvt+0x38,'Q',self.stub('synthetic_allocator_realloc',realloc))
        self.w(allocvt+0x48,'Q',self.stub('synthetic_allocator_free',free))
        self.w(allocvt+0x50,'Q',self.stub('synthetic_allocator_quantize',lambda:self.ret(self.reg('RDX'))))
        self.w(self.rip_target(0x2a61eeb),'Q',allocator)
        # Fixture names for native scalar-to-vector groups. First group uses X/Y,
        # the other groups are neutral. These are synthetic bindings, not retail asset data.
        self.vector_entries=[]
        group_ins=[(0xb17fb62,0xb17fb6c,0xb17fb73),(0xb17fb8c,0xb17fb97,0xb17fb9e),
                   (0xb17fbd9,0xb17fbe4,0xb17fbeb),(0xb17fbfb,0xb17fc06,0xb17fc0d)]
        for idx,(y,x,v) in enumerate(group_ins):
            self.w(self.rip_target(y),'Q',ATTR_Y if idx==0 else 310+idx*2+1)
            self.w(self.rip_target(x),'Q',ATTR_X if idx==0 else 310+idx*2)
            self.w(self.rip_target(v),'Q',401+idx)
        for ins in [0xb17fc1e,0xb17fc4c,0xb17fc8e,0xb17fcb8]:
            name=MOUSE_X if ins in [0xb17fc1e,0xb17fc8e] else MOUSE_Y
            self.w(self.rip_target(ins),'QQQ',name,self.details[name],self.ref)
        self.w(self.rip_target(0xb17fc76),'Q',405);self.w(self.rip_target(0xb17fce2),'Q',406)
        for c in self.components:self.vector_entries.append(self.map_init(c+0x2d8,list(range(401,407)),0x20,0x18))
        # Deliberately stop at the UE dispatch boundary, while preserving FKey release.
        self.boundary(0x5784160,'UE_base_key_sink',lambda:self.ret(0))
        def lower_axis():
            ref=self.r(self.reg('R9')+0x10,'Q')
            if ref:self.w(ref+8,'i',self.r(ref+8,'i')-1)
            self.ret(0)
        self.boundary(0x57847f0,'UE_base_axis_sink_release',lower_axis)
    def enable_console(self,consumes=True):
        console=self.alloc(0x100);vt=self.alloc(0x400);self.w(console,'Q',vt)
        def sink():
            k=self.reg('R8');ref=self.r(k+0x10,'Q')
            if ref:self.w(ref+8,'i',self.r(ref+8,'i')-1)
            self.ret(int(consumes))
        self.w(vt+0x3a8,'Q',self.stub('synthetic_console_key_response',sink))
        self.w(self.iface+0x18,'Q',console);self.w(self.scene+0x30,'B',1)
    def send(self,mode,role,key=KEY,event=0,delta=None,samples=1,device=None,raw=False):
        device=(0 if role==self.keyboard_role else 1) if device is None else device
        self.w(self.tempkey,'QQQ',key,self.details[key],self.ref)
        before=self.r(self.ref+8,'i')
        if mode=='R':
            if delta is None:
                self.w(self.event,'QiiQQQifB',self.scene,0,device,key,self.details[key],self.ref,event,1.0,0)
                result=self.invoke(0xb291010,self.iface,self.event)
            else:
                self.w(self.ref+8,'i',before+1)
                result=self.invoke(0xb290c30,self.iface,self.scene,device,self.tempkey,
                    [struct.pack('<f',delta),struct.pack('<f',1/60),struct.pack('<i',samples),b'\0'])
        else:
            # Minimal candidate adapter follows current viewport type/identity semantics.
            if self.control[role]==2:return False
            self.w(self.ref+8,'i',before+1)
            if delta is None:result=self.invoke(0xb180930,self.components[role],self.tempkey,event)
            else:result=self.invoke(0xb17eda0,self.components[role],self.tempkey,stack=[struct.pack('<i',samples)],xmm={2:delta})
            update=result and (delta is None or delta>self.r(self.rip_target(0xb290d96),'f'))
            # Exact exclusion names are read from the unmodified image globals.
            if delta is not None and key in [self.r(self.rip_target(r),'Q') for r in [0xb290e0f,0xb290e1c]]:update=False
            if update and not raw:
                self.invoke(0xb1a2440,self.identities[role],device)
                if not self.invoke(0xb1a2450,self.identities[role]):
                    typ=self.invoke(0xb1a2790,self.identities[role]);self.w(self.components[role]+0x120,'B',typ)
        self.trace.append({'mode':mode,'role':role,'key':key,'event':event,'delta':delta,'samples':samples,'handled':bool(result)})
        return bool(result)
    def frame(self,dt=1/60,full_tick=False):
        self.frame_index+=1;self.elapsed+=dt
        self.w(self.world+0x6c0,'d',self.elapsed);self.w(self.world+0x6d0,'d',self.frame_index*dt)
        self.w(self.rip_target(0xb1803d6),'d',dt)
        for c in self.components:
            if full_tick:self.invoke(0xb17e070,c,xmm={1:dt})
            else:
                self.invoke(0xb17ef90,c,xmm={1:dt});self.invoke(0xb180d50,c)
        return self.state()
    def poll(self,role):
        self.w(self.poll_name,'Q',ACTION)
        out={n:bool(self.invoke(r,self.poll_contexts[role],self.poll_name)) for n,r in [('held',0x6f001a0),('started',0x6f00270),('stopped',0x6f00340)]}
        self.w(self.poll_name,'Q',401)
        self.invoke(0x6f00730,self.poll_output,self.poll_contexts[role],self.poll_name)
        out['vector']=list(self.unpack('<dd',self.poll_output))
        return out
    def state(self):
        rows=[]
        for role,c in enumerate(self.components):
            book=c+0x238;e=self.r(book,'Q');count=self.r(book+8,'i');bitbase=self.r(book+0x20,'Q') or book+0x10
            held={str(self.r(e+i*0x28,'Q')):self.r(e+i*0x28+0x18,'B') for i in range(count) if self.r(bitbase+(i//32)*4,'I')&(1<<(i%32))}
            a=self.actions[role];ax=self.axes[role];o=self.outputs[role]
            rows.append({'native_poll':self.poll(role),'dirty_actions':self.r(c+0x1e0,'i'),'saved_identity_matches':self.r(c+0x350,'Q')==self.identities[role],'action':list(self.unpack('<BBB',a+8))+list(self.unpack('<ff',a+12)),'axis':[list(self.unpack('<fff',o+i*0x18+8))[:2] for i in range(3)],
                'vectors':[list(self.unpack('<dd',self.vector_entries[role]+i*0x20+8)) for i in range(6)],'axis_raw':[list(self.unpack('<fi',ax+i*0x68+0x4c)) for i in range(3)],
                'modifiers':list(self.uc.mem_read(c+0x328,8)),'held':held,
                'type':list(self.uc.mem_read(c+0x120,2)),'last_device':self.r(self.identities[role]+0x38,'i')})
        return rows

