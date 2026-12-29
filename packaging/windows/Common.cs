using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Windows.Forms;

[assembly: AssemblyTitle("@TITLE@")]
[assembly: AssemblyProduct("Verid")]
[assembly: AssemblyCompany("TechABJ")]
[assembly: AssemblyCopyright("Copyright © 2026 TechABJ")]
[assembly: AssemblyDescription("Local evidence review · zeruik@qq.com")]
[assembly: AssemblyVersion("@VERSION@.0")]
[assembly: AssemblyFileVersion("@VERSION@.0")]

namespace VeridDesktop
{
    internal sealed class Inventory
    {
        public string product { get; set; }
        public string version { get; set; }
        public Dictionary<string, string> files { get; set; }
    }

    internal sealed class Release
    {
        public string Folder { get; set; }
        public string Manifest { get; set; }
        public string Version { get; set; }

        internal string DirectoryAt(string root)
        {
            Common.Require(Common.IsHash(Manifest) && Common.IsVersion(Version) && Folder != null && Regex.IsMatch(Folder, @"\Aapp-[0-9a-f]{20}\z"), "Invalid release path");
            return Common.Safe(root, Folder);
        }
    }

    internal sealed class State
    {
        public string Product { get; set; }
        public int Format { get; set; }
        public string Data { get; set; }
        public string Launcher { get; set; }
        public Release Current { get; set; }
        public Release Previous { get; set; }
        public bool Desktop { get; set; }
        public bool Menu { get; set; }
        public bool Startup { get; set; }
        public bool Association { get; set; }

        // SHA-256 of the last committed pointer. Older format-1 records omit it.
        public string Parent { get; set; }

        internal static string Pending(string root)
        {
            if (!Directory.Exists(root)) return null;
            var names = Directory.EnumerateFileSystemEntries(root, "verid-*.pending")
                .Select(Path.GetFileName)
                .Where(n => Regex.IsMatch(n, @"\Averid-(install|rollback)-[0-9a-f]{20}\.pending\z"))
                .Take(2).ToArray();
            Common.Require(names.Length <= 1, "Multiple pending operations. Preserve these files for inspection.");
            return names.SingleOrDefault();
        }

        internal static State Read(string root)
        {
            string path = Common.Safe(root, Common.StateFile);
            Common.Require(!Directory.Exists(path), "Invalid installation record");
            if (!File.Exists(path)) return null;
            Common.Require(new FileInfo(path).Length < 16384, "Invalid installation state");
            var s = Common.Json.Deserialize<State>(File.ReadAllText(path));
            Common.Require(s != null && s.Product == "Verid" && s.Format == 1 && s.Current != null
                           && Common.IsHash(s.Launcher) && (s.Parent == null || Common.IsHash(s.Parent)),
                           "Invalid installation record");
            Common.Require(Common.Location(s.Data) == s.Data, "Invalid workspace path");
            Common.CheckSeparate(root, s.Data);
            s.Current.DirectoryAt(root);
            if (s.Previous != null)
            {
                s.Previous.DirectoryAt(root);
                Common.Require(s.Previous.Folder != s.Current.Folder, "Conflicting release paths");
            }
            return s;
        }

        internal byte[] Bytes() { return Common.Utf8.GetBytes(Common.Json.Serialize(this)); }
    }

    internal static class Common
    {
        internal const string Version = "@VERSION@";
        internal const string StateFile = "verid-install.json";
        internal static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
        internal static readonly Color Ink = Color.FromArgb(41,37,82);
        internal static readonly Color Paper = Color.FromArgb(245,243,237);
        internal static readonly Color Gold = Color.FromArgb(231,184,109);
        internal static readonly Encoding Utf8 = new UTF8Encoding(false);
        internal static bool Chinese = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "zh";
        internal static string T(string zh, string en) { return Chinese ? zh : en; }
        internal static string Root { get { return Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location); } }

        internal static void Require(bool condition, string reason)
        {
            if (!condition) throw new InvalidOperationException(reason);
        }

