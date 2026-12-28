using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using Microsoft.Win32;
using static VeridDesktop.Common;

namespace VeridDesktop
{
    internal sealed class Options
    {
        public string Root, Data;
        public bool Desktop, Menu, Startup, Association, DeleteData;
        // Only the self-test build uses an injected failure. No operating system shell setting is altered.
        public bool SimulateInterruption, PreserveIntegrations;
        public string StopAt;
    }

    internal static class ShellLinks
    {
        private const string Pid = @"Software\Classes\TechABJ.Verid.Evidence.1";
        private const string Extension = @"Software\Classes\.verid";
        private const string ClassName = "TechABJ.Verid.Evidence.1";

        private static void Link(string exe, Environment.SpecialFolder location, bool add, bool owned)
        {
            if (!add && !owned) return;
            string folder=Environment.GetFolderPath(location);
            Require(!String.IsNullOrWhiteSpace(folder) && Directory.Exists(folder), "Shell folder unavailable");
            var path=Safe(folder,"Verid.lnk");
            bool exists=File.Exists(path);
            if(!add&&!exists)return;
            var shellType=Type.GetTypeFromProgID("WScript.Shell");
            Require(shellType!=null,"Windows shortcut support unavailable");
            dynamic shell=Activator.CreateInstance(shellType);
            dynamic link=shell.CreateShortcut(path);
            if(exists && (!owned || !String.Equals((string)link.TargetPath,exe,StringComparison.OrdinalIgnoreCase)
                    || !String.IsNullOrEmpty((string)link.Arguments)))
            {
                if(add)throw new InvalidOperationException("A different Verid shortcut already exists");
                return;
            }
            if(add)
            {
                link.TargetPath=exe;
                link.WorkingDirectory=Path.GetDirectoryName(exe);
                link.Description="Verid · TechABJ";
                link.IconLocation=exe+",0";
                link.Save();
            }
            else File.Delete(path);
        }

        private static void Association(string exe,bool add,bool owned)
        {
            if(!add&&!owned)return;
            var command=Quote(exe)+" --inspect \"%1\"";
            string path=Pid+@"\shell\open\command";
            using(var ext=Registry.CurrentUser.OpenSubKey(Extension))
            using(var pid=Registry.CurrentUser.OpenSubKey(Pid))
            using(var cmd=Registry.CurrentUser.OpenSubKey(path))
            {
                if(ext!=null||pid!=null)
                {
                    bool correct=owned && ext!=null && cmd!=null && Object.Equals(ext.GetValue(""),ClassName)
                        && Object.Equals(cmd.GetValue(""),command);
                    if(!correct)
                    {
                        if(add)throw new InvalidOperationException(".verid is already registered");
                        return;
                    }
                }
            }
            if(add)
            {
                using(var key=Registry.CurrentUser.CreateSubKey(Pid))key.SetValue("","Verid evidence archive");
                using(var key=Registry.CurrentUser.CreateSubKey(path))key.SetValue("",command);
                using(var key=Registry.CurrentUser.CreateSubKey(Extension))key.SetValue("",ClassName);
            }
            else
            {
                // Keep any non-Verid keys, values or subkeys added by the user.
                foreach(string keyName in new[]{Extension,path,Pid+@"\shell\open",Pid+@"\shell",Pid})
                {
                    bool empty=false;
                    using(var key=Registry.CurrentUser.OpenSubKey(keyName,true))
                    {
                        if(key==null)continue;
                        if(keyName==Extension||keyName==path||keyName==Pid)key.DeleteValue("",false);
                        empty=key.ValueCount==0 && key.SubKeyCount==0;
                    }
                    if(empty)Registry.CurrentUser.DeleteSubKey(keyName,false);
                }
            }
        }

        internal static void Apply(string root, State old, State next)
        {
            var exe=Safe(root,"Verid.exe");
            old=old??new State(); next=next??new State();
            Link(exe,Environment.SpecialFolder.DesktopDirectory,next.Desktop,old.Desktop);
            Link(exe,Environment.SpecialFolder.Programs,next.Menu,old.Menu);
            Link(exe,Environment.SpecialFolder.Startup,next.Startup,old.Startup);
            Association(exe,next.Association,old.Association);
        }
    }

    internal static class Engine
    {
        internal const string PayloadHash="@PAYLOAD_SHA@";

        private static void EmptyOnly(string folder)
        {
            if(!Directory.Exists(folder))return;
            try { Directory.Delete(folder,false); } catch(IOException) {} catch(UnauthorizedAccessException) {}
        }

