using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;

namespace SplitKbm {
    internal static class Tests {
        static readonly List<string> passed=new List<string>();
        static void Check(string name,bool value){if(!value)throw new Exception(name);passed.Add(name);}
        static void Reject(string name,Action action) {
            bool rejected=false;try{action();}catch{rejected=true;}Check(name,rejected);
        }
        static Dictionary<string,object> Status(int state=1,int pending=0) {
            return new Dictionary<string,object>{{"version",2},{"state",state},{"error",2},{"frame",12L},{"ticks",99L},
                {"packets",new object[]{8564,4596}},{"detail","Dual keyboard/mouse running"},
                {"menu_pending",pending},{"menu_detail","menu_joined_verified; members=2"}};
        }
        static string Sample(string path,string kind="keyboard",string outcome="selected",int taps=2,int motions=0,int distance=0,bool qualified=true) {
            return Json.Encode(new{version=1,type=kind,status=outcome,registrations_removed=true,
                devices=new[]{new{path=path,taps=taps,motions=motions,distance=distance,qualified=qualified}}});
        }
        sealed class FakeTarget : IGameTarget {
            public int Pid {get{return 99;}} public long Started {get{return 123;}}
            public bool Alive {get{return true;}}
            internal string Loaded;
            public void RequireAlive(){}
            public string RuntimePath(){return Loaded;}
            public bool Focus(){return true;}
            public void Dispose(){}
        }
        static void SessionChecks() {
            string root=Path.Combine(Path.GetDirectoryName(System.Reflection.Assembly.GetExecutingAssembly().Location),"fixture-"+Guid.NewGuid().ToString("N"));
            var package=new Package(root);var journal=new Journal(root);
            var paths=DeviceBindings.Names.ToDictionary(n=>n,n=>@"\\?\session#"+n);
            package.SaveBindings(new DeviceBindings(paths));
            var target=new FakeTarget();int calls=0;
            Func<string,string[],Task<RunResult>> okay=(file,argv)=>{++calls;return Task.FromResult(new RunResult{Code=0,Output="accepted=1",Error=""});};
            var client=new Client(package,target,journal,okay);
            client.Command("install","binding.bin").GetAwaiter().GetResult();
            Check("acknowledged call clears dispatch uncertainty",!client.Uncertain);
            target.Loaded=package.Dll;
            File.Delete(Path.Combine(root,"config","devices.bin"));File.Delete(package.BindingPath);
            var recovered=new Client(package,target,journal,okay);
            Check("loaded session requires cleanup even before first status",recovered.Touched);
            recovered.Command("stop").GetAwaiter().GetResult();
            Check("reopen and stop works with bindings missing",!recovered.Uncertain);
            int before=calls;
            Reject("missing bindings block start",()=>recovered.Command("start").GetAwaiter().GetResult());
            Check("missing bindings cause no live dispatch",before==calls);
            paths["keyboard0"]=@"\\?\changed";package.SaveBindings(new DeviceBindings(paths));
            Reject("changed bindings block start",()=>recovered.Command("start").GetAwaiter().GetResult());
            recovered.Command("detach").GetAwaiter().GetResult();
            Check("changed bindings do not block cleanup",calls==before+1);
            var uncertain=new Client(package,target,journal,(file,argv)=>Task.FromResult(new RunResult{Code=1,Output="",Error="remote call still pending"}));
            Reject("remote pending propagates error",()=>uncertain.Command("join").GetAwaiter().GetResult());
            Check("remote pending retained in memory",uncertain.Uncertain);
            var reopened=new Client(package,target,journal,okay);
            Check("remote uncertainty persists across reopen",reopened.Uncertain);
            before=calls;
            Reject("uncertain session blocks repeat join",()=>reopened.Command("join").GetAwaiter().GetResult());
            Check("blocked repeat does not dispatch",before==calls);
            reopened.Command("stop").GetAwaiter().GetResult();
            Check("uncertainty still permits stop",calls==before+1 && reopened.Uncertain);
        }
        static string NewFixture() {
            return Path.Combine(Path.GetDirectoryName(System.Reflection.Assembly.GetExecutingAssembly().Location),"review-"+Guid.NewGuid().ToString("N"));
        }
        static object Get(object target,string name) {
            return target.GetType().GetField(name,System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic).GetValue(target);
        }
        static void Put(object target,string name,object value) {
            target.GetType().GetField(name,System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic).SetValue(target,value);
        }
        static Task InvokeTask(object target,string name) {
            return (Task)target.GetType().GetMethod(name,System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic).Invoke(target,null);
        }
        static void Complete(Task task) {
            var watch=System.Diagnostics.Stopwatch.StartNew();
            while(!task.IsCompleted && watch.ElapsedMilliseconds<5000){System.Windows.Forms.Application.DoEvents();System.Threading.Thread.Sleep(5);}
            if(!task.IsCompleted)throw new Exception("GUI task did not finish");
            task.GetAwaiter().GetResult();
        }
        static void ReviewChecks() {
            string root=NewFixture();
            var package=new Package(root);var journal=new Journal(root);
            var paths=DeviceBindings.Names.ToDictionary(n=>n,n=>@"\\?\review#"+n);
            package.SaveBindings(new DeviceBindings(paths));
            var target=new FakeTarget();var calls=new List<string>();
            Func<string,string[],Task<RunResult>> okay=(file,argv)=>{
                calls.Add(argv[3]);
                return Task.FromResult(new RunResult{Code=0,Output=argv[3]=="status-json"?Json.Encode(Status(1)): "accepted=1",Error=""});
            };
            var client=new Client(package,target,journal,okay);
            client.Command("install","binding.bin").GetAwaiter().GetResult();
            target.Loaded=package.Dll;
            string session=Path.Combine(package.Assets,"session-99-123.json");
            string journalPath=Path.Combine(journal.DirectoryPath,"events.jsonl");
            using(var locked=new FileStream(journalPath,FileMode.Open,FileAccess.Read,FileShare.None)) {
                client.Command("stop").GetAwaiter().GetResult();
                Check("locked log does not block stop",calls.Last()=="stop" && journal.Failure!=null);
                client.Read().GetAwaiter().GetResult();
                Check("locked log does not hide valid status",client.Last.State==1);
            }
            journal.Write("recovered",true);Check("logging recovers after lock release",journal.Failure==null);
            using(var locked=new FileStream(session,FileMode.Open,FileAccess.Read,FileShare.Read)) {
                int before=calls.Count;
                Reject("activation requires durable dispatch marker",()=>client.Command("join").GetAwaiter().GetResult());
                Check("failed marker causes no activation dispatch",calls.Count==before);
                client.Command("stop").GetAwaiter().GetResult();
                Check("locked session permits stop",calls.Last()=="stop" && client.Uncertain && client.StorageFailure!=null);
                client.Command("detach").GetAwaiter().GetResult();
                Check("locked session permits detach",calls.Last()=="detach");
            }
            foreach(string record in new[]{null,"{invalid","{\"uncertain\":false,\"bindings\":\"bad\"}"}) {
                if(record==null)File.Delete(session);else File.WriteAllText(session,record);
                var recovery=new Client(package,target,journal,okay);
                Check("unreadable session becomes cleanup only "+Convert.ToString(record),recovery.Touched && !recovery.CanActivate && !recovery.AutomaticPollingAllowed);
                int before=calls.Count;
                Reject("cleanup-only blocks join "+Convert.ToString(record),()=>recovery.Command("join").GetAwaiter().GetResult());
                Check("cleanup-only no join dispatch "+Convert.ToString(record),calls.Count==before);
                recovery.Command("stop").GetAwaiter().GetResult();
                Check("cleanup-only stop dispatch "+Convert.ToString(record),calls.Last()=="stop");
            }
            File.Delete(session);
            target.Loaded=null;client=new Client(package,target,journal,okay);
            client.Command("install","binding.bin").GetAwaiter().GetResult();target.Loaded=package.Dll;
            var timeoutClient=new Client(package,target,journal,(file,argv)=>Task.FromResult(new RunResult{Code=1,Output="",Error="remote call still pending"}));
            Reject("status remote timeout reported",()=>timeoutClient.Read().GetAwaiter().GetResult());
            Check("status remote timeout disables automatic polling",!timeoutClient.AutomaticPollingAllowed);
            var reopened=new Client(package,target,journal,okay);
            Check("poll suspension persists after restart",!reopened.AutomaticPollingAllowed);
            int count=calls.Count;
            using(var form=new MainForm(package,true)) {
                Put(form,"client",reopened);
                Complete(InvokeTask(form,"Poll"));Complete(InvokeTask(form,"Poll"));
                Check("uncertain GUI does not send periodic status requests",calls.Count==count);
                Complete(InvokeTask(form,"RefreshStatus"));
                Check("manual status remains available",calls.Count==count+1 && calls.Last()=="status-json");
            }
            File.Delete(session);target.Loaded=null;
            // A status request can fail without having left any remote call pending.
            var failing=new Client(package,target,journal,(file,argv)=>{
                calls.Add(argv[3]);
                return Task.FromResult(new RunResult{Code=argv[3]=="status-json"?1:0,
                    Output=argv[3]=="status-json"?"":"accepted=1",Error=argv[3]=="status-json"?"status transport failure":""});
            });
            using(var form=new MainForm(package,true)) {
                Put(form,"client",failing);Put(form,"stopAt",1L);
                System.Threading.Thread.Sleep(10);
                int before=calls.Count;
                Complete(InvokeTask(form,"Poll"));
                Check("timer stop dispatched despite status failure",calls[before]=="stop" && calls[before+1]=="status-json");
            }
            using(var form=new MainForm(package,true)) {
                var guiClock=(System.Diagnostics.Stopwatch)Get(form,"clock");
                long due=guiClock.ElapsedMilliseconds+30;
                var late=new Client(package,target,journal,(file,argv)=>{
                    calls.Add(argv[3]);
                    if(argv[3]=="status-json") {
                        System.Threading.Thread.Sleep(60);
                        return Task.FromResult(new RunResult {Code=1,Output="",Error="status transport failure"});
                    }
                    return Task.FromResult(new RunResult{Code=0,Output="accepted=1",Error=""});
                });
                Put(form,"client",late);Put(form,"stopAt",due);
                int before=calls.Count;Complete(InvokeTask(form,"Poll"));
                Check("timer expiring during failed read still sends stop",calls[before]=="status-json" && calls[before+1]=="stop");
            }
            File.Delete(session);target.Loaded=null;
            var pauseCalls=new List<string>();
            var pausedTimer=new Client(package,target,journal,(file,argv)=>{
                pauseCalls.Add(argv[3]);
                return Task.FromResult(new RunResult{Code=argv[3]=="status-json"?1:0,Output=argv[3]=="status-json"?"":"accepted=1",Error=argv[3]=="status-json"?"remote call still pending":""});
            });
            Reject("timer fixture status timeout",()=>pausedTimer.Read().GetAwaiter().GetResult());
            using(var form=new MainForm(package,true)) {
                Put(form,"client",pausedTimer);Put(form,"stopAt",1L);System.Threading.Thread.Sleep(10);
                int before=pauseCalls.Count;
                Complete(InvokeTask(form,"Poll"));Complete(InvokeTask(form,"Poll"));
                Check("paused polling still sends one due timer stop",pauseCalls.Skip(before).SequenceEqual(new[]{"stop"}));
            }
            var good=new Client(package,target,journal,okay);
            using(var form=new MainForm(package,true)) {
                Put(form,"client",good);
                var completion=new TaskCompletionSource<RunResult>();
                int delayedCalls=0;
                var delayed=new Client(package,target,journal,(file,argv)=>{++delayedCalls;return completion.Task;});
                Put(form,"client",delayed);
                // Re-enable status polling in this isolated fixture only.
                File.Delete(session);target.Loaded=null;
                delayed=new Client(package,target,journal,(file,argv)=>{++delayedCalls;return completion.Task;});
                Put(form,"client",delayed);
                Task first=InvokeTask(form,"Poll");
                Complete(InvokeTask(form,"Poll"));
                Check("overlapping poll is suppressed",delayedCalls==1);
                Put(form,"preview",false);
                var closingEvent=new System.Windows.Forms.FormClosingEventArgs(System.Windows.Forms.CloseReason.UserClosing,false);
                form.GetType().GetMethod("OnClosing",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.DeclaredOnly).Invoke(form,new object[]{form,closingEvent});
                Check("close waits for in-flight controller",closingEvent.Cancel && !(bool)Get(form,"closing"));
                completion.SetResult(new RunResult{Code=0,Output=Json.Encode(Status(1)),Error=""});Complete(first);
            }
            File.Delete(session);target.Loaded=null;
            var inFlight=new TaskCompletionSource<RunResult>();
            var submitting=new Client(package,target,journal,(file,argv)=>inFlight.Task);
            Task submitted=submitting.Command("install","binding.bin");
            var crashRecord=Json.Object(File.ReadAllText(session));
            Check("in-flight marker pauses polling after GUI crash",(bool)crashRecord["uncertain"] && (bool)crashRecord["polling_paused"]);
            target.Loaded=package.Dll;
            var afterCrash=new Client(package,target,journal,okay);
            Check("reopened in-flight session cannot activate or poll",!afterCrash.CanActivate && !afterCrash.AutomaticPollingAllowed);
            inFlight.SetResult(new RunResult{Code=0,Output="install=1",Error=""});Complete(submitted);
            Check("completed call restores normal polling and activation",submitting.CanActivate && submitting.AutomaticPollingAllowed);
            string extraction=NewFixture();
            var packages=new Package[4];
            Parallel.For(0,4,i=>packages[i]=new Package(extraction));
            Check("concurrent extraction publishes complete matching tools",packages.All(p=>Package.Hash(p.Tool("sf_control.exe"))==Package.Hash(package.Tool("sf_control.exe"))));
            File.WriteAllText(Path.Combine(packages[0].Assets,"sf_runtime.dll.interrupted.tmp"),"partial");
            Check("interrupted extraction temp does not poison package",new Package(extraction).Tool("sf_runtime.dll")==packages[0].Dll);
            string changed=packages[0].Tool("sf_control.exe");
            File.WriteAllText(changed,"changed");
            Reject("changed extracted helper is refused",()=>new Package(extraction));
            Check("changed helper never silently overwritten",File.ReadAllText(changed)=="changed");
            string marker=Path.Combine(root,"should-not-exist.txt"),pidFile=Path.Combine(root,"helper-pid.txt");
            Reject("late helper operation times out",()=>Runner.Run(System.Reflection.Assembly.GetExecutingAssembly().Location,new[]{"--late-marker",pidFile,marker},1).GetAwaiter().GetResult());
            int pid=Int32.Parse(File.ReadAllText(pidFile));bool gone=false;
            try{using(var helper=System.Diagnostics.Process.GetProcessById(pid))gone=helper.HasExited;}catch(ArgumentException){gone=true;}
            Check("timed out helper process is gone",gone && !File.Exists(marker));
        }
        [STAThread]
        static int Main(string[] args) {
            Console.OutputEncoding=new UTF8Encoding(false);
            try {
                if(args.Length>0 && args[0]=="--echo"){Console.Write(Json.Encode(args.Skip(1).ToArray()));return 0;}
                if(args.Length==3 && args[0]=="--late-marker"){File.WriteAllText(args[1],System.Diagnostics.Process.GetCurrentProcess().Id.ToString());System.Threading.Thread.Sleep(5000);File.WriteAllText(args[2],"late call");return 0;}
                if(args.Length==1 && args[0]=="--delay"){System.Threading.Thread.Sleep(1500);return 0;}
                var status=InputStatus.Parse(Json.Encode(Status()));
                Check("idle overrides stale running detail",status.Title.StartsWith("已停止"));
                Check("nonzero stop reason is not fault",status.State==1 && status.Error==2 && status.Outcome("stop")=="success");
                Check("join success requires verified readback",status.Outcome("join")=="success");
                Check("ready does not reuse join success",status.Outcome("ready")=="failed");
                status.MenuPending=1;Check("join accepted but pending is not success",status.Outcome("join")=="pending");
                Check("stop waits menu cancellation",status.Outcome("stop")=="pending");
                status.State=6;Check("fault title overrides pending menu",status.Title.StartsWith("模块故障"));
                status.State=5;Check("detached menu is failed",status.Outcome("join")=="failed");
                status.MenuPending=0;Check("detach requires final state",status.Outcome("detach")=="success");
                status.State=4;Check("cleanup is not detached",status.Outcome("detach")=="pending");
                Check("cleanup start is failed",status.Outcome("start")=="failed");
                status.State=2;Check("start waits frames",status.Outcome("start")=="pending");
                status.Detail="Automatic resume waiting: foreground";
                Check("automatic resume has distinct title",status.Title.StartsWith("等待自动恢复"));
                status.State=3;Check("start confirmed only running",status.Outcome("start")=="success");
                status.State=6;Check("fault cannot be successful stop",status.Outcome("stop")=="failed");
                Reject("unknown commands rejected",()=>status.Outcome("arbitrary"));
                foreach(var pair in new[]{new KeyValuePair<string,object>("state",true),new KeyValuePair<string,object>("state",1.5),
                    new KeyValuePair<string,object>("state",7),new KeyValuePair<string,object>("ticks",-1),new KeyValuePair<string,object>("version",3),
                    new KeyValuePair<string,object>("detail",null),new KeyValuePair<string,object>("packets",new[]{1})}) {
                    var row=Status();row[pair.Key]=pair.Value;Reject("invalid status "+pair.Key+" "+Convert.ToString(pair.Value),()=>InputStatus.Parse(Json.Encode(row)));
                }
                var large=Status();large["ticks"]=UInt64.MaxValue;
                Check("64 bit counter retained",InputStatus.Parse(Json.Encode(large)).Ticks==UInt64.MaxValue);
                var paths=DeviceBindings.Names.ToDictionary(n=>n,n=>@"\\?\HID#"+n);
                var bindings=new DeviceBindings(paths);byte[] packet=bindings.Encode();
                Check("device packet ABI length",packet.Length==8200);
                Check("device packet header",BitConverter.ToInt32(packet,0)==1 && BitConverter.ToInt32(packet,4)==4);
                for(int i=0;i<4;++i)Check("device packet slot "+i,Encoding.Unicode.GetString(packet,8+2048*i,2048).TrimEnd('\0')==paths[DeviceBindings.Names[i]]);
                var present=DeviceBindings.Names.Select((n,i)=>new Device {Path=paths[n],Type=i%2==0?"keyboard":"mouse"}).ToArray();
                bindings.ValidatePresent(present);Check("four matching devices accepted",true);
                Reject("unplugged device rejected",()=>bindings.ValidatePresent(present.Take(3).ToArray()));
                var duplicate=new Dictionary<string,string>(paths);duplicate["keyboard1"]=paths["keyboard0"].ToUpperInvariant();
                Reject("duplicate hardware rejected case insensitive",()=>new DeviceBindings(duplicate).Encode());
                foreach(var bad in new[]{"",@"\\?\bad"+'\0',@"\\?\"+new string('a',1021),@"\\?\bad"+'\ud800'}) {
                    var wrong=new Dictionary<string,string>(paths);wrong["keyboard0"]=bad;
                    Reject("bad device path "+bad.Length,()=>new DeviceBindings(wrong).Encode());
                }
                string p1=paths["keyboard0"],mouse=paths["mouse0"];
                Check("activity identifies keyboard",Devices.Identify(Sample(p1),"keyboard",new string[0],present)==p1);
                Check("activity identifies mouse",Devices.Identify(Sample(mouse,"mouse","selected",0,4,60),"mouse",new string[0],present)==mouse);
                Reject("already assigned device rejected",()=>Devices.Identify(Sample(p1),"keyboard",new[]{p1.ToUpperInvariant()},present));
                Reject("device disconnected after capture",()=>Devices.Identify(Sample(p1),"keyboard",new string[0],new Device[0]));
                Reject("ambiguous input rejected",()=>Devices.Identify(Sample(p1,"keyboard","ambiguous"),"keyboard",new string[0],present));
                Reject("false qualification rejected",()=>Devices.Identify(Sample(p1,"keyboard","selected",1),"keyboard",new string[0],present));
                Reject("low mouse distance rejected",()=>Devices.Identify(Sample(mouse,"mouse","selected",0,4,59),"mouse",new string[0],present));
                var dirty=Json.Object(Sample(p1));dirty["registrations_removed"]=false;
                Reject("capture registration must be removed",()=>Devices.Identify(Json.Encode(dirty),"keyboard",new string[0],present));
                var echoes=new[]{"","中文 目录",@"C:\a b\", "quote\"here", @"backslash\""quoted", "plain"};
                var echo=Runner.Run(System.Reflection.Assembly.GetExecutingAssembly().Location,new[]{"--echo"}.Concat(echoes).ToArray()).GetAwaiter().GetResult();
                Runner.Require(echo);
                var decoded=new System.Web.Script.Serialization.JavaScriptSerializer().DeserializeObject(echo.Output) as object[];
                Check("Windows argv quoting round trip",decoded!=null && decoded.Select(Convert.ToString).SequenceEqual(echoes));
                Reject("helper timeout not reported success",()=>Runner.Run(System.Reflection.Assembly.GetExecutingAssembly().Location,new[]{"--delay"},1).GetAwaiter().GetResult());
                SessionChecks();ReviewChecks();
                Console.WriteLine(Json.Encode(new{passed=passed.Count,checks=passed,scope="offline status, device ABI, identification and helper lifecycle; no game access"}));
                return 0;
            }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
}
