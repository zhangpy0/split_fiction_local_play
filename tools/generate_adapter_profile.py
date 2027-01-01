"""Generate the exact-build ABI profile and entry signatures from disk."""
import json,struct
from audit_static import PE,GAME,ROOT,sha
from replay_native import EXPECTED_SHA
def main():
 p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe')
 if sha(p.path)!=EXPECTED_SHA:raise SystemExit('Unsupported executable build')
 rvas={'key_from_codes':0x2e91fb0,'key_assign':0x2e8fa10,'key_details':0x2e90e60,'key_destroy':0x2e6a620,
 'input_key':0xb180930,'input_axis':0xb17eda0,'reset':0xb17cf00,'tick':0xb17e070,
 'key_manager_global':0xf966d10,'component_vtable':0xe635440,'identity_vtable':0xe6803d0,
 'tick_slot':0xe635860,'object_serial_allocate':0x2e310b0,
 'objects_chunks':0xf628850,'objects_count':0xf628864,'object_reject_mask':0xf52ca60,'frame_number':0xf52b0b8,
 'raw_register_iat':0xccfb1b8,'component_world':0x3c2b620,'component_control':0x54a15a0,
 'viewport_vtable':0xe6e40a0,'frame_wrapper':0x70977e0,'pause_wrapper':0x6f6e7b0,
 'gi_vtable':0xe627db0,'menu_identity':0xb1e5ba0,'menu_sign_in':0xb1e5f00,
 'menu_signed_in':0xb1e5d80,'menu_profile_loaded':0xb1fe220,'menu_load_profile':0xb1fa190,
 'menu_join':0xb19f590,'menu_select':0xb19f740,'menu_ready':0xb19f860,
 'console_manager_singleton':0xf8dc898,'fname_from_wide':0x2bfedc0}
 globals_at={'mouse_x':0x2e6c984,'mouse_y':0x2e6cb43,'wheel_axis':0x2e6cf36,'scroll_up':0x2e6d0f5,
 'scroll_down':0x2e6d2b4,'mouse_left':0x2e6d480,'mouse_right':0x2e6d659,'mouse_middle':0x2e6d825,
 'mouse_thumb1':0x2e6d9f6,'mouse_thumb2':0x2e6dbc7}
 for name,at in globals_at.items():
  assert p.read(at,3)==b'\x48\x8d\x15'
  rvas[name]=at+7+struct.unpack('<i',p.read(at+3,4))[0]
 entries=['key_from_codes','key_assign','key_details','key_destroy','input_key','input_axis','reset','tick','object_serial_allocate','menu_identity','menu_sign_in','menu_signed_in','menu_profile_loaded','menu_load_profile','menu_join','menu_select','menu_ready']
 signatures=[{'name':n,'rva':rvas[n],'bytes':p.read(rvas[n],16).hex()} for n in entries]
 doc={'exe_sha256':EXPECTED_SHA,'timestamp':p.timestamp,'image_size':p.size,'rvas':rvas,'signatures':signatures,
 'note':'Addresses only apply to exact hashed EXE. No native loader or process was used.'}
 (ROOT/'reports/adapter_profile.json').write_text(json.dumps(doc,indent=2)+'\n')
 out=['#pragma once','#include <cstdint>','namespace sf::profile {',
 f'inline constexpr char sha256[]="{EXPECTED_SHA}";',
 f'inline constexpr std::uint32_t timestamp=0x{p.timestamp:x}, image_size=0x{p.size:x};']
 out += [f'inline constexpr std::uintptr_t {n}=0x{r:x};' for n,r in rvas.items()]
 out+=['struct Signature {std::uintptr_t rva; unsigned char bytes[16];};','inline constexpr Signature signatures[]={']
 for row in signatures:out.append('{0x%x,{%s}},'%(row['rva'],','.join('0x'+row['bytes'][i:i+2] for i in range(0,32,2))))
 out+=['};','}']
 (ROOT/'generated').mkdir(exist_ok=True)
 (ROOT/'generated/retail_profile.hpp').write_text('\n'.join(out)+'\n')
 print('Generated exact-build adapter profile')
if __name__=='__main__':main()
