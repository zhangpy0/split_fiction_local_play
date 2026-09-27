using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace SplitKbm {
    internal sealed class Device {
        internal string Path,Type;
        internal static Device[] Parse(string text) {
            var rows=new System.Web.Script.Serialization.JavaScriptSerializer().DeserializeObject(text) as object[];
            if(rows==null)throw new InvalidDataException("设备列表格式异常");
            return rows.Select(item=>{
                var row=(Dictionary<string,object>)item;
                string type=Json.Text(row,"type"),path=Json.Text(row,"path");
                if(type!="keyboard" && type!="mouse")throw new InvalidDataException("设备类型异常");
                return new Device {Path=path,Type=type};
            }).ToArray();
        }
    }
    internal sealed class DeviceBindings {
        internal static readonly string[] Names={"keyboard0","mouse0","keyboard1","mouse1"};
        internal static readonly string[] Labels={"P1 键盘","P1 鼠标","P2 键盘","P2 鼠标"};
        internal readonly Dictionary<string,string> Paths;
        internal DeviceBindings(Dictionary<string,string> paths){Paths=paths;}
        internal static DeviceBindings Parse(string text) {
            var row=Json.Object(text);
            var paths=Names.ToDictionary(name=>name,name=>Json.Text(row,name));
            var result=new DeviceBindings(paths);result.Encode();return result;
        }
        internal byte[] Encode() {
            if(Paths.Count!=4 || Names.Any(name=>!Paths.ContainsKey(name)) ||
               Paths.Values.Distinct(StringComparer.OrdinalIgnoreCase).Count()!=4)throw new InvalidDataException("需要四个不同设备");
            var result=new byte[8200];
            using(var stream=new MemoryStream(result))
            using(var writer=new BinaryWriter(stream,Encoding.Unicode)) {
                writer.Write(1);writer.Write(4);
                foreach(var name in Names) {
                    string value=Paths[name];
                    if(value==null || value.Length<5 || !value.StartsWith(@"\\?\",StringComparison.Ordinal) ||
                       value.Any(c=>c<32 || Char.IsSurrogate(c)))throw new InvalidDataException("设备路径无效");
                    var bytes=Encoding.Unicode.GetBytes(value);
                    if(bytes.Length>2046)throw new InvalidDataException("设备路径过长");
                    writer.Write(bytes);writer.Write(new byte[2048-bytes.Length]);
                }
            }
            return result;
        }
        internal void ValidatePresent(Device[] rows) {
            Encode();
            for(int i=0;i<4;++i)if(rows.Count(d=>String.Equals(d.Path,Paths[Names[i]],StringComparison.OrdinalIgnoreCase) &&
                d.Type==(i%2==0?"keyboard":"mouse"))!=1)throw new InvalidDataException(Labels[i]+" 已断开，请重新识别设备");
        }
    }
    internal static class Devices {
        internal static async Task<Device[]> List(Package package) {
            var r=await Runner.Run(package.Tool("sf_input_probe.exe"),new[]{"--json"},10);Runner.Require(r);return Device.Parse(r.Output);
        }
        internal static string Identify(string text,string kind,IEnumerable<string> selected,Device[] present) {
            var data=Json.Object(text);
            if(Json.Int(data,"version")!=1 || Json.Text(data,"type")!=kind ||
               !(data["registrations_removed"] is bool) || !(bool)data["registrations_removed"])
                throw new InvalidDataException("设备采集未正常结束");
            string status=Json.Text(data,"status");
            if(status!="selected") {
                if(status=="timeout")throw new InvalidOperationException("未收到足够输入，请按松 W 两次或来回移动鼠标");
                if(status=="ambiguous")throw new InvalidOperationException("多台设备同时操作，请只操作当前提示的设备");
                if(status=="devices_changed")throw new InvalidOperationException("识别期间设备连接发生变化，请重试");
                throw new InvalidOperationException("设备识别失败："+status);
            }
            var candidates=new List<string>();var paths=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach(var item in Json.Array(data,"devices")) {
                var row=(Dictionary<string,object>)item;string path=Json.Text(row,"path");
                if(!paths.Add(path))throw new InvalidDataException("重复设备记录");
                int taps=Json.Int(row,"taps"),motions=Json.Int(row,"motions"),distance=Json.Int(row,"distance");
                if(taps<0 || motions<0 || distance<0)throw new InvalidDataException("设备计数无效");
                bool qualified=kind=="keyboard"?taps>=2:motions>=4 && distance>=60;
                if(!(row["qualified"] is bool) || (bool)row["qualified"]!=qualified)throw new InvalidDataException("识别判据不一致");
                if(qualified)candidates.Add(path);
            }
            if(candidates.Count!=1)throw new InvalidDataException("没有唯一的可用设备");
            string chosen=candidates[0];
            if(selected.Contains(chosen,StringComparer.OrdinalIgnoreCase))throw new InvalidOperationException("这台设备已分配，请换另一台键盘或鼠标");
            if(present.Count(d=>String.Equals(d.Path,chosen,StringComparison.OrdinalIgnoreCase) && d.Type==kind)!=1)
                throw new InvalidOperationException("刚识别的设备已经断开，请重试");
            return chosen;
        }
    }
    internal sealed class DeviceForm : Form {
        internal bool PreviewMode;
        protected override bool ShowWithoutActivation {get{return PreviewMode;}}
        readonly Package package;readonly Journal journal;
        readonly Label hint=new Label();
        readonly Label[] values=new Label[4];
        readonly Button identify=new Button(),save=new Button(),cancel=new Button();
        readonly ProgressBar progress=new ProgressBar();
        readonly Dictionary<string,string> selected=new Dictionary<string,string>();
        readonly Timer timer=new Timer {Interval=200};
        DateTime began;int step;bool busy,cancelled,allowClose;
        internal DeviceBindings Selection;
        internal DeviceForm(Package p,Journal j) {
            package=p;journal=j;
            Text="按操作识别两套键鼠";Font=new Font("Microsoft YaHei UI",10);
            ClientSize=new Size(690,420);MinimumSize=new Size(640,440);
            StartPosition=FormStartPosition.CenterParent;BackColor=Color.FromArgb(245,247,250);
            var layout=new TableLayoutPanel {Dock=DockStyle.Fill,Padding=new Padding(24),ColumnCount=1,RowCount=7};
            layout.RowStyles.Add(new RowStyle(SizeType.Absolute,70));
            for(int i=0;i<4;++i)layout.RowStyles.Add(new RowStyle(SizeType.Absolute,45));
            layout.RowStyles.Add(new RowStyle(SizeType.Absolute,30));layout.RowStyles.Add(new RowStyle(SizeType.Percent,100));
            hint.Dock=DockStyle.Fill;hint.ForeColor=Color.FromArgb(24,82,125);layout.Controls.Add(hint);
            for(int i=0;i<4;++i) {
                values[i]=new Label {Text=DeviceBindings.Labels[i]+"：等待识别",Dock=DockStyle.Fill,AutoEllipsis=true};
                layout.Controls.Add(values[i]);
            }
            progress.Dock=DockStyle.Fill;progress.Maximum=6000;layout.Controls.Add(progress);
            var buttons=new FlowLayoutPanel {Dock=DockStyle.Fill,Padding=new Padding(0,12,0,0)};
            identify.Text="开始识别 P1 键盘";identify.Size=new Size(230,38);
            save.Text="保存设备";save.Size=new Size(120,38);save.Enabled=false;
            cancel.Text="取消";cancel.Size=new Size(100,38);
            buttons.Controls.AddRange(new Control[]{identify,save,cancel});layout.Controls.Add(buttons);Controls.Add(layout);
            identify.Click+=async(s,e)=>await Identify();
            save.Click+=async(s,e)=>await Save();
            cancel.Click+=(s,e)=>Close();
            FormClosing+=(s,e)=>{if(busy && !allowClose){e.Cancel=true;cancelled=true;hint.Text="等待本次采集结束后取消，不保存设备";}};
            FormClosed+=(s,e)=>timer.Dispose();
            timer.Tick+=(s,e)=>progress.Value=Math.Max(0,Math.Min(6000,(int)(DateTime.UtcNow-began).TotalMilliseconds));
            Prompt();
        }
        void Prompt() {
            if(step==4){hint.Text="四个设备已识别。点击保存后，下次连接使用这两套键鼠。";identify.Enabled=false;save.Enabled=true;return;}
            hint.Text="仅操作 "+DeviceBindings.Labels[step]+"："+(step%2==0?"连续按下并松开 W 至少两次":"来回移动鼠标，不要点击")+
                "。\n点击下面按钮后开始采集，共 6 秒。其他设备保持不动。";
            identify.Text="开始识别 "+DeviceBindings.Labels[step];
        }
        async Task Identify() {
            if(busy || step>=4)return;busy=true;identify.Enabled=false;began=DateTime.UtcNow;timer.Start();
            try {
                string kind=step%2==0?"keyboard":"mouse";
                var r=await Runner.Run(package.Tool("sf_input_probe.exe"),new[]{"--identify",kind,"6"},12);
                Runner.Require(r);journal.Write("device_identification",new{role=DeviceBindings.Labels[step],sample=r.Output});
                if(cancelled)return;
                var present=await Devices.List(package);if(cancelled)return;
                string path=Devices.Identify(r.Output,kind,selected.Values,present);
                selected.Add(DeviceBindings.Names[step],path);values[step].Text=DeviceBindings.Labels[step]+"：已识别  "+path;++step;Prompt();
            }catch(Exception ex){hint.Text=ex.Message+"\n请停止其他设备操作，点击按钮重试。";journal.Write("device_error",ex.Message);}
            finally {
                timer.Stop();progress.Value=0;busy=false;
                if(cancelled){allowClose=true;Close();}else identify.Enabled=step<4;
            }
        }
        async Task Save() {
            if(busy)return;busy=true;save.Enabled=false;
            try {
                var result=new DeviceBindings(new Dictionary<string,string>(selected));
                result.ValidatePresent(await Devices.List(package));
                if(cancelled)return;
                package.SaveBindings(result);Selection=result;journal.Write("devices",result.Paths);
                allowClose=true;DialogResult=DialogResult.OK;Close();
            }catch(Exception ex){hint.Text=ex.Message;save.Enabled=true;}
            finally {busy=false;if(cancelled){allowClose=true;Close();}}
        }
    }
}
