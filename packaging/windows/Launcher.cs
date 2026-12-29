using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using static VeridDesktop.Common;

namespace VeridDesktop
{
    internal class Launcher : Form
    {
        private Process local;
        private string link;
        private bool closing;
        private Label status;
        private Button open;

        private Launcher(string app,string data)
        {
            Text="Verid · TechABJ";
            Font=new Font("Segoe UI",10);
            Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            BackColor=Paper;
            AutoScaleMode=AutoScaleMode.Dpi;
            StartPosition=FormStartPosition.CenterScreen;
            FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;
            ClientSize=new Size(482,230);
            var heading=Common.Label("Verid",24,14,245,48);
            heading.Font=new Font("Georgia",24);
            Controls.Add(heading);
            Controls.Add(Common.Label("TechABJ   /   "+Common.Version,292,25,168));
            status=Common.Label(T("正在打开本机工作台…","Opening the local workbench…"),26,74,430,42);
            Controls.Add(status);
            Controls.Add(Common.Label(T("关闭此窗口会停止服务，未提交的修改不会保存。","Closing stops this session. Submit changes first."),26,118,440,37));
            open=Common.Button(T("打开工作台","Open Verid"),true);
            open.Location=new Point(321,168);
            open.Enabled=false;
            open.Click+=delegate { Open(); };
            var quit=Common.Button(T("停止服务","Stop service"),false);
            quit.Location=new Point(176,168);
            quit.Click+=delegate { Close(); };
            Controls.Add(open);Controls.Add(quit);
            Shown+=delegate { StartServer(app,data); };
            FormClosing+=delegate {
                closing=true;
                if(local!=null&&!local.HasExited)
                {
                    try { local.StandardInput.WriteLine("stop");local.StandardInput.Close(); }
                    catch(IOException) {}
                    local.WaitForExit(5000);
                }
            };
        }

        private void Open()
        {
            if(link==null)return;
            try { Process.Start(new ProcessStartInfo(link){UseShellExecute=true}); }
            catch {status.Text=T("无法打开默认浏览器。","Could not open your default browser.");}
        }

        private void StartServer(string app,string data)
        {
            local=new Process{StartInfo=Common.Start(app,new[]{"serve","--no-open","--control-stdin","--data-dir",data},true)};
            local.EnableRaisingEvents=true;
            local.OutputDataReceived+=delegate(object sender,DataReceivedEventArgs e){
                if(closing||e.Data==null||!Regex.IsMatch(e.Data,@"\Ahttp://127\.0\.0\.1:\d{1,5}/#[A-Za-z0-9_-]{43}\z"))return;
                BeginInvoke(new Action(delegate {
                    if(closing)return;
                    link=e.Data;
                    status.Text=T("服务仅在本机运行。工作台已就绪。","Running on this computer only. Workbench ready.");
                    open.Enabled=true;Open();
                }));
            };
            local.Exited+=delegate {
                if(!closing)BeginInvoke(new Action(delegate {
                    open.Enabled=false;
                    status.Text=T("服务已停止，请检查数据目录、程序完整性和权限。","Stopped. Check the workspace, integrity and permissions.");
                }));
            };
            local.Start();local.BeginOutputReadLine();local.BeginErrorReadLine();
        }

        [STAThread]
        private static int Main(string[] args)
        {
            Application.EnableVisualStyles();
            try
            {
                Require(State.Pending(Root)==null, "Finish the interrupted operation with the same setup file");
                var state=State.Read(Root);
                string app=state==null?Root:state.Current.DirectoryAt(Root);
                var data=state==null?Safe(Root,"data"):state.Data;
                var doc=Verify(app,state==null?null:state.Current.Manifest);
                var own=Digest(Safe(Root,"Verid.exe"));
                Require(own==doc.files["Verid.exe"] && (state==null || own==state.Launcher),
                        "Launcher checksum mismatch");
                if(args.Length==0)
                {
                    Application.Run(new Launcher(app,data));return 0;
                }
                if(args.Length==2&&args[0]=="--inspect")
                {
                    string path=Path.GetFullPath(args[1]);
                    Require(String.Equals(Path.GetExtension(path),".verid",StringComparison.OrdinalIgnoreCase),
                            "Only .verid evidence packages are accepted here");
                    string summary;
                    int rc=Common.Invoke(app,new[]{"verify",path},out summary);
                    MessageBox.Show(summary,rc==0?"Verid · Verified / 已核验":"Verid · Cannot verify / 核验失败");
                    return rc;
                }
                var argv=args.ToList();
                if(new[]{"serve","check","backup","export","compare","impact","restore","sample"}.Contains(args[0])
                    && !argv.Any(a => a=="--data-dir" || a.StartsWith("--data-dir=",StringComparison.Ordinal)))
                { argv.Add("--data-dir");argv.Add(data); }
                if(args[0]=="serve")
                {
                    using(var p=new Process {StartInfo=Common.Start(app,argv.ToArray(),true,cli:true)})
                    {
                        p.OutputDataReceived+=(s,e)=>{if(e.Data!=null){Console.WriteLine(e.Data);Console.Out.Flush();}};
                        p.ErrorDataReceived+=(s,e)=>{if(e.Data!=null)Console.Error.WriteLine(e.Data);};
                        p.Start();p.BeginOutputReadLine();p.BeginErrorReadLine();
                        if(argv.Contains("--control-stdin"))
                        {
                            System.Threading.Tasks.Task.Run(delegate {
                                try
                                {
                                    string line;
                                    while((line=Console.ReadLine())!=null && line.Trim()!="stop"){}
                                    if(!p.HasExited){p.StandardInput.WriteLine("stop");p.StandardInput.Close();}
                                }
                                catch(InvalidOperationException){}catch(IOException){}
                            });
                        }
                        p.WaitForExit();return p.ExitCode;
                    }
                }
                string output;
                int exit=Common.Invoke(app,argv.ToArray(),out output,cli:true);
                if(exit==0)Console.Write(output);else Console.Error.Write(output);
                return exit;
            }
            catch(Exception e)
            {
                string failure=T("启动失败。请核对安装包和工作区。如安装中断，请用原安装包重试。","Check the package and workspace. If setup was interrupted, repeat it with the same installer.");
                if(args.Length==0 || args[0]=="--inspect")MessageBox.Show(failure,"Verid");
                else Console.Error.WriteLine("Verid · "+e.GetType().Name);
                return 2;
            }
        }
    }
}
