// Exercise the exact production classifier and RAWINPUT dispatch with synthetic
// packets only. No game process, physical input generation or system hooks.
#define main input_probe_program_main
#include "../src/input_probe.cpp"
#undef main
#include <limits>
unsigned assertions=0;
void check(bool condition,const char* message) {
 if(!condition)throw std::runtime_error(message);
 ++assertions;
}
void tap(sf::InputIdentification& detector,size_t device) {
 detector.keyboard(device,'W',true);detector.keyboard(device,'W',false);
}
int main() {
 try {
  sf::InputIdentification keyboard(sf::IdentifyKind::Keyboard,3);
  keyboard.keyboard(0,VK_RETURN,true);keyboard.keyboard(0,VK_RETURN,false);
  check(keyboard.selected()==-1,"menu Enter must not identify");
  keyboard.keyboard(0,'W',false);
  check(keyboard.activity()[0].taps==0,"old release must not identify");
  keyboard.keyboard(0,'W',true);
  for(int i=0;i<20;++i)keyboard.keyboard(0,'W',true);
  check(keyboard.activity()[0].taps==0,"held key/repeat is not a tap");
  keyboard.keyboard(0,'W',false);
  check(keyboard.selected()==-1,"single tap insufficient");
  tap(keyboard,0);
  check(keyboard.selected()==0,"two complete W taps identify");
  keyboard.keyboard(1,'W',true,true);keyboard.keyboard(1,'W',false,true);
  check(keyboard.activity()[1].taps==0,"extended synthetic W ignored");
  tap(keyboard,9);
  check(keyboard.selected()==0,"unknown device ignored");
  keyboard.mouse(1,false,100,50);
  check(keyboard.activity()[1].motions==0,"wrong input type ignored");
  tap(keyboard,1);tap(keyboard,1);
  check(keyboard.selected()==-2,"multiple active keyboards rejected");

  sf::InputIdentification mouse(sf::IdentifyKind::Mouse,2);
  mouse.mouse(0,true,1000,1000);
  check(mouse.selected()==-1,"absolute mouse unsupported");
  mouse.mouse(0,false,0,0);
  check(mouse.activity()[0].motions==0,"button/zero packet not movement");
  for(int i=0;i<4;++i)mouse.mouse(0,false,1,1);
  check(mouse.selected()==-1,"tiny jitter rejected");
  mouse.mouse(0,false,40,-20);
  check(mouse.selected()==0,"relative intentional motion identifies");
  mouse.mouse(1,false,500,0);
  check(mouse.selected()==0,"single large noise packet rejected");
  for(int i=0;i<3;++i)mouse.mouse(1,false,-15,0);
  check(mouse.selected()==-2,"multiple moving mice rejected");
  sf::InputIdentification overflow(sf::IdentifyKind::Mouse,1);
  for(int i=0;i<4;++i)overflow.mouse(0,false,std::numeric_limits<std::int32_t>::min(),0);
  check(overflow.selected()==0 && overflow.activity()[0].distance==1000000,"extreme motion bounded without overflow");

  std::vector<Device> rows{{reinterpret_cast<HANDLE>(11),RIM_TYPEKEYBOARD,L"fixture"},
                           {reinterpret_cast<HANDLE>(22),RIM_TYPEMOUSE,L"fixture-mouse"}};
  IdentifyContext context(rows,sf::IdentifyKind::Keyboard);
  RAWINPUT raw{};raw.header.hDevice=rows[0].handle;raw.header.dwType=RIM_TYPEKEYBOARD;
  raw.data.keyboard.VKey='W';
  context.packet(raw,sizeof(RAWINPUTHEADER));
  check(context.evidence.activity()[0].taps==0,"truncated packet ignored");
  for(int i=0;i<2;++i) {
   raw.data.keyboard.Flags=0;context.packet(raw,sizeof raw);
   raw.data.keyboard.Flags=RI_KEY_BREAK;context.packet(raw,sizeof raw);
  }
  check(context.evidence.selected()==0,"production dispatcher counts keyboard taps");
  raw.header.hDevice=nullptr;
  raw.data.keyboard.Flags=0;context.packet(raw,sizeof raw);
  raw.data.keyboard.Flags=RI_KEY_BREAK;context.packet(raw,sizeof raw);
  check(context.evidence.activity()[0].taps==2,"null synthetic device ignored");
  IdentifyContext motion(rows,sf::IdentifyKind::Mouse);
  raw={};raw.header.hDevice=rows[1].handle;raw.header.dwType=RIM_TYPEMOUSE;
  raw.data.mouse.lLastX=20;
  for(int i=0;i<4;++i)motion.packet(raw,sizeof raw);
  check(motion.evidence.selected()==1,"production dispatcher uses actual handle index");
  raw.header.hDevice=rows[0].handle;
  for(int i=0;i<4;++i)motion.packet(raw,sizeof raw);
  check(motion.evidence.selected()==1,"mismatched device type ignored");
  raw.header.hDevice=rows[1].handle;raw.data.mouse.usFlags=MOUSE_MOVE_ABSOLUTE;
  auto samples=motion.evidence.activity()[1].motions;
  motion.packet(raw,sizeof raw);
  check(motion.evidence.activity()[1].motions==samples,"dispatcher preserves absolute rejection");
  check(utf8(L"test-device")==std::string("test-device"),"device path output");
  // Window userdata wiring and hotplug invalidation use the real Win32 callback.
  WNDCLASSW wc{};wc.hInstance=GetModuleHandleW(nullptr);wc.lpfnWndProc=identify_proc;wc.lpszClassName=L"SFIdentifyFixture";
  if(!RegisterClassW(&wc))throw std::runtime_error("fixture class");
  HWND window=CreateWindowW(wc.lpszClassName,L"",0,0,0,0,0,HWND_MESSAGE,nullptr,wc.hInstance,&motion);
  if(!window)throw std::runtime_error("fixture window");
  SendMessageW(window,WM_INPUT_DEVICE_CHANGE,GIDC_REMOVAL,reinterpret_cast<LPARAM>(rows[1].handle));
  check(motion.changed,"real callback records hotplug");
  DestroyWindow(window);UnregisterClassW(wc.lpszClassName,wc.hInstance);
  std::cout<<"{\"passed\":"<<assertions<<"}\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
