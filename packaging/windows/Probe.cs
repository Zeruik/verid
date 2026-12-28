// Only linked into the local test executable. Never included in a release.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Threading;
using System.Windows.Forms;
using static VeridDesktop.Common;

namespace VeridDesktop
{
    internal static class Probe
    {
        static void Pump(SetupView form)
        {
            var watch=Stopwatch.StartNew();
            while(form.Busy && watch.ElapsedMilliseconds<240000)
            { Application.DoEvents(); Thread.Sleep(20); }
            Require(!form.Busy && form.Completed, "Form operation failed · "+form.status.Text);
        }

        static SetupView View(string root)
        {
            var form=new SetupView(root);
            form.StartPosition=FormStartPosition.Manual;
            form.Location=new Point(-28000,-28000);
            form.ShowInTaskbar=false;
            form.Show();
            Application.DoEvents();
            Require(!form.startup.Checked&&!form.desktop.Checked&&!form.menu.Checked
                &&!form.association.Checked&&!form.deleteData.Checked,"Setting was unexpectedly enabled");
            return form;
        }
        static void Picture(SetupView form,string file)
        {
            using(var image=new Bitmap(form.ClientSize.Width,form.ClientSize.Height))
            {
                form.FormBorderStyle=FormBorderStyle.None;
                form.PerformLayout();Application.DoEvents();
                form.DrawToBitmap(image,new Rectangle(0,0,image.Width,image.Height));
                image.Save(file,ImageFormat.Png);
            }
        }

        static void Pictures(string root)
        {
            foreach(bool chinese in new[]{true,false})
            {
                Common.Chinese=chinese;
                using(var form=View(root))
                {
                    // Substitute non-personal example strings in a separate preview only.
                    form.installation.Text="";
                    form.workspace.Text="";
                    form.status.Text=Common.T("请选择空程序目录。工作区单独保存。",
                        "Select an empty program folder. Keep the workspace separate.");
                    Picture(form,Path.Combine(root,chinese?"setup-zh.png":"setup-en.png"));
                }
            }
        }

        [STAThread]
        internal static int Main(string[] args)
        {
            try
            {
                Application.EnableVisualStyles();
                var root=Location(args[0]);
                var work=Path.GetFullPath(Path.Combine(Environment.CurrentDirectory,".work","windows"))+"\\";
                if(args.Length==3)
                {
                    Require(root.StartsWith(work,StringComparison.OrdinalIgnoreCase)&&Directory.Exists(root),
                            "Use a private Verid test directory");
                    Engine.Execute(args[1], new Options{Root=Path.Combine(root,"app"), Data=Path.Combine(root,"data"),
                        StopAt=args[2],PreserveIntegrations=true});
                    return 0;
                }
                Require(root.StartsWith(work,StringComparison.OrdinalIgnoreCase)&&!Directory.Exists(root),"Use a fresh project test directory");
                Directory.CreateDirectory(root);
                if(args.Length==2 && args[1]=="--pictures"){Pictures(root);return 0;}
                string target=Path.Combine(root,"程序 目录");
                string data=Path.Combine(root,"研究 数据");
                Common.Chinese=true;
                using(var form=View(root))
                {
                    form.installation.Text=target;form.workspace.Text=data;
                    form.cancel.PerformClick();Application.DoEvents();
                    Require(!Directory.Exists(target)&&!Directory.Exists(data),"Cancel wrote to disk");
                }
                Console.WriteLine("PASS cancel before installation, all integrations off");
                using(var form=View(root))
                {
                    form.installation.Text=target;form.workspace.Text=data;
                    form.apply.PerformClick();Pump(form);
                    Require(File.Exists(Path.Combine(target,"Verid.exe")),"No installed launcher");
                }
                Console.WriteLine("PASS Windows Forms install at user-selected path");
                var before=State.Read(target);
                try
                {
                    Engine.Execute("install",new Options{Root=target,Data=data,SimulateInterruption=true});
                    throw new Exception("Interruption not reached");
                }
                catch(InvalidOperationException failure)
                {
                    Require(failure.Message.StartsWith("Test interruption"),"Unexpected interruption");
                }
                Require(State.Read(target).Current.Folder==before.Current.Folder,"Old release not preserved");
                Common.Verify(before.Current.DirectoryAt(target),before.Current.Manifest);
                Console.WriteLine("PASS controlled failure before activation, old payload intact");
                using(var form=View(root))
                {
                    form.installation.Text=target;
                    form.mode.SelectedIndex=2;
                    form.Confirm=msg=>false;
                    form.apply.PerformClick();Application.DoEvents();
                    Require(File.Exists(Path.Combine(target,"Verid.exe")),"Cancellation removed the program");
                    form.Confirm=msg=>true;form.apply.PerformClick();Pump(form);
                    Require(!File.Exists(Path.Combine(target,"Verid.exe")),"Uninstall did not remove launcher");
                    Require(Directory.Exists(data),"Default uninstall removed workspace");
                }
                Console.WriteLine("PASS Windows Forms cancelled uninstall, then uninstall preserving data");
                Pictures(root);
                return 0;
            }
            catch(Exception ex){Console.Error.WriteLine(ex.GetType().Name+" · "+ex.Message);return 1;}
        }
    }
}
