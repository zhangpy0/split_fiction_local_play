using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

namespace SplitKbm {
    internal interface IGameTarget : IDisposable {
        int Pid {get;} long Started {get;} bool Alive {get;}
        void RequireAlive(); string RuntimePath(); bool Focus();
    }
    internal sealed class Target : IGameTarget {
        readonly Process process;
        readonly IntPtr handle;
        public int Pid {get;private set;}
        public long Started {get;private set;}
        internal readonly string Path;
        internal Target(Process p) {
            process=p;Pid=p.Id;
            try {
                handle=p.Handle;Started=p.StartTime.ToUniversalTime().Ticks;
                var text=new StringBuilder(32768);int length=text.Capacity;
                if(!QueryFullProcessImageName(handle,0,text,ref length))throw new InvalidOperationException("无法读取游戏路径");
                Path=System.IO.Path.GetFullPath(text.ToString());
                if(!String.Equals(System.IO.Path.GetFileName(Path),"SplitFiction.exe",StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("目标不是双影奇境");
                RequireAlive();
            }catch{p.Dispose();throw;}
        }
        public bool Alive { get { return WaitForSingleObject(handle,0)==258; } }
        public void RequireAlive(){if(!Alive)throw new InvalidOperationException("原游戏进程已退出，请重新连接；不会向新进程重放操作");}
        internal static Target[] Find() {
            var result=new List<Target>();
            var processes=Process.GetProcessesByName("SplitFiction");
            try {
                foreach(var p in processes)result.Add(new Target(p));
                return result.ToArray();
            }catch{foreach(var p in processes)p.Dispose();throw;}
        }
        internal void Verify(){RequireAlive();if(Package.Hash(Path)!=Package.GameHash)throw new InvalidOperationException("游戏版本不匹配，当前适配仅支持已验证的精确构建");RequireAlive();}
        public string RuntimePath() {
            RequireAlive();process.Refresh();
            foreach(ProcessModule module in process.Modules)
                if(String.Equals(module.ModuleName,"sf_runtime.dll",StringComparison.OrdinalIgnoreCase))return System.IO.Path.GetFullPath(module.FileName);
            return null;
        }
        internal IntPtr Window() {
            RequireAlive();IntPtr found=IntPtr.Zero;bool multiple=false;
            EnumWindows((window,parameter)=>{
                uint pid;GetWindowThreadProcessId(window,out pid);
                if(pid==(uint)Pid && IsWindowVisible(window) && GetWindow(window,4)==IntPtr.Zero) {
                    if(found!=IntPtr.Zero){multiple=true;return false;}found=window;
                }
                return true;
            },IntPtr.Zero);
            if(multiple || found==IntPtr.Zero)throw new InvalidOperationException("需要唯一的游戏主窗口");
            return found;
        }
        internal bool Foreground {
            get {if(!Alive)return false;uint pid;GetWindowThreadProcessId(GetForegroundWindow(),out pid);return pid==(uint)Pid;}
        }
        public bool Focus() {
            IntPtr window=Window();
            if(IsIconic(window))ShowWindowAsync(window,9);
            SetForegroundWindow(window);
            return Foreground;
        }
        public void Dispose(){process.Dispose();}
        public override string ToString(){return "PID "+Pid+"  "+Path;}
        delegate bool EnumCallback(IntPtr window,IntPtr parameter);
        [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]static extern bool QueryFullProcessImageName(IntPtr process,int flags,StringBuilder name,ref int size);
        [DllImport("kernel32.dll")]static extern uint WaitForSingleObject(IntPtr handle,uint milliseconds);
        [DllImport("user32.dll")]static extern bool EnumWindows(EnumCallback callback,IntPtr parameter);
        [DllImport("user32.dll")]static extern uint GetWindowThreadProcessId(IntPtr window,out uint pid);
        [DllImport("user32.dll")]static extern bool IsWindowVisible(IntPtr window);
        [DllImport("user32.dll")]static extern IntPtr GetWindow(IntPtr window,uint command);
        [DllImport("user32.dll")]static extern bool IsIconic(IntPtr window);
        [DllImport("user32.dll")]static extern bool ShowWindowAsync(IntPtr window,int command);
        [DllImport("user32.dll")]static extern bool SetForegroundWindow(IntPtr window);
        [DllImport("user32.dll")]static extern IntPtr GetForegroundWindow();
    }
}
