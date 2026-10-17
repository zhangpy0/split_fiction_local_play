using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace SplitKbm {
    internal sealed class MainForm : Form {
        protected override bool ShowWithoutActivation {get{return preview;}}
        readonly Package package;
        readonly Journal journal;
        readonly System.Windows.Forms.Timer timer=new System.Windows.Forms.Timer {Interval=1000};
        readonly Label state=new Label(),game=new Label(),devices=new Label(),counts=new Label(),hint=new Label();
        readonly TextBox log=new TextBox();
        readonly Button configure=new Button(),launch=new Button(),connect=new Button(),join=new Button(),ready=new Button();
        readonly Button start=new Button(),stop=new Button(),end=new Button(),openLog=new Button(),returnGame=new Button(),refresh=new Button();
        readonly CheckBox timed=new CheckBox();
        readonly NumericUpDown duration=new NumericUpDown();
        readonly Stopwatch clock=Stopwatch.StartNew();
        Client client;InputStatus status;
        bool busy,closing,allowClose,preview;
        string pending="",lastDescription="",pollError="",storageWarning="";
        long deadline,stopAt;
        int requestedSeconds;
        internal MainForm(Package p,bool offlinePreview=false) {
            package=p;preview=offlinePreview;journal=new Journal(p.Root);
            Text="双影奇境 · 双键鼠";Font=new Font("Microsoft YaHei UI",10F);
            AutoScaleMode=AutoScaleMode.Dpi;ClientSize=new Size(980,770);MinimumSize=new Size(920,790);
            StartPosition=FormStartPosition.CenterScreen;BackColor=Color.FromArgb(245,247,250);
            var layout=new TableLayoutPanel {Dock=DockStyle.Fill,Padding=new Padding(24),ColumnCount=1,RowCount=9};
            foreach(int height in new[]{50,88,92,92,48,64,34,0,32})
                layout.RowStyles.Add(height==0?new RowStyle(SizeType.Percent,100):new RowStyle(SizeType.Absolute,height));
            Controls.Add(layout);
            layout.Controls.Add(new Label {Text="双影奇境 · 双键鼠",Font=new Font(Font.FontFamily,21,FontStyle.Bold),Dock=DockStyle.Fill},0,0);
            var info=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=1,RowCount=3};
            foreach(var label in new[]{state,game,devices}) {label.Dock=DockStyle.Fill;label.AutoEllipsis=true;info.Controls.Add(label);}
            state.Font=new Font(Font,FontStyle.Bold);state.ForeColor=Color.FromArgb(24,82,125);
            game.Text="游戏：点击“连接游戏”检查已运行的双影奇境";
            LoadBindingLabel();layout.Controls.Add(info,0,1);
            layout.Controls.Add(Group("1   设备与游戏",new[]{configure,launch,connect},
                new[]{"操作识别两套键鼠","通过 Steam 启动","连接游戏"}),0,2);
            layout.Controls.Add(Group("2   本地游玩",new[]{join,ready,returnGame,refresh},
                new[]{"加入 P2（无需手柄）","Mio / Zoe 选角并准备","返回游戏","刷新状态"}),0,3);
            returnGame.Width=125;refresh.Width=120;
            var play=new FlowLayoutPanel {Dock=DockStyle.Fill,WrapContents=false};
            Setup(start,"开始／继续双键鼠",205);start.Font=new Font(Font,FontStyle.Bold);
            Setup(stop,"停止接管",120);Setup(end,"结束会话",120);Setup(openLog,"查看本次日志",140);
            play.Controls.AddRange(new Control[]{start,stop,end,openLog});layout.Controls.Add(play,0,4);
            hint.Dock=DockStyle.Fill;hint.ForeColor=Color.FromArgb(50,80,100);
            hint.Text="本地游玩页加入 P2，选角页点击准备；进入可操作关卡后开始双键鼠。\n死亡／过场及切回游戏前台会安全自动恢复；手动停止后可按 F9 继续。";
            layout.Controls.Add(hint,0,5);
            var options=new FlowLayoutPanel {Dock=DockStyle.Fill,WrapContents=false};
            timed.Text="计时测试";timed.AutoSize=true;timed.Margin=new Padding(0,4,10,0);
            duration.Minimum=15;duration.Maximum=3600;duration.Value=90;duration.Width=75;duration.Enabled=false;
            timed.CheckedChanged+=(s,e)=>duration.Enabled=timed.Checked && pending=="" && (status==null || status.State!=3);
            options.Controls.AddRange(new Control[]{timed,duration,new Label {Text="秒（不勾选则不限时）",AutoSize=true,Padding=new Padding(5,4,20,0)},counts});
            counts.AutoSize=true;counts.Padding=new Padding(0,4,0,0);layout.Controls.Add(options,0,6);
            log.Multiline=true;log.ReadOnly=true;log.ScrollBars=ScrollBars.Vertical;log.Dock=DockStyle.Fill;
            log.BackColor=Color.White;layout.Controls.Add(log,0,7);
            layout.Controls.Add(new Label {Text="F8 / Esc：停止接管   ·   F9：在游戏内继续   ·   结束会话后需重启游戏   ·   日志自动保存",Dock=DockStyle.Fill,ForeColor=Color.DimGray,Padding=new Padding(0,7,0,0)},0,8);
            configure.Click+=async(s,e)=>await Run(async()=>{
                using(var dialog=new DeviceForm(package,journal))dialog.ShowDialog(this);
                LoadBindingLabel();await Task.FromResult(0);
            });
            launch.Click+=async(s,e)=>await Run(async()=>{
                var found=Target.Find();
                try{if(found.Length>0)throw new InvalidOperationException("游戏已经运行，请点击连接游戏");}
                finally{foreach(var t in found)t.Dispose();}
                Process.Start(new ProcessStartInfo("steam://rungameid/2001120"){UseShellExecute=true});
                Add("已向 Steam 提交启动请求。进入游戏后点击“连接游戏”。");
                await Task.FromResult(0);
            });
            connect.Click+=async(s,e)=>await Run(Connect);
            join.Click+=async(s,e)=>await Run(()=>Submit("join"));
            ready.Click+=async(s,e)=>await Run(()=>Submit("ready"));
            start.Click+=async(s,e)=>await Run(()=>Submit("start"));
            stop.Click+=async(s,e)=>await Run(()=>Submit("stop"));
            end.Click+=async(s,e)=>await Run(()=>Submit("detach"));
            returnGame.Click+=async(s,e)=>await Run(async()=>{FocusGame();await Task.FromResult(0);});
            refresh.Click+=async(s,e)=>await Run(RefreshStatus);
            openLog.Click+=(s,e)=>{try{Process.Start(new ProcessStartInfo(journal.DirectoryPath){UseShellExecute=true});}catch(Exception ex){Add(ex.Message);}};
            timer.Tick+=async(s,e)=>await Poll();
            FormClosing+=OnClosing;
            FormClosed+=(s,e)=>{timer.Dispose();if(client!=null)client.Target.Dispose();};
            if(!preview)Shown+=(s,e)=>timer.Start();
            ShowState("尚未连接 · 先识别设备，再连接游戏");
            journal.Write("gui_opened",new{bundle=package.Version,offline_preview=preview,unlimited_default=true,automatic_resume=true,continue_hotkey="F9"});
            Buttons();
        }
        static void Setup(Button b,string text,int width=215) {
            b.Text=text;b.Size=new Size(width,38);b.Margin=new Padding(0,5,12,5);b.FlatStyle=FlatStyle.System;
        }
        Control Group(string title,Button[] buttons,string[] texts) {
            var group=new GroupBox {Text=title,Dock=DockStyle.Fill,Padding=new Padding(12,8,8,5)};
            var flow=new FlowLayoutPanel {Dock=DockStyle.Fill,WrapContents=false};group.Controls.Add(flow);
            for(int i=0;i<buttons.Length;++i){Setup(buttons[i],texts[i]);flow.Controls.Add(buttons[i]);}return group;
        }
        void LoadBindingLabel() {
            try{package.LoadBindings();devices.Text="设备：已保存两套键鼠；连接时检查四个设备是否在线";}
            catch{devices.Text="设备：尚未配置完整 · 点击“操作识别两套键鼠”";}
        }
        void Add(string message) {
            if(log.TextLength>60000)log.Text=log.Text.Substring(log.TextLength-40000);
            log.AppendText(DateTime.Now.ToString("HH:mm:ss")+"  "+message+Environment.NewLine);
        }
        void ShowState(string message) {
            state.Text=message;
            if(lastDescription!=message){lastDescription=message;Add(message);}
        }
        void Buttons() {
            bool alive=client!=null && client.Target.Alive;
            bool free=!busy && !closing && pending=="";
            bool idle=alive && status!=null && status.State==1 && status.MenuPending==0 && client.CanActivate;
            configure.Enabled=free && !alive;
            launch.Enabled=free && !alive;
            connect.Enabled=free && !alive;
            join.Enabled=ready.Enabled=start.Enabled=free && idle;
            stop.Enabled=end.Enabled=!busy && !closing && alive && client.Touched && (status==null || status.State!=5);
            returnGame.Enabled=refresh.Enabled=!busy && !closing && alive;
            if(client!=null && !client.AutomaticPollingAllowed)refresh.Text="手动刷新状态";else refresh.Text="刷新状态";
            timed.Enabled=free && (status==null || status.State!=3);
            duration.Enabled=timed.Enabled && timed.Checked;
            string warning=journal.Failure ?? (client==null?null:client.StorageFailure);
            if(warning!=null && warning!=storageWarning){storageWarning=warning;Add("记录文件写入失败，停止仍可使用："+warning);}
            if(warning==null)storageWarning=null;
        }
        async Task Run(Func<Task> action) {
            if(busy || closing)return;busy=true;Buttons();
            try{await action();}
            catch(Exception ex){ShowState("操作未完成 · 详情见下方日志");Add(ex.Message);journal.Write("error",ex.ToString());}
            finally{busy=false;Buttons();}
        }
        async Task Connect() {
            if(client!=null) {
                if(client.Target.Alive)throw new InvalidOperationException("已连接原游戏进程");
                client.Target.Dispose();client=null;status=null;pending="";stopAt=0;
            }
            Target chosen=null;
            var found=Target.Find();
            if(found.Length==1)chosen=found[0];
            else {
                foreach(var t in found)t.Dispose();
                throw new InvalidOperationException(found.Length==0?"未找到游戏，请先通过 Steam 启动":"发现多个游戏进程，请保留一个后连接");
            }
            try {
                Add("正在校验游戏版本…");
                await Task.Run(()=>chosen.Verify());
                package.Tool("sf_runtime.dll");
                string loaded=chosen.RuntimePath();
                if(loaded!=null && !String.Equals(loaded,package.Dll,StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("游戏中已加载测试向导或另一版本的输入模块。请正常退出并重新启动游戏，再连接 GUI。");
                string binding=loaded==null?await package.CheckBindings():null;
                client=new Client(package,chosen,journal);chosen=null;
                game.Text="游戏：已连接 PID "+client.Target.Pid;
                devices.Text=loaded==null?"设备：两套键盘和鼠标均已匹配":"设备：沿用原会话绑定；开始时重新检查在线状态";
                if(loaded!=null) {
                    status=await client.Read();Render();
                    if(status.State==5)Add("上次会话已经结束；请正常重启游戏后连接。");
                    if(client.RecoveryReason!=null)Add(client.RecoveryReason);
                    return;
                }
                await client.Command("install",binding);
                SetPending("install",15);await RefreshStatus();
            }catch {
                if(client!=null && !client.Touched){client.Target.Dispose();client=null;status=null;game.Text="游戏：连接未完成，可以重试";}
                throw;
            }finally{if(chosen!=null)chosen.Dispose();}
        }
        void FocusGame() {
            if(client==null)return;
            try {
                bool focused=client.Target.Focus();
                journal.Write("foreground_request",new{pid=client.Target.Pid,confirmed=focused});
                if(!focused)Add("Windows 未确认游戏前台。请点回游戏窗口，保持在当前页面并松开按键。");
            }catch(Exception ex){Add("切回游戏未完成："+ex.Message);journal.Write("foreground_error",ex.Message);}
        }
        async Task Submit(string command) {
            if(client==null)throw new InvalidOperationException("请先连接游戏");
            if(command=="join" || command=="ready" || command=="start") {
                // The explicit click grants the best opportunity to transfer foreground.
                // Never focus from periodic status polling or automatic recovery.
                FocusGame();
                status=await client.Read();
                if(status.State!=1 || status.MenuPending!=0)throw new InvalidOperationException("当前尚未停止接管或菜单请求未结束，请先停止并等待状态完成");
                if(command=="start") {
                    await package.CheckBindings();
                    requestedSeconds=timed.Checked?(int)duration.Value:0;
                }
            }
            if(command=="stop" || command=="detach"){pending="";requestedSeconds=0;}
            await client.Command(command);
            if(command=="start" && requestedSeconds>0)stopAt=clock.ElapsedMilliseconds+(requestedSeconds+20)*1000L;
            SetPending(command,command=="join" || command=="ready"?65:20);
            if(command!="install")FocusGame();
            await RefreshStatus();
        }
        void SetPending(string command,int seconds) {
            pending=command;deadline=clock.ElapsedMilliseconds+seconds*1000;
            ShowState("请求已提交 · 正在等待游戏确认");
        }
        async Task RefreshStatus() {
            status=await client.Read();pollError="";Render();
            if(pending=="")return;
            string command=pending,outcome=status.Outcome(command);
            if(outcome=="pending" && clock.ElapsedMilliseconds<deadline)return;
            pending="";
            journal.Write("outcome",new{command=command,outcome=outcome});
            if(outcome=="success") {
                Add(command=="join"?"P2 已加入；请在游戏内进入选角页。":
                    command=="ready"?"Mio / Zoe 均已准备；请在游戏内确认开始。":
                    command=="install"?"连接完成；本地游玩页可加入 P2。":
                    command=="start"?"双键鼠已开始。"+(requestedSeconds==0?"本次不限时。":"本次限时 "+requestedSeconds+" 秒。"):
                    command=="detach"?"会话结束已确认；再次连接需要重启游戏。":"停止接管已确认。");
                if(command=="start")stopAt=requestedSeconds>0?clock.ElapsedMilliseconds+requestedSeconds*1000L:0;
                if(command=="stop" || command=="detach")stopAt=0;
            }else if(outcome=="failed") {
                Add("游戏未完成 "+command+"："+status.MenuDetail+" / "+status.Detail);
            }else {
                client.MarkUncertain();
                ShowState("请求仍未完成 · 请返回游戏，或停止当前请求");
                Add("等待 "+command+" 超时，未自动重试。结果确认前禁止加入、准备和开始；正常重启游戏可建立新会话。");
            }
        }
        void Render() {
            ShowState(client!=null && !client.AutomaticPollingAllowed?
                status.Title+" · 自动刷新已暂停，正常退出游戏后重新连接":
                status.Title+(client!=null && client.Uncertain?" · 仅清理模式，请重启后继续":""));
            counts.Text="输入包   P1 "+status.P1+"   P2 "+status.P2;
            if(status.State!=2 && status.State!=3)stopAt=0;
        }
        async Task Poll() {
            if(busy || closing || client==null)return;
            if(!client.Target.Alive) {
                client.Target.Dispose();client=null;status=null;pending="";stopAt=0;
                game.Text="游戏：原进程已退出";ShowState("游戏已退出 · 可重新启动并连接");Buttons();return;
            }
            if(!client.AutomaticPollingAllowed && (stopAt<=0 || clock.ElapsedMilliseconds<stopAt)){Buttons();return;}
            busy=true;Buttons();
            try {
                try {
                    await StopTimedIfDue();
                    if(client.AutomaticPollingAllowed)await RefreshStatus();
                }catch(Exception ex) {
                    if(pollError!=ex.Message){pollError=ex.Message;Add("状态读取失败："+ex.Message);journal.Write("poll_error",ex.ToString());}
                    ShowState(client.AutomaticPollingAllowed?"状态暂不可读 · 可尝试停止，详情见日志":"自动刷新已暂停 · 请手动刷新或停止，并正常退出游戏");
                }
                try{await StopTimedIfDue();}
                catch(Exception ex){Add("计时停止未完成："+ex.Message);journal.Write("timed_stop_error",ex.ToString());}
            }finally{busy=false;Buttons();}
        }
        async Task StopTimedIfDue() {
            if(stopAt<=0 || clock.ElapsedMilliseconds<stopAt)return;
            Add("计时测试结束，正在停止接管。");
            stopAt=0;
            try{await client.Command("stop");SetPending("stop",20);}
            catch{client.MarkUncertain(true);throw;}
        }
        async void OnClosing(object sender,FormClosingEventArgs e) {
            if(allowClose || preview)return;
            if(busy){e.Cancel=true;Add("正在执行当前操作，请稍后关闭。");return;}
            if(client==null || !client.Target.Alive || !client.Touched)return;
            if(status!=null && status.State==5 && status.MenuPending==0)return;
            e.Cancel=true;if(closing)return;closing=true;pending="";stopAt=0;timer.Stop();Buttons();
            try {
                Add("关闭前停止接管并检查回读…");
                await client.Command("stop");
                FocusGame();
                long until=clock.ElapsedMilliseconds+12000;
                do {
                    status=await client.Read();Render();
                    if(status.Outcome("stop")=="success") {
                        if(!client.AutomaticPollingAllowed) {
                            Add("已回读停止，但先前未完成的调用可能仍存在。请正常退出游戏后关闭 GUI。");
                            journal.Write("close",new{stop="readback_success_remote_uncertain"});return;
                        }
                        journal.Write("close",new{stop="success"});allowClose=true;Close();return;
                    }
                    await Task.Delay(500);
                }while(client.Target.Alive && clock.ElapsedMilliseconds<until);
                if(!client.Target.Alive){allowClose=true;Close();return;}
                Add("停止仍待游戏处理。请返回游戏等待清理，再关闭窗口；也可正常退出游戏。");
                journal.Write("close",new{stop="pending"});
            }catch(Exception ex) {
                if(!client.Target.Alive){allowClose=true;Close();return;}
                Add("尚未确认停止："+ex.Message+"。请返回游戏按 F8，或正常退出游戏后关闭此窗口。");
                journal.Write("close_error",ex.ToString());
            }finally{closing=false;if(!IsDisposed){timer.Start();Buttons();}}
        }
        internal void Preview(string directory) {
            game.Text="游戏：已连接 PID 26840";
            devices.Text="设备：P1 / P2 键盘和鼠标均已匹配";
            status=new InputStatus {State=1,Error=2,MenuPending=0,P1=8564,P2=4596,Detail="Dual keyboard/mouse running",MenuDetail="menu_both_ready_verified"};
            Render();configure.Enabled=launch.Enabled=connect.Enabled=false;
            join.Enabled=ready.Enabled=returnGame.Enabled=refresh.Enabled=start.Enabled=stop.Enabled=end.Enabled=true;
            Add("P2 已加入；Mio / Zoe 均已准备。");Add("特殊场景会尝试自动恢复；手动停止后可在游戏内按 F9 继续。");
            Program.Snapshot(this,Path.Combine(directory,"main.png"));
            ClientSize=new Size(904,751);Program.Snapshot(this,Path.Combine(directory,"main-minimum.png"));
            status.State=3;Render();join.Enabled=ready.Enabled=start.Enabled=false;Program.Snapshot(this,Path.Combine(directory,"running.png"));
            using(var dialog=new DeviceForm(package,journal)){dialog.PreviewMode=true;Program.Snapshot(dialog,Path.Combine(directory,"devices.png"));}
        }
    }
    internal static class Program {
        internal static string ResolveRoot(string exe) {
            string directory=Path.GetDirectoryName(Path.GetFullPath(exe));
            string parent=Path.GetDirectoryName(directory);
            return String.Equals(Path.GetFileName(directory),"dist",StringComparison.OrdinalIgnoreCase) && parent!=null &&
                File.Exists(Path.Combine(parent,"src","runtime_api.h"))?parent:directory;
        }
        internal static void Snapshot(Form form,string path) {
            form.ShowInTaskbar=false;form.Opacity=0;form.Show();form.PerformLayout();
            using(var bitmap=new Bitmap(form.Width,form.Height)){form.DrawToBitmap(bitmap,new Rectangle(Point.Empty,bitmap.Size));bitmap.Save(path);}
        }
        [STAThread]
        static int Main(string[] args) {
            Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
            try {
                bool created;
                using(var mutex=new Mutex(true,@"Local\SplitFictionDualKbmGui",out created)) {
                    if(!created && args.Length==0){MessageBox.Show("双键鼠 GUI 已经打开。","双影奇境");return 2;}
                    var package=new Package(ResolveRoot(Application.ExecutablePath));
                    if(args.Length==2 && args[0]=="--check") {
                        var rows=new[]{"sf_runtime.dll","sf_control.exe","sf_input_probe.exe"}.Select(name=>new{name=name,hash=Package.Hash(package.Tool(name))}).ToArray();
                        File.WriteAllText(args[1],Json.Encode(new{passed=true,root=package.Root,bundle=package.Version,game_access=false,assets=rows}));
                        return 0;
                    }
                    if(args.Length==2 && args[0]=="--preview") {
                        Directory.CreateDirectory(args[1]);using(var form=new MainForm(package,true))form.Preview(args[1]);return 0;
                    }
                    if(args.Length!=0)throw new ArgumentException("支持 --check 报告路径 或 --preview 图片目录");
                    using(var form=new MainForm(package))Application.Run(form);
                    return 0;
                }
            }catch(Exception ex) {
                if(args.Length>0){Console.Error.WriteLine(ex);return 1;}
                MessageBox.Show(ex.Message,"双影奇境双键鼠 · 启动失败",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;
            }
        }
    }
}