        private static void RemoveFiles(string under, IEnumerable<string> names)
        {
            var folders=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach(string name in names)
            {
                string path=Safe(under,name);
                if(File.Exists(path))File.Delete(path);
                string parent=Path.GetDirectoryName(path);
                while(!String.Equals(parent,under,StringComparison.OrdinalIgnoreCase))
                {
                    Require(parent.StartsWith(under+"\\",StringComparison.OrdinalIgnoreCase),"Unexpected parent");
                    folders.Add(parent);
                    parent=Path.GetDirectoryName(parent);
                }
            }
            foreach(var f in folders.OrderByDescending(p=>p.Length))EmptyOnly(f);
            EmptyOnly(under);
        }

        private static int RemoveRelease(string root, Release old)
        {
            if(old==null)return 0;
            string app=old.DirectoryAt(root);
            if(!Directory.Exists(app))return 0;
            var inventory=ReadManifest(app,old.Manifest);
            var known=new List<string>();
            int kept=0;
            foreach(var entry in inventory.files)
            {
                string path=Safe(app,entry.Key);
                if(!File.Exists(path))continue;
                if(Digest(path)==entry.Value)known.Add(entry.Key);
                else kept++;
            }
            known.Add("manifest.json");
            RemoveFiles(app,known);
            return kept;
        }

        private static Release Candidate(string suffix)
        {
            using(var payload=Assembly.GetExecutingAssembly().GetManifestResourceStream("verid.zip"))
            {
                Require(payload!=null && Digest(payload)==PayloadHash, "Setup checksum mismatch");
                payload.Position=0;
                using(var zip=new ZipArchive(payload,ZipArchiveMode.Read))
                using(var input=zip.GetEntry("manifest.json").Open())
                    return new Release {Folder="app-"+suffix,Version=Common.Version,Manifest=Digest(input)};
            }
        }

