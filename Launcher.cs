using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Windows.Forms;
using System.Collections.Generic;

class DouKStudio {
    [STAThread]
    static int Main(string[] args) {
        Application.EnableVisualStyles();
        string home = AppDomain.CurrentDomain.BaseDirectory;
        string target = Path.Combine(home, "studio");
        try {
            var files = new List<string>();
            using(Stream res = Assembly.GetExecutingAssembly().GetManifestResourceStream("studio.zip"))
            using(ZipArchive zip = new ZipArchive(res, ZipArchiveMode.Read)) {
                foreach (var entry in zip.Entries) {
                    if (entry.Name.Length == 0) continue;
                    string path = Path.GetFullPath(Path.Combine(target, entry.FullName));
                    if(!path.StartsWith(target+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException();
                    if(!File.Exists(path)) {
                        Directory.CreateDirectory(Path.GetDirectoryName(path));
                        using(Stream input = entry.Open())
                        using(Stream output = new FileStream(path, FileMode.CreateNew, FileAccess.Write)) input.CopyTo(output);
                        files.Add(entry.FullName);
                    }
                }
            }
            if (files.Count>0) {
                File.WriteAllLines(Path.Combine(home,"startup_repaired.log"),files.ToArray(),Encoding.UTF8);
            }
            string python=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),@"Programs\Python\Python313\python.exe");
            string bundled=Path.Combine(home,@"runtime\313\python.exe");
            if (File.Exists(bundled)) python=bundled;
            string py=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),"py.exe");
            string opts="";
            if (!File.Exists(python)) python=@"C:\Python313\python.exe";
            if (!File.Exists(python)) {python=py;opts="-3.13 ";}
            if (!File.Exists(python)) throw new FileNotFoundException("请安装 Python 3.13 x64 与 Python Launcher。");
            if(args.Length==1 && args[0]=="--check-files")return 0;
            var start = new ProcessStartInfo(python,opts+"-B -X utf8 \""+Path.Combine(target,"bootstrap.py")+"\"");
            start.WorkingDirectory=target;
            string scratch=Path.Combine(home,@"workspace\temp");
            Directory.CreateDirectory(scratch);
            start.EnvironmentVariables["TEMP"]=scratch;
            start.EnvironmentVariables["TMP"]=scratch;
            start.UseShellExecute=false;
            start.CreateNoWindow=true;
            start.EnvironmentVariables.Remove("PYTHONPATH");
            start.EnvironmentVariables.Remove("PYTHONHOME");
            start.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"]="1";
            using (var proc=Process.Start(start)) {
                if(proc.WaitForExit(4500) && proc.ExitCode!=0)
                    throw new Exception("桌面程序启动失败，请检查 Python 3.13、PySide6 与同目录 startup_error.log。");
            }
            return 0;
        }
        catch(Exception ex) {
            MessageBox.Show(ex.Message,"DouK 声稿 · 启动自检",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}
