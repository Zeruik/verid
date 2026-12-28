using System;
using System.Drawing;
using System.Diagnostics;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;
using static VeridDesktop.Common;

namespace VeridDesktop
{
    internal sealed class SetupView : Form
    {
        internal readonly TextBox installation=new TextBox(), workspace=new TextBox();
        internal readonly CheckBox desktop=new CheckBox(), menu=new CheckBox(), startup=new CheckBox(),
            association=new CheckBox(), deleteData=new CheckBox();
        internal readonly ComboBox mode=new ComboBox();
        internal readonly Button apply=Common.Button("",true), cancel=Common.Button(T("取消","Cancel"),false);
        internal readonly Label status=Common.Label("",26,487,580,46);
        internal readonly Panel inputs=new Panel();
        internal Func<string,bool> Confirm;
        internal bool Busy;
        internal bool Completed;
        internal string LastError;
        private readonly Button dataBrowse=Common.Button(T("浏览…","Browse…"),false);

        private void Choose(TextBox input)
        {
            using(var pick=new FolderBrowserDialog())
            {
                pick.Description=T("选择可写的本机文件夹","Select a writable local folder");
                pick.ShowNewFolderButton=true;
                if(Directory.Exists(input.Text))pick.SelectedPath=input.Text;
                if(pick.ShowDialog(this)==DialogResult.OK)input.Text=pick.SelectedPath;
            }
        }
        private void Row(int top,string caption,TextBox field,Button browse)
        {
            inputs.Controls.Add(Common.Label(caption,0,top,580));
            field.SetBounds(0,top+30,476,32);
            field.BorderStyle=BorderStyle.FixedSingle;
            browse.SetBounds(488,top+26,90,34);
            browse.Click+=delegate {Choose(field);};
            inputs.Controls.Add(field);inputs.Controls.Add(browse);
        }
        private void Choice(CheckBox box,string caption,int x,int y,int width)
        {
            box.SetBounds(x,y,width,30);box.Text=caption;box.ForeColor=Ink;box.Checked=false;
            inputs.Controls.Add(box);
        }

        private void ResetFields()
        {
            bool install=mode.SelectedIndex==0;
            bool remove=mode.SelectedIndex==2;
            workspace.Enabled=dataBrowse.Enabled=install;
            desktop.Enabled=menu.Enabled=startup.Enabled=association.Enabled=install;
            deleteData.Visible=remove;
            deleteData.Checked=false;
            desktop.Checked=menu.Checked=startup.Checked=association.Checked=false;
            apply.Text=remove?T("卸载","Uninstall"):install?T("安装或升级","Install / update"):T("回退","Roll back");
            try
            {
                var chosen=Location(installation.Text);
                var s=State.Read(chosen);
                if(s==null)
                {
                    status.Text=T("请选择空程序目录。工作区单独保存。","Select an empty program folder. Keep the workspace separate.");
                }
                else
                {
                    workspace.Text=s.Data;
                    desktop.Checked=s.Desktop;menu.Checked=s.Menu;
                    startup.Checked=s.Startup;association.Checked=s.Association;
                    status.Text=T("已安装 ","Installed ")+s.Current.Version+
                        (remove?T(" · 默认保留所有研究数据。"," · Research data will be kept by default."):
                        T(" · 更换工作区会复制数据库并保留原库。"," · A new workspace receives a copy. The original stays intact."));
                }
                if(State.Pending(chosen)!=null)
                    status.Text=T("上次操作中断。请用同一安装包、操作、路径和选项重试。",
                        "Interrupted. Retry with the same installer, action, folders and options.");
            }
            catch {status.Text=T("请选择有效的本机目录。","Select a valid local folder.");}
        }

