"""Offline controller export-image, bindings, and native host audit checks."""
import json,struct,subprocess
from pathlib import Path
from audit_static import ROOT,sha
from write_bindings import encode
from validate_live import choose
import sys
def main():
 checks=[]
 def check(name,b):assert b,name;checks.append(name)
 paths=[r'\\?\fixture-k0',r'\\?\fixture-m0',r'\\?\fixture-k1',r'\\?\fixture-m1']
 packet=encode(paths)
 check('binding packet exact ABI length',len(packet)==8200)
 check('binding header',struct.unpack('<II',packet[:8])==(1,4))
 check('binding UTF16 roundtrip',packet[8:2056].decode('utf-16le').rstrip('\0')==paths[0])
 for label,bad in [('duplicate',paths[:3]+[paths[0]]),('short',paths[:3]),('control',paths[:3]+['\\\\?\\a\n']),('non BMP',paths[:3]+['\\\\?\\😀'])]:
  try:encode(bad);rejected=False
  except ValueError:rejected=True
  check(label+' binding rejected',rejected)
 exe=ROOT/'build/sf_control.exe'
 result=subprocess.run([str(exe),'--help'],capture_output=True,text=True,timeout=10)
 check('controller help has no live operation',result.returncode==0 and 'no action by default' in result.stdout)
 result=subprocess.run([str(exe),'invalid'],capture_output=True,text=True,timeout=10)
 check('controller rejects implicit live request',result.returncode!=0)
 rows=[{'index':i,'type':'mouse' if i%2 else 'keyboard','path':path} for i,path in enumerate(paths)]
 check('device configuration preserves role order',list(choose(rows,[0,1,2,3]).values())==paths)
 for label,indexes in [('wrong type',[1,0,2,3]),('duplicate index',[0,1,0,3]),('absent index',[0,1,2,8])]:
  try:choose(rows,indexes);rejected=False
  except ValueError:rejected=True
  check(label+' selection rejected',rejected)
 result=subprocess.run([sys.executable,str(ROOT/'tools/validate_live.py'),'join'],capture_output=True,text=True,timeout=10)
 check('validation launcher rejects join without explicit live PID',result.returncode!=0)
 result=subprocess.run([str(ROOT/'build/sf_input_probe.exe'),'--json'],capture_output=True,text=True,encoding='utf8',timeout=10)
 actual=json.loads(result.stdout)
 check('real device enumeration JSON schema',result.returncode==0 and all(set(r)=={'index','type','path'} for r in actual))
 result=subprocess.run([str(ROOT/'build/sf_input_probe.exe'),'--watch','0x','1','2','3','1'],capture_output=True,text=True,timeout=10)
 check('probe rejects partial numeric arguments',result.returncode!=0)
 for args,label in [(['--identify','joystick','1'],'identify rejects unsupported type'),(['--identify','keyboard','0x'],'identify rejects partial duration')]:
  result=subprocess.run([str(ROOT/'build/sf_input_probe.exe'),*args],capture_output=True,text=True,timeout=10)
  check(label,result.returncode!=0)
 result=subprocess.run([str(ROOT/'build/sf_input_probe.exe'),'--identify','keyboard','1'],capture_output=True,text=True,encoding='utf8',timeout=10)
 identified=json.loads(result.stdout)
 check('real identify capture completes and removes registration',result.returncode==0 and identified['version']==1 and identified['type']=='keyboard' and identified['registrations_removed'] is True and identified['status'] in ['selected','timeout','ambiguous','devices_changed'])
 report={'scope':'controller help/rejection, packet encoding and standalone input identification; no game process opened','passed':len(checks),'checks':checks,
 'sources':{str(p.relative_to(ROOT)).replace('\\','/'):sha(p) for p in [exe,ROOT/'tools/check_controller.py',ROOT/'tools/write_bindings.py',ROOT/'tools/validate_live.py',ROOT/'tools/live_support.py',ROOT/'build/sf_input_probe.exe']}}
 (ROOT/'reports/controller_checks.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({'passed':len(checks)}))
if __name__=='__main__':main()