        internal static string Digest(Stream stream)
        {
            using (var algo = SHA256.Create())
                return BitConverter.ToString(algo.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
        }
        internal static string Digest(string path)
        {
            using (var input = File.OpenRead(path)) return Digest(input);
        }

        internal static bool IsHash(string value)
        {
            return value != null && Regex.IsMatch(value, @"\A[a-f0-9]{64}\z");
        }
        internal static bool IsVersion(string value)
        {
            return value != null && Regex.IsMatch(value, @"\A[0-9]+\.[0-9]+\.[0-9]+\z");
        }

        private static void Entry(string part)
        {
            Require(!String.IsNullOrEmpty(part) && part.TrimEnd(' ','.')==part
                    && part.IndexOfAny(Path.GetInvalidFileNameChars())<0
                    && !Regex.IsMatch(part, @"\A(CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³]) *(?:\.|\z)",
                        RegexOptions.IgnoreCase|RegexOptions.CultureInvariant), "Invalid path component");
        }

        private static void NoLink(string path)
        {
            // File.Exists returns false for some dangling links and access errors.
            try { Require((File.GetAttributes(path) & FileAttributes.ReparsePoint)==0, "Linked paths refused"); }
            catch(FileNotFoundException) {}
            catch(DirectoryNotFoundException) {}
        }

        internal static string CheckedRoot(string value)
        {
            Require(!String.IsNullOrWhiteSpace(value) && Regex.IsMatch(value, @"\A[A-Za-z]:[\\/]"),
                    "Choose a local, absolute drive path");
            string full = value.Replace('/','\\').TrimEnd('\\');
            Require(full.Length >= 4 && full.Length < 260, "Select a folder below the drive root");
            string path = full.Substring(0,3);
            foreach (var part in full.Substring(3).Split('\\'))
            {
                Entry(part);
                path = Path.Combine(path, part);
                NoLink(path);
            }
            Require(String.Equals(Path.GetFullPath(path),full,StringComparison.OrdinalIgnoreCase), "Invalid folder");
            return path;
        }

        internal static string Location(string value)
        {
            string full = CheckedRoot(value);
            Require(full.Length <= 176, "Choose a folder with a path up to 176 characters");
            Require(!File.Exists(full), "Choose a folder, not a file");
            return full;
        }

        internal static void CheckSeparate(string root,string data)
        {
            Require(!(data+"\\").StartsWith(root+"\\",StringComparison.OrdinalIgnoreCase)
                    && !(root+"\\").StartsWith(data+"\\",StringComparison.OrdinalIgnoreCase),
                    "Choose separate program and workspace folders");
        }

        internal static string Safe(string root, string name)
        {
            Require(!String.IsNullOrWhiteSpace(name) && !Path.IsPathRooted(name), "Unsafe path");
            var path = CheckedRoot(root);
            foreach (var part in name.Replace('/', '\\').Split('\\'))
            {
                Entry(part);
                path = Path.Combine(path, part);
                NoLink(path);
            }
            return path;
        }

        internal static Inventory ReadManifest(string root, string expected)
        {
            var path=Safe(root,"manifest.json");
            Require(File.Exists(path) && new FileInfo(path).Length < 4*1024*1024, "Manifest unavailable");
            if(expected!=null) Require(Digest(path)==expected,"Manifest checksum mismatch");
            return ParseManifest(File.ReadAllText(path));
        }

        internal static Inventory ParseManifest(string text)
        {
            var doc=Json.Deserialize<Inventory>(text);
            Require(doc != null && doc.product=="Verid" && IsVersion(doc.version) && doc.files!=null && doc.files.Count<2048 &&
                    doc.files.ContainsKey("launch.py") && doc.files.ContainsKey("runtime/python.exe") &&
                    doc.files.ContainsKey("Verid.exe"), "Unexpected installation inventory");
            var names = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {"manifest.json"};
            foreach(var item in doc.files)
            {
                Require(names.Add(item.Key) && IsHash(item.Value) && !item.Key.Contains("\\"),
                        "Invalid program inventory entry");
                foreach(var part in item.Key.Split('/')) Entry(part);
            }
            return doc;
        }
        internal static Inventory Verify(string root, string expected)
        {
            var doc = ReadManifest(root, expected);
            foreach (var pair in doc.files)
            {
                var file=Safe(root,pair.Key);
                Require(File.Exists(file) && Digest(file)==pair.Value, "Program file missing or modified");
            }
            return doc;
        }

        internal static string Quote(string text)
        {
            // Use the Windows parsing rules for trailing backslashes and embedded quotes.
            var b=new StringBuilder("\"");
            int count=0;
            foreach (char ch in text)
            {
                if (ch=='\\') { count++; continue; }
                if (ch=='"') b.Append('\\',count+1);
                b.Append('\\',count);
                count=0; b.Append(ch);
            }
            b.Append('\\',count*2).Append('"');
            return b.ToString();
        }

        internal static ProcessStartInfo Start(string app, string[] args, bool pipe, bool cli=false)
        {
            var all=new List<string>{"-I","-B","-X","utf8",Safe(app,"launch.py")};
            all.AddRange(args);
            var p=new ProcessStartInfo(Safe(app,"runtime/python.exe"),String.Join(" ",all.Select(Quote)))
            {
                // Only explicit CLI commands interpret relative paths from the caller.
                // Runtime and entry point stay absolute, with isolated Python (-I).
                WorkingDirectory=cli ? Environment.CurrentDirectory : app,
                UseShellExecute=false,CreateNoWindow=true,
                RedirectStandardOutput=pipe,RedirectStandardError=pipe,RedirectStandardInput=pipe
            };
            if(pipe){p.StandardOutputEncoding=Utf8;p.StandardErrorEncoding=Utf8;}
            return p;
        }

        internal static int Invoke(string app, string[] args, out string output, bool cli=false)
        {
            using(var process=Process.Start(Start(app,args,true,cli)))
            {
                process.StandardInput.Close();
                var stdout=process.StandardOutput.ReadToEndAsync();
                var stderr=process.StandardError.ReadToEndAsync();
                if(!process.WaitForExit(240000))
                {
                    process.Kill();
                    throw new TimeoutException("Verid operation timed out");
                }
                output=stdout.Result+stderr.Result;
                return process.ExitCode;
            }
        }

        internal static Button Button(string label, bool primary)
        {
            var b=new Button {Text=label, BackColor=primary?Ink:Color.White,
                ForeColor=primary?Color.White:Ink,FlatStyle=FlatStyle.Flat,AutoSize=false,
                Cursor=Cursors.Hand, Height=38,Width=132, UseVisualStyleBackColor=false};
            b.FlatAppearance.BorderColor=primary?Ink:Color.FromArgb(203,200,215);
            return b;
        }
        internal static Label Label(string text, int x, int y, int w, int height=26)
        {
            return new Label {Text=text,ForeColor=Ink,Left=x,Top=y,Width=w,Height=height,
                TextAlign=ContentAlignment.MiddleLeft,UseMnemonic=false};
        }
    }
}
