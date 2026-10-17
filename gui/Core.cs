using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Threading;
using System.Web.Script.Serialization;

namespace SplitKbm {
    internal static class Json {
        internal static string Encode(object value) { return new JavaScriptSerializer().Serialize(value); }
        internal static Dictionary<string,object> Object(string text) {
            var value=new JavaScriptSerializer().DeserializeObject(text) as Dictionary<string,object>;
            if(value==null)throw new InvalidDataException("JSON 对象格式不正确");
            return value;
        }
        internal static string Text(Dictionary<string,object> row,string key) {
            var value=row[key] as string;if(value==null)throw new InvalidDataException("JSON 字符串格式不正确："+key);return value;
        }
        internal static ulong Unsigned(object value) {
            if(!(value is int) && !(value is long) && !(value is decimal))throw new InvalidDataException("JSON 整数格式不正确");
            decimal number=Convert.ToDecimal(value);
            if(number<0 || number>UInt64.MaxValue || Decimal.Truncate(number)!=number)throw new InvalidDataException("JSON 整数范围异常");
            return (ulong)number;
        }
        internal static int Int(Dictionary<string,object> row,string key) {return checked((int)Unsigned(row[key]));}
        internal static object[] Array(Dictionary<string,object> row,string key) {
            var value=row[key] as object[];
            if(value==null)throw new InvalidDataException("JSON 数组格式不正确："+key);
            return value;
        }
    }
    internal sealed class Journal {
        internal readonly string DirectoryPath;
        readonly object guard=new object();
        internal string Failure {get;private set;}
        internal Journal(string root) {
            DirectoryPath=Path.Combine(root,"logs",DateTime.Now.ToString("yyyyMMdd-HHmmss")+"-gui-"+Guid.NewGuid().ToString("N"));
        }
        internal void Write(string kind,object data) {
            lock(guard) {
                try {
                    Directory.CreateDirectory(DirectoryPath);
                    File.AppendAllText(Path.Combine(DirectoryPath,"events.jsonl"),
                        Json.Encode(new { time=(DateTime.UtcNow-new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc)).TotalSeconds,kind=kind,data=data })+"\n",new UTF8Encoding(false));
                    Failure=null;
                }catch(IOException ex){Failure=ex.Message;}
                catch(UnauthorizedAccessException ex){Failure=ex.Message;}
                catch(System.Security.SecurityException ex){Failure=ex.Message;}
            }
        }
    }
    internal static class AtomicFile {
        internal static void Write(string path,byte[] bytes) {
            string temp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
            try {
                File.WriteAllBytes(temp,bytes);
                if(File.Exists(path))File.Replace(temp,path,null);else File.Move(temp,path);
            }finally{if(File.Exists(temp))try{File.Delete(temp);}catch(IOException){}catch(UnauthorizedAccessException){}}
        }
        internal static void Text(string path,string text) {Write(path,new UTF8Encoding(false).GetBytes(text));}
    }
    internal sealed class Package {
        internal const string GameHash="b5abb4d50776e557264b9436e842179d913b38263c8643eb943d04e8d04617d1";
        internal readonly string Root,Assets,Version;
        readonly Dictionary<string,string> hashes=new Dictionary<string,string>();
        internal Package(string root) {
            Root=Path.GetFullPath(root);
            var manifest=Json.Object(ReadResource("Bundle.Manifest"));
            Version=Json.Text(manifest,"version");
            if(Version.Length!=16 || Version.Any(c=>!"0123456789abcdef".Contains(c)))throw new InvalidDataException("资源版本无效");
            Assets=Path.Combine(Root,"runtime","gui-"+Version);
            Directory.CreateDirectory(Assets);
            string lockKey;
            using(var sha=SHA256.Create())lockKey=BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(Assets.ToUpperInvariant()))).Replace("-","");
            using(var resourceLock=new Mutex(false,@"Local\SplitKbmExtract-"+lockKey)) {
            bool owns=false;
            try {
            try{owns=resourceLock.WaitOne(10000);}catch(AbandonedMutexException){owns=true;}
            if(!owns)throw new IOException("另一程序正在解包资源，请稍后重试");
            foreach(var item in Json.Array(manifest,"assets")) {
                var row=(Dictionary<string,object>)item;string name=Json.Text(row,"name"),hash=Json.Text(row,"hash");
                if(name!="sf_runtime.dll" && name!="sf_control.exe" && name!="sf_input_probe.exe")throw new InvalidDataException("未知资源");
                hashes.Add(name,hash);
                string path=Path.Combine(Assets,name);
                if(!File.Exists(path)) {
                    string temp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
                    try {
                        using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("Bundle."+name))
                        using(var output=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {
                            if(stream==null)throw new FileNotFoundException("缺少内嵌资源");
                            stream.CopyTo(output);
                        }
                        if(Hash(temp)!=hash)throw new InvalidDataException("内嵌工具校验失败："+name);
                        try{File.Move(temp,path);}catch(IOException){if(!File.Exists(path))throw;}
                    }finally{if(File.Exists(temp))try{File.Delete(temp);}catch(IOException){}catch(UnauthorizedAccessException){}}
                }
                if(Hash(path)!=hash)throw new InvalidDataException("工具文件与内嵌版本不一致："+name);
            }
            if(hashes.Count!=3)throw new InvalidDataException("资源不完整");
            }finally{if(owns)resourceLock.ReleaseMutex();}
            }
        }
        static string ReadResource(string name) {
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
            using(var reader=new StreamReader(stream,Encoding.UTF8))return reader.ReadToEnd();
        }
        internal static string Hash(string path) {
            using(var stream=File.OpenRead(path))using(var sha=SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
        }
        internal string Tool(string name) {
            string path=Path.Combine(Assets,name);
            if(!hashes.ContainsKey(name) || Hash(path)!=hashes[name])throw new InvalidDataException("工具校验失败："+name);
            return path;
        }
        internal string Dll { get { return Path.Combine(Assets,"sf_runtime.dll"); } }
        internal string BindingPath { get { return Path.Combine(Root,"config","devices.json"); } }
        internal string SaveBindings(DeviceBindings bindings) {
            byte[] packet=bindings.Encode();
            string directory=Path.Combine(Root,"config");Directory.CreateDirectory(directory);
            AtomicFile.Text(BindingPath,Json.Encode(bindings.Paths)+"\n");
            string binary=Path.Combine(directory,"devices.bin");AtomicFile.Write(binary,packet);return binary;
        }
        internal DeviceBindings LoadBindings() {return DeviceBindings.Parse(File.ReadAllText(BindingPath,Encoding.UTF8));}
        internal async Task<string> CheckBindings() {
            var bindings=LoadBindings();
            bindings.ValidatePresent(await Devices.List(this));
            byte[] packet=bindings.Encode();
            string path=Path.Combine(Root,"config","devices.bin");AtomicFile.Write(path,packet);return path;
        }
    }
    internal sealed class RunResult {
        internal int Code;internal string Output,Error;
    }
    internal sealed class Runner {
        internal static string Quote(string value) {
            var b=new StringBuilder("\"");int slashes=0;
            foreach(char c in value) {
                if(c=='\\'){++slashes;continue;}
                if(c=='"'){b.Append('\\',slashes*2+1);b.Append('"');slashes=0;continue;}
                b.Append('\\',slashes);slashes=0;b.Append(c);
            }
            b.Append('\\',slashes*2);b.Append('"');return b.ToString();
        }
        internal static Task<RunResult> Run(string file,string[] args,int seconds=30) {
            if(seconds<1 || seconds>300)throw new ArgumentOutOfRangeException("seconds");
            return Task.Run(()=>{
                var info=new ProcessStartInfo(file,String.Join(" ",args.Select(Quote))) {
                    UseShellExecute=false,CreateNoWindow=true,WindowStyle=ProcessWindowStyle.Hidden,
                    RedirectStandardOutput=true,RedirectStandardError=true,
                    StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8
                };
                using(var process=Process.Start(info)) {
                    var watch=Stopwatch.StartNew();
                    var output=process.StandardOutput.ReadToEndAsync();var error=process.StandardError.ReadToEndAsync();
                    // Bound both process execution and pipe draining. A timed-out helper
                    // must not wake later and submit the operation after cleanup.
                    bool exited=process.WaitForExit(seconds*1000);
                    int left=Math.Max(0,seconds*1000-(int)watch.ElapsedMilliseconds);
                    if(!exited || !Task.WaitAll(new Task[]{output,error},left)) {
                        try{if(!process.HasExited){process.Kill();if(!process.WaitForExit(3000))throw new TimeoutException("辅助程序超时且退出尚未确认；请正常退出游戏");}}
                        catch(InvalidOperationException){}
                        catch(System.ComponentModel.Win32Exception ex){throw new TimeoutException("辅助程序超时且未能终止；请正常退出游戏。"+ex.Message);}
                        throw new TimeoutException("辅助程序超时，已终止本次辅助进程；游戏内调用结果仍未知，不会自动重复提交");
                    }
                    return new RunResult { Code=process.ExitCode,Output=output.Result,Error=error.Result };
                }
            });
        }
        internal static void Require(RunResult result) {
            if(result.Code!=0)throw new InvalidOperationException(
                String.IsNullOrWhiteSpace(result.Error)?result.Output.Trim():result.Error.Trim());
        }
    }
    internal sealed class InputStatus {
        internal int State,Error,MenuPending;
        internal ulong Frame,Ticks,P1,P2;
        internal string Detail,MenuDetail;
        internal static InputStatus Parse(string json) {
            var row=Json.Object(json);
            if(Json.Int(row,"version")!=2)throw new InvalidDataException("状态版本不匹配");
            var packets=Json.Array(row,"packets");
            if(packets.Length!=2)throw new InvalidDataException("输入包状态不完整");
            var result=new InputStatus { State=Json.Int(row,"state"),Error=Json.Int(row,"error"),
                MenuPending=Json.Int(row,"menu_pending"),Frame=Json.Unsigned(row["frame"]),Ticks=Json.Unsigned(row["ticks"]),
                P1=Json.Unsigned(packets[0]),P2=Json.Unsigned(packets[1]),
                Detail=Json.Text(row,"detail"),MenuDetail=Json.Text(row,"menu_detail") };
            if(result.State<0 || result.State>6 || result.MenuPending<0 || result.MenuPending>1)throw new InvalidDataException("状态范围异常");
            return result;
        }
        internal string Title {
            get {
                if(State==6)return "模块故障 · 请停止并保留日志";
                if(State==5)return "会话已结束 · 下次连接需重启游戏";
                if(MenuPending!=0)return "正在处理菜单请求 · 等待游戏前台";
                switch(State) {
                    case 0:return "尚未连接输入模块";
                    case 1:return "已停止 · 点击“开始／继续双键鼠”恢复";
                    case 2:return Detail.StartsWith("Automatic resume",StringComparison.Ordinal)?
                        "等待自动恢复 · 返回游戏并松开全部按键":"等待开始 · 返回游戏并松开全部按键";
                    case 3:return "双键鼠运行中";
                    case 4:return "清理中 · 恢复游戏运行后等待完成";
                    case 5:return "会话已结束 · 下次连接需重启游戏";
                    default:return "模块故障 · 请停止并保留日志";
                }
            }
        }
        internal string Outcome(string command) {
            if(!new[]{"install","join","ready","start","stop","detach"}.Contains(command))throw new ArgumentException("未知操作");
            if(command=="join" || command=="ready") {
                if(State==5 || State==6)return "failed";
                if(MenuPending!=0)return "pending";
                return MenuDetail.StartsWith(command=="join"?"menu_joined_verified":"menu_both_ready_verified",StringComparison.Ordinal)?"success":"failed";
            }
            if(MenuPending==0 && ((command=="start" && State==3) ||
               (command=="install" && State==1) || (command=="stop" && (State==1 || State==5)) ||
               (command=="detach" && State==5)))return "success";
            if(State==6 || (command=="start" && (State==1 || State==4 || State==5)))return "failed";
            return "pending";
        }
    }
    internal sealed class Client {
        internal readonly IGameTarget Target;
        internal bool Touched,Uncertain;
        internal bool AutomaticPollingAllowed {get;private set;}
        internal string RecoveryReason {get;private set;}
        internal string StorageFailure {get;private set;}
        internal InputStatus Last;
        readonly Package package;readonly Journal journal;readonly string session;
        string bindingHash;
        readonly Func<string,string[],Task<RunResult>> execute;
        internal Client(Package p,IGameTarget t,Journal j,Func<string,string[],Task<RunResult>> run=null){
            package=p;Target=t;journal=j;execute=run ?? ((file,args)=>Runner.Run(file,args));
            string loaded=t.RuntimePath();
            if(loaded!=null && !String.Equals(loaded,p.Dll,StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("游戏中已加载其他路径的输入模块，请重启游戏后连接");
            Touched=loaded!=null;AutomaticPollingAllowed=true;
            session=Path.Combine(p.Assets,"session-"+t.Pid+"-"+t.Started+".json");
            if(File.Exists(session)) {
                try {
                    var row=Json.Object(File.ReadAllText(session));
                    if(!(row["uncertain"] is bool))throw new InvalidDataException("会话调用状态无效");
                    Uncertain=(bool)row["uncertain"];
                    bindingHash=Json.Text(row,"bindings");
                    if(bindingHash.Length!=64 || bindingHash.Any(c=>!"0123456789abcdef".Contains(c)))throw new InvalidDataException("会话配置校验值无效");
                    if(row.ContainsKey("polling_paused")) {
                        if(!(row["polling_paused"] is bool))throw new InvalidDataException("会话刷新状态无效");
                        AutomaticPollingAllowed=!(bool)row["polling_paused"];
                        if(!AutomaticPollingAllowed)Uncertain=true;
                    }
                    else AutomaticPollingAllowed=!Uncertain;
                    if(Uncertain)RecoveryReason="上次调用结果未知；仅允许手动刷新、停止和结束，请重启游戏后继续";
                }catch(Exception ex) {
                    if(!Touched)throw;
                    bindingHash=null;Uncertain=true;AutomaticPollingAllowed=false;
                    RecoveryReason="会话记录不可读；已进入清理模式，请重启游戏后继续："+ex.Message;
                }
            }else if(Touched) {
                Uncertain=true;AutomaticPollingAllowed=false;
                RecoveryReason="缺少原会话记录；已进入清理模式，请重启游戏后继续";
            }else bindingHash=Package.Hash(Path.Combine(p.Root,"config","devices.bin"));
        }
        void SaveSession(bool uncertain,bool inFlight=false) {
            AtomicFile.Text(session,Json.Encode(new{bindings=bindingHash,uncertain=uncertain,polling_paused=inFlight || !AutomaticPollingAllowed}));
            StorageFailure=null;
        }
        bool TrySave(bool uncertain,bool inFlight=false) {
            try{SaveSession(uncertain,inFlight);return true;}
            catch(IOException ex){StorageFailure=ex.Message;}
            catch(UnauthorizedAccessException ex){StorageFailure=ex.Message;}
            catch(System.Security.SecurityException ex){StorageFailure=ex.Message;}
            return false;
        }
        internal bool CanActivate {get{return !Uncertain && bindingHash!=null;}}
        internal async Task<string> Command(string command,params string[] extra) {
            if(!new[]{"install","join","ready","start","stop","detach","status-json"}.Contains(command))throw new ArgumentException("未知操作");
            if(extra.Length!=(command=="install"?1:0))throw new ArgumentException("操作参数数量错误");
            Target.RequireAlive();
            bool activating=new[]{"install","join","ready","start"}.Contains(command);
            bool mutating=command!="status-json";
            if(activating && !CanActivate)
                throw new InvalidOperationException(RecoveryReason ?? "上次调用结果未知，请正常重启游戏后继续；可手动刷新或停止");
            package.Tool("sf_runtime.dll");
            if((command=="install" || command=="start") && Package.Hash(Path.Combine(package.Root,"config","devices.bin"))!=bindingHash)
                throw new InvalidOperationException("设备配置已改变，请正常重启游戏后重新连接");
            var args=new List<string>{"--live",Target.Pid.ToString(),package.Dll,command};args.AddRange(extra);
            string tool=package.Tool("sf_control.exe");
            bool previous=Uncertain;
            if(mutating) {
                // Activation needs a durable in-flight marker. Cleanup must remain
                // possible when the disk is full or the session file is locked.
                if(activating)SaveSession(true,true);else if(!TrySave(true,true))previous=true;
                Touched=true;Uncertain=true;
            }
            journal.Write("command",new {pid=Target.Pid,command=command});
            RunResult result;
            try { result=await execute(tool,args.ToArray()); }
            catch {MarkUncertain(true);throw;}
            bool nativePending=(result.Error+result.Output).Contains("still pending");
            if(nativePending)MarkUncertain(true);
            else if(mutating && (result.Code==0 || result.Output.Trim()=="accepted=0" || result.Output.Trim()=="install=0")) {
                if(TrySave(previous))Uncertain=previous;
                else MarkUncertain(false);
            }else if(mutating)MarkUncertain(false);
            journal.Write("controller",new{command=command,code=result.Code,stdout=result.Output,stderr=result.Error});
            Runner.Require(result);Touched=true;return result.Output;
        }
        internal void MarkUncertain(bool pausePolling=false){
            Uncertain=true;
            if(pausePolling)AutomaticPollingAllowed=false;
            RecoveryReason="上次调用结果未知；仅允许手动刷新、停止和结束，请重启游戏后继续";
            TrySave(true);
        }
        internal async Task<InputStatus> Read() {
            Last=InputStatus.Parse(await Command("status-json"));
            journal.Write("status",new{version=2,state=Last.State,error=Last.Error,frame=Last.Frame,ticks=Last.Ticks,
                packets=new[]{Last.P1,Last.P2},detail=Last.Detail,menu_pending=Last.MenuPending,menu_detail=Last.MenuDetail});
            return Last;
        }
    }
}
