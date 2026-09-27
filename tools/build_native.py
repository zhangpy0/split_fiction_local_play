"""Build/test the offline native prototype. Never opens any game process."""
import hashlib,json,os,subprocess,sys,shutil
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
def invoke(args,env=None):
 p=subprocess.run([str(a) for a in args],cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf8',errors='replace',timeout=60)
 if p.returncode:raise RuntimeError(p.stdout+'\n'+p.stderr)
 return p.stdout
def environment():
 locator=Path(os.environ.get('ProgramFiles(x86)',r'C:\Program Files (x86)'))/'Microsoft Visual Studio/Installer/vswhere.exe'
 install=invoke([locator,'-latest','-products','*','-requires','Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-property','installationPath']).strip()
 if not install:raise RuntimeError('MSVC x64 Build Tools not found by vswhere; check installation and standard Windows ProgramData environment')
 vc=Path(install)/'VC/Auxiliary/Build/vcvarsall.bat'
 if not vc.is_file() or any(c in str(vc) for c in '"%!?^&|<>\r\n'):raise RuntimeError('MSVC x64 Build Tools required')
 env=dict(os.environ);env['SF_VCVARS_SCRIPT']=str(vc)
 command='"'+str(Path(os.environ['SystemRoot'])/'System32/cmd.exe')+'" /d /u /s /c "call "%SF_VCVARS_SCRIPT%" x64 >nul && set"'
 result=subprocess.run(command,env=env,capture_output=True,timeout=60)
 if result.returncode:raise RuntimeError('vcvarsall failed')
 env={}
 for line in result.stdout.decode('utf-16-le').splitlines():
  key,sep,value=line.partition('=')
  if sep and key and not key.startswith('='):env[key.upper()]=value
 for key in ['CL','_CL_','LINK','_LINK_','SF_VCVARS_SCRIPT']:env.pop(key,None)
 env['VSLANG']='1033'
 if env.get('VSCMD_ARG_TGT_ARCH')!='x64':raise RuntimeError('Not x64 toolchain')
 return env
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 env=environment();build=ROOT/'build';build.mkdir(exist_ok=True)
 (ROOT/'reports').mkdir(exist_ok=True)
 # Signature generation always checks complete EXE hash.
 print(invoke([sys.executable,ROOT/'tools/generate_adapter_profile.py']).strip())
 compiler=shutil.which('cl.exe',path=env['PATH'])
 if not compiler:raise RuntimeError('cl.exe missing from vcvars environment')
 common=[compiler,'/nologo','/std:c++17','/O2','/EHsc','/MT','/W4','/WX','/utf-8','/I'+str(ROOT/'src'),'/I'+str(ROOT/'generated')]
 artifacts={}
 def compile(name,sources,shared=False,libs=()):
  obj=build/'obj'/name;obj.mkdir(parents=True,exist_ok=True)
  output=build/(name+('.dll' if shared else '.exe'))
  invoke(common+(['/LD'] if shared else [])+['/Fo'+str(obj)+os.sep,'/Fe'+str(output)]+[ROOT/p for p in sources]+
   ['/link','/INCREMENTAL:NO','/MACHINE:X64',*libs],env)
  data=output.read_bytes();import struct
  nt=struct.unpack_from('<I',data,0x3c)[0]
  if data[:2]!=b'MZ' or struct.unpack_from('<H',data,nt+4)[0]!=0x8664:raise RuntimeError('Not x64 PE')
  artifacts[output.name]={'sha256':digest(output),'bytes':len(data)}
  return output
 core=compile('check_core',['tests/check_core.cpp'])
 core_result=json.loads(invoke([core],env))
 adapter=compile('check_adapter',['tests/check_adapter.cpp','src/native_adapter.cpp'],libs=['user32.lib'])
 adapter_result=json.loads(invoke([adapter],env))
 registry=compile('check_registry',['tests/check_registry.cpp'])
 registry_result=json.loads(invoke([registry],env))
 dll=compile('sf_adapter',['src/adapter_exports.cpp','src/native_adapter.cpp'],shared=True,libs=['user32.lib'])
 compile('sf_input_probe',['src/input_probe.cpp'],libs=['user32.lib'])
 identify_test=compile('check_input_identification',['tests/check_input_identification.cpp'],libs=['user32.lib'])
 identify_result=json.loads(invoke([identify_test],env))
 smoke=compile('check_dll',['tests/check_dll.cpp'],libs=['user32.lib'])
 dll_result=json.loads(invoke([smoke,dll],env))
 gate=compile('check_gate',['tests/check_gate.cpp','src/tick_gate.cpp'],libs=['user32.lib'])
 gate_result=json.loads(invoke([gate],env))
 topo=compile('check_topology',['tests/check_topology.cpp'])
 topology_result=json.loads(invoke([topo],env))
 capture_test=compile('check_capture',['tests/check_capture.cpp','src/tick_gate.cpp'],libs=['user32.lib'])
 capture_result=json.loads(invoke([capture_test],env))
 runtime=compile('sf_runtime',['src/runtime_module.cpp','src/native_adapter.cpp','src/host_memory.cpp','src/tick_gate.cpp'],shared=True,libs=['user32.lib','bcrypt.lib'])
 host_test=compile('check_host',['tests/check_host.cpp'],libs=['user32.lib'])
 host_result=json.loads(invoke([host_test,runtime],env))
 menu_test=compile('check_menu',['tests/check_menu.cpp'])
 menu_result=json.loads(invoke([menu_test],env))
 integration_test=compile('check_host_integration',['tests/check_host_integration.cpp','src/native_adapter.cpp','src/host_memory.cpp','src/tick_gate.cpp'],libs=['user32.lib','bcrypt.lib'])
 integration_result=json.loads(invoke([integration_test],env))
 observe_result=json.loads(invoke([integration_test,'observe-detach'],env))
 menu_pump_result=json.loads(invoke([integration_test,'menu-pump'],env))
 native_menu_result=json.loads(invoke([integration_test,'native-menu'],env))
 export_test=compile('check_exports',['tests/check_exports.cpp'],libs=['user32.lib'])
 export_result=json.loads(invoke([export_test,runtime],env))
 compile('sf_control',['src/runtime_control.cpp','src/host_memory.cpp'],libs=['user32.lib','bcrypt.lib'])
 schedule=compile('emit_schedule',['tests/emit_schedule.cpp'])
 (ROOT/'reports/cpp_schedule.json').write_text(invoke([schedule],env))
 report={'created_utc':datetime.now(timezone.utc).isoformat(),'scope':'offline C++ fixtures and DLL load in fixture process; no game process','compiler':env.get('VCTOOLSVERSION'),'core':core_result,'adapter':adapter_result,'dll':dll_result,'registry':registry_result,'gate':gate_result,'topology':topology_result,'host':host_result,'capture':capture_result,'exports':export_result,'integration':integration_result,'observe_detach':observe_result,'menu':menu_result,'menu_pump':menu_pump_result,'native_menu':native_menu_result,'identification':identify_result,
 'toolchain':{'msvc':env.get('VCTOOLSVERSION'),'windows_sdk':env.get('WINDOWSSDKVERSION'),
              'compiler_sha256':digest(Path(compiler))},
 'build_scripts':{'tools/build_native.py':digest(Path(__file__)),
                  'tools/generate_adapter_profile.py':digest(ROOT/'tools/generate_adapter_profile.py')},
 'artifacts':artifacts,'sources':{str(p.relative_to(ROOT)).replace('\\','/'):digest(p) for folder in ['src','tests','generated'] for p in sorted((ROOT/folder).rglob('*')) if p.is_file()}}
 (ROOT/'reports/native_build.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({k:report[k] for k in ['compiler','core','adapter','dll','registry','gate','topology','host','capture','exports','integration','observe_detach','menu','menu_pump','native_menu','identification','artifacts']},indent=2))
if __name__=='__main__':main()