        internal SetupView(string parent=null)
        {
            Text=T("Verid 安装与维护","Verid setup and maintenance");
            Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            Font=new Font("Segoe UI",10);
            BackColor=Paper;ForeColor=Ink;
            AutoScaleMode=AutoScaleMode.Dpi;
            StartPosition=FormStartPosition.CenterScreen;
            AutoScroll=true;
            FormBorderStyle=FormBorderStyle.FixedSingle;
            MaximizeBox=false;ClientSize=new Size(634,616);
            var banner=new Panel{BackColor=Ink,Left=0,Top=0,Width=634,Height=96};
            var mark=new PictureBox{Left=22,Top=21,Width=54,Height=54,
                Image=Icon.ToBitmap(),SizeMode=PictureBoxSizeMode.Zoom};
            banner.Controls.Add(mark);
            var heading=Common.Label("Verid",85,10,240,46);
            heading.ForeColor=Paper;heading.Font=new Font("Georgia",24);
            var by=Common.Label("TechABJ    /    zeruik@qq.com",87,53,310,27);by.ForeColor=Gold;
            var ver=Common.Label("v"+Common.Version+"    /    Windows x64",405,18,204,27);ver.ForeColor=Paper;
            var trust=Common.Label(T("当前用户  ·  未签名","Per user  ·  Unsigned"),405,49,204,27);trust.ForeColor=Gold;
            banner.Controls.AddRange(new Control[]{heading,by,ver,trust});Controls.Add(banner);
            inputs.SetBounds(27,114,582,375);
            inputs.Controls.Add(Common.Label(T("操作","Action"),0,0,110));
            mode.DropDownStyle=ComboBoxStyle.DropDownList;
            mode.SetBounds(120,0,458,34);
            mode.Items.AddRange(new object[]{T("新安装或升级现有版本","Install or update Verid"),
                T("回退至上一个已校验版本","Roll back to the previous verified version"),
                T("卸载此目录中的 Verid","Remove this installation")});
            inputs.Controls.Add(mode);
            Row(43,T("程序目录  ·  可以选择其他磁盘","Program folder  ·  other local drives supported"),installation,
                Common.Button(T("浏览…","Browse…"),false));
            Row(114,T("研究工作区  ·  与程序分离","Research workspace  ·  separate from the program"),workspace,dataBrowse);
            inputs.Controls.Add(Common.Label(T("可选集成  ·  只对当前账户生效","Optional integration  ·  current account only"),0,191,576));
            Choice(desktop,T("桌面快捷方式","Desktop shortcut"),0,223,280);
            Choice(menu,T("开始菜单","Start menu shortcut"),287,223,289);
            Choice(startup,T("登录时启动 Verid","Start at sign-in"),0,257,282);
            Choice(association,T("关联 .verid，仅用于核验","Open .verid for verification"),287,257,292);
            Choice(deleteData,T("同时删除上方工作区中的 Verid 数据库（不可撤销）",
                "Also delete the Verid database shown above (irreversible)"),0,299,578);
            deleteData.ForeColor=Color.FromArgb(150,52,40);
            inputs.Controls.Add(Common.Label(T("请保留本安装包，后续可用于升级、回退或卸载。",
                "Keep this setup file to update, roll back or uninstall later."),0,342,578));
            string local=parent??Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            workspace.Text=Path.Combine(local,"Verid","Workspace");
            installation.Text=Path.Combine(local,"Programs","Verid");
            mode.SelectedIndexChanged+=delegate {ResetFields();};
            installation.TextChanged+=delegate {ResetFields();};
            mode.SelectedIndex=0;
            Controls.Add(inputs);
            status.ForeColor=Color.FromArgb(79,76,107);Controls.Add(status);
            apply.SetBounds(450,551,154,40);cancel.SetBounds(314,551,124,40);
            Controls.AddRange(new Control[]{cancel,apply});
            Confirm=msg=>MessageBox.Show(this,msg,"Verid",MessageBoxButtons.YesNo,
                MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)==DialogResult.Yes;
            apply.Click+=delegate {Run();};
            cancel.Click+=delegate {Close();};
            CancelButton=cancel;
            FormClosing+=(s,e)=>{if(Busy)e.Cancel=true;};
        }

        private async void Run()
        {
            if(Busy)return;
            var op=new[]{"install","rollback","uninstall"}[mode.SelectedIndex];
            var request=new Options {Root=installation.Text,Data=workspace.Text,Desktop=desktop.Checked,
                Menu=menu.Checked,Startup=startup.Checked,Association=association.Checked};
            if(op=="uninstall")
            {
                if(!Confirm(T("卸载此程序目录中的 Verid？\n","Remove this Verid installation?\n")+request.Root))return;
                if(deleteData.Checked)
                {
                    if(!Confirm(T("永久删除以下数据库？\n","Permanently delete this database?\n")+
                        Path.Combine(request.Data,"verid.sqlite3")))return;
                    request.DeleteData=true;
                }
            }
            Busy=true;Completed=false;LastError=null;
            apply.Enabled=inputs.Enabled=cancel.Enabled=false;
            status.Text=T("正在校验文件并处理，请稍候…","Verifying files and applying the change…");
            try
            {
                var result=await Task.Run(()=>Engine.Execute(op,request));
                ResetFields();Completed=true;
                status.Text=op=="uninstall"?T("已卸载。","Removed. ")+(request.DeleteData?
                    T("已按要求删除数据库。","Database removed by request."):T("研究数据已保留。","Research data preserved.")):
                    T("完成。请在程序目录打开 Verid.exe。","Ready. Open Verid.exe in the program folder.");
                if(result.Contains("retained"))status.Text+=" "+result;
                cancel.Text=T("关闭","Close");
            }
            catch(Exception e)
            {
                LastError=e.GetType().Name;
                status.Text=T("操作未完成。","Could not complete. ")+(e is InvalidOperationException?
                    e.Message:T("请确认目录可写且没有被占用。","Check writable paths and close running instances."));
            }
            finally{Busy=false;apply.Enabled=inputs.Enabled=cancel.Enabled=true;}
        }
    }

    internal static class SetupProgram
    {
        [STAThread]
        internal static int Main(string[] args)
        {
            Application.EnableVisualStyles();
            try
            {
                if(args.Length==0){Application.Run(new SetupView());return 0;}
                if(args.Length==1 && args[0]=="--verify-setup")
                {
                    using(var payload=System.Reflection.Assembly.GetExecutingAssembly().GetManifestResourceStream("verid.zip"))
                        Require(payload!=null && Digest(payload)==Engine.PayloadHash,"Setup checksum mismatch");
                    Console.WriteLine("Verid "+Common.Version+" payload SHA-256 "+Engine.PayloadHash);
                    return 0;
                }
                // CLI upgrades keep existing integrations without writing them. No CLI database deletion.
                if(args.Length==3&&args[0]=="--install")
                {
                    Console.WriteLine(Engine.Execute("install",new Options{Root=args[1],Data=args[2],PreserveIntegrations=true}));return 0;
                }
                if(args.Length==2&&(args[0]=="--rollback"||args[0]=="--uninstall"))
                {
                    Console.WriteLine(Engine.Execute(args[0].Substring(2),new Options{Root=args[1]}));return 0;
                }
                return 2;
            }
            catch(Exception e)
            {
                if(args.Length==0)MessageBox.Show("Verid could not start.","Verid");
                else Console.Error.WriteLine("Verid · "+e.GetType().Name+" · "+(e is InvalidOperationException?e.Message:"Operation failed"));
                return 2;
            }
        }
    }
}