        private static void Stage(string app, Release incoming, bool retry)
        {
            Require(retry || (!Directory.Exists(app)&&!File.Exists(app)), "Destination already exists");
            Directory.CreateDirectory(app);
            using(var payload=Assembly.GetExecutingAssembly().GetManifestResourceStream("verid.zip"))
            using(var zip=new ZipArchive(payload,ZipArchiveMode.Read))
            {
                var names = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                foreach(var member in zip.Entries)
                {
                    string target=Safe(app,member.FullName);
                    Require(names.Add(member.FullName) && member.Length<=64*1024*1024,"Unexpected payload");
                    Directory.CreateDirectory(Path.GetDirectoryName(target));
                    using(var input=member.Open())
                    {
                        if(retry && File.Exists(target))
                        {
                            Require(Digest(input)==Digest(target), "Changed interrupted file retained");
                            continue;
                        }
                        using(var output=new FileStream(target,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                            input.CopyTo(output);
                    }
                }
                var doc=Verify(app,incoming.Manifest);
                Require(doc.version==Common.Version && doc.files.Count+1==names.Count, "Payload version mismatch");
                // Never run an interrupted extraction containing unrecognised modules.
                if(retry)CheckContents(app,"",names);
            }
        }

        private static void CheckContents(string root,string prefix,HashSet<string> names)
        {
            foreach(string path in Directory.EnumerateFileSystemEntries(prefix==""?root:Safe(root,prefix.TrimEnd('/'))))
            {
                string relative=prefix+Path.GetFileName(path);
                string checkedPath=Safe(root,relative);
                if(Directory.Exists(checkedPath))
                {
                    Require(names.Any(n=>n.StartsWith(relative+"/",StringComparison.OrdinalIgnoreCase)),"Unexpected directory");
                    CheckContents(root,relative+"/",names);
                }
                else Require(names.Contains(relative),"Unexpected program file");
            }
        }

        private static void Migrate(string from, string to, string app, bool retry)
        {
            if(String.Equals(from,to,StringComparison.OrdinalIgnoreCase))return;
            var db=Safe(from,"verid.sqlite3");
            if(!File.Exists(db))return;
            var target=Safe(to,"verid.sqlite3");
            if(retry && File.Exists(target))
            {
                string a,b;
                Require(Common.Invoke(app,new[]{"check","--data-dir",from},out a)==0 &&
                        Common.Invoke(app,new[]{"check","--data-dir",to},out b)==0 && a==b,
                        "Migration stopped. Target differs from source.");
                return;
            }
            Require(!File.Exists(target),"Target workspace is not empty");
            string output;
            Require(Common.Invoke(app,new[]{"backup","--data-dir",from,target},out output)==0,
                    "Migration failed. Original data retained.");
        }

        private static void CheckDatabase(string app, string data)
        {
            if(!File.Exists(Safe(data,"verid.sqlite3")))return;
            string result;
            Require(Common.Invoke(app,new[]{"check","--data-dir",data},out result)==0,
                    "Database needs a compatible version. Original data retained.");
        }

        private static void CheckNotRunning(string root)
        {
            foreach (var dir in new[]{root})
            {
                var file = Safe(dir,"Verid.exe");
                if(!File.Exists(file))continue;
                try { using(var lockFile=File.Open(file,FileMode.Open,FileAccess.ReadWrite,FileShare.None)){} }
                catch(IOException) { throw new InvalidOperationException("Close Verid before continuing"); }
            }
        }

        private static void StopForProbe(Options options,string step)
        {
            // Only Probe.cs supplies this private in-process test option.
            if(options.StopAt==step)Environment.Exit(86);
        }

        private static void PublishLauncher(string root, string app, string expected, string suffix)
        {
            string exe=Safe(root,"Verid.exe");
            if(File.Exists(exe) && Digest(exe)==expected)return;
            string staged=Safe(root,"launcher-"+suffix+".tmp");
            if(!File.Exists(staged))File.Copy(Safe(app,"Verid.exe"),staged,false);
            Require(Digest(staged)==expected,"Launcher copy failed");
            if(File.Exists(exe))File.Replace(staged,exe,null);
            else File.Move(staged,exe);
        }

        private static void Record(string path,State next,bool retry)
        {
            byte[] bytes=next.Bytes();
            if(retry)
            {
                Require(File.Exists(path)&&new FileInfo(path).Length==bytes.Length &&
                        File.ReadAllBytes(path).SequenceEqual(bytes),
                        "Retry with the same setup, operation, paths and options");
                return;
            }
            using(var file=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))
            {
                file.Write(bytes,0,bytes.Length);
                file.Flush(true);
            }
        }

        private static string Update(string root,string mode,Options o,State prior,string pending)
        {
            bool rollback=mode=="rollback",retry=pending!=null;
            Require(!rollback || (prior!=null && prior.Previous!=null),"No previous version available");
            string prefix="verid-"+mode+"-";
            Require(!retry || pending.StartsWith(prefix,StringComparison.Ordinal),"Retry the interrupted operation first");
            string suffix=retry?pending.Substring(prefix.Length,20):Guid.NewGuid().ToString("N").Substring(0,20);
            string journal=Safe(root,prefix+suffix+".pending"), pointer=Safe(root,StateFile);
            string data=rollback?prior.Data:Location(o.Data);
            Common.CheckSeparate(root,data);
            var incoming=rollback?prior.Previous:Candidate(suffix);
            string app=incoming.DirectoryAt(root);
            if(!rollback && prior!=null)
                Require(incoming.Folder!=prior.Current.Folder && (prior.Previous==null ||
                        incoming.Folder!=prior.Previous.Folder),"Candidate overlaps an installed release");
            bool retain=rollback||o.PreserveIntegrations;
            var prefs=prior??new State();
            var next=new State{Product="Verid",Format=1,Current=incoming,
                Previous=prior==null?null:prior.Current,Data=data,Parent=prior==null?null:Digest(pointer),
                Desktop=retain?prefs.Desktop:o.Desktop,Menu=retain?prefs.Menu:o.Menu,
                Startup=retain?prefs.Startup:o.Startup,Association=retain?prefs.Association:o.Association};
            if(rollback)next.Launcher=Verify(app,incoming.Manifest).files["Verid.exe"];
            else
            {
                using(var payload=Assembly.GetExecutingAssembly().GetManifestResourceStream("verid.zip"))
                using(var zip=new ZipArchive(payload,ZipArchiveMode.Read))
                using(var stream=zip.GetEntry("Verid.exe").Open())next.Launcher=Digest(stream);
            }
            string exe=Safe(root,"Verid.exe");
            if(prior!=null)
                Require(File.Exists(exe)&&(Digest(exe)==prior.Launcher||(retry&&Digest(exe)==next.Launcher)),
                        "Launcher ownership check failed");
            else if(File.Exists(exe))Require(retry&&Digest(exe)==next.Launcher,"Unexpected launcher");
            Record(journal,next,retry);
            StopForProbe(o,"record");
            // Keep the marker on interrupted extraction. Do not erase or trust partial files.
            if(!rollback)Stage(app,incoming,retry);
            StopForProbe(o,"stage");
            bool shellAttempted=false;
            try
            {
                Directory.CreateDirectory(data);
                if(o.SimulateInterruption)throw new InvalidOperationException("Test interruption before activation");
                if(!rollback&&prior!=null)Migrate(prior.Data,data,app,retry);
                CheckDatabase(app,data);
                if(!retain)
                {
                    shellAttempted=true;
                    ShellLinks.Apply(root,prior,next);
                }
                PublishLauncher(root,app,next.Launcher,suffix);
                StopForProbe(o,"launcher");
                Record(journal,next,true);
                if(prior==null)File.Move(journal,pointer);
                else File.Replace(journal,pointer,null);
            }
            catch
            {
                if(shellAttempted)ShellLinks.Apply(root,next,prior);
                if(prior!=null && Digest(exe)!=prior.Launcher)
                {
                    string oldApp=prior.Current.DirectoryAt(root);
                    Require(Verify(oldApp,prior.Current.Manifest).files["Verid.exe"]==prior.Launcher,"Invalid old launcher");
                    PublishLauncher(root,oldApp,prior.Launcher,suffix);
                }
                if(prior==null&&File.Exists(exe)&&Digest(exe)==next.Launcher)File.Delete(exe);
                if(!rollback)RemoveRelease(root,incoming);
                Record(journal,next,true);
                File.Delete(journal);
                throw;
            }
            if(rollback)return "rolled back";
            if(prior!=null && prior.Previous!=null)
            {
                try {RemoveRelease(root,prior.Previous);}
                catch {return "activated · old files retained for inspection";}
            }
            return prior==null?"installed":"activated";
        }

        internal static string Execute(string mode, Options o)
        {
            string root=Location(o.Root);
            Require(mode=="install"||mode=="rollback"||mode=="uninstall","Invalid operation");
            bool existed=Directory.Exists(root),removed=false;
            if(!existed)Require(mode=="install","No Verid installation here");
            Directory.CreateDirectory(root);
            try
            {
                using(var gate=new FileStream(Safe(root,".verid-operation"),FileMode.CreateNew,
                        FileAccess.ReadWrite,FileShare.None,4096,FileOptions.DeleteOnClose))
                {
                    State prior=State.Read(root);
                    string pending=State.Pending(root);
                    if(prior==null)
                    {
                        Require(mode=="install","No Verid installation here");
                        Require(Directory.EnumerateFileSystemEntries(root).All(
                            f=>Path.GetFileName(f)==".verid-operation" || (pending!=null &&
                            (Path.GetFileName(f)==pending || Path.GetFileName(f)=="Verid.exe" ||
                             Path.GetFileName(f)=="app-"+pending.Substring("verid-install-".Length,20) ||
                             Path.GetFileName(f)=="launcher-"+pending.Substring("verid-install-".Length,20)+".tmp"))),"Select an empty program folder");
                    }
                    CheckNotRunning(root);
                    string exe=Safe(root,"Verid.exe");
                    if(mode!="uninstall")return Update(root,mode,o,prior,pending);
                    Require(pending==null,"Retry interrupted operation before uninstalling");
                    Common.CheckSeparate(root,Location(prior.Data));
                    Require(File.Exists(exe)&&Digest(exe)==prior.Launcher,"Launcher ownership check failed");
                    {
                        // No optional removal without the explicit, separately confirmed GUI request.
                        if(o.DeleteData)
                        {
                            Require(String.Equals(prior.Data,o.Data,StringComparison.OrdinalIgnoreCase),
                                    "Workspace changed since confirmation");
                            CheckDatabase(prior.Current.DirectoryAt(root),prior.Data);
                            string db=Safe(prior.Data,"verid.sqlite3");
                            Require(!File.Exists(db+"-wal")&&!File.Exists(db+"-journal")&&!File.Exists(db+"-shm"),
                                    "Close the database before removing it");
                            if(File.Exists(db))
                            {
                                using(var check=File.Open(db,FileMode.Open,FileAccess.ReadWrite,FileShare.None)){}
                                File.Delete(db);
                            }
                        }
                        ShellLinks.Apply(root,prior,null);
                        int kept=RemoveRelease(root,prior.Current)+RemoveRelease(root,prior.Previous);
                        File.Delete(exe);
                        File.Delete(Safe(root,StateFile));
                        removed=true;
                        return kept==0 ? "uninstalled" : "uninstalled · retained modified files "+kept;
                    }
                }
            }
            finally {if(!existed||removed)EmptyOnly(root);}
        }
    }
}
