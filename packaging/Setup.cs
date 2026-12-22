using System;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Windows.Forms;
using System.Security.Cryptography;
using System.Reflection;
using System.Collections.Generic;
using System.Diagnostics;
using System.ComponentModel;
using System.Drawing;
using System.Linq;
using System.Threading;
using System.Runtime.InteropServices;

namespace DouKInstall {
    class Entry {
        public string Name,Hash;
        public long Length,Packed;
        public bool Deflate;
        public Entry(string s){
            var a=s.Split('\t');
            if(a.Length!=5)throw new InvalidDataException();
            Hash=a[0]; Length=long.Parse(a[1]); Packed=long.Parse(a[2]); Deflate=a[3]=="1";
            Name=a[4].Replace('/','\\');
            if(Name.Contains(":")||Name.Split('\\').Any(x=>x==".."||x=="."||x==""))throw new InvalidDataException();
        }
    }
    class Bound:Stream {
        Stream inner; long left;
        public Bound(Stream s,long n){inner=s;left=n;}
        public override int Read(byte[] b,int p,int n){
            if(left==0)return 0;
            int r=inner.Read(b,p,(int)Math.Min((long)n,left));
            if(r==0)throw new EndOfStreamException();
            left-=r;
            return r;
        }
        public override bool CanRead{get{return true;}}
        public override bool CanSeek{get{return false;}}
        public override bool CanWrite{get{return false;}}
        public override long Length{get{throw new NotSupportedException();}}
        public override long Position{get{throw new NotSupportedException();}set{throw new NotSupportedException();}}
        public override long Seek(long n,SeekOrigin o){throw new NotSupportedException();}
        public override void Flush(){}
        public override void SetLength(long n){throw new NotSupportedException();}
        public override void Write(byte[] b,int a,int c){throw new NotSupportedException();}
    }
    class Setup {
        public const string Product="DouK 声稿";
        public const string App="DouK-Studio.exe";
        public const string Uninstaller="卸载 DouK 声稿.exe";
        public static string Self=Assembly.GetExecutingAssembly().Location;
        public static string Home=Path.GetDirectoryName(Self);
        public static bool Removing=Path.GetFileName(Self).Equals(Uninstaller,StringComparison.OrdinalIgnoreCase);
        public static List<Entry> Entries=new List<Entry>();
        public static long Size,Stub;
        static string Hex(byte[] raw){return BitConverter.ToString(raw).Replace("-","").ToLowerInvariant();}
        public static void ReadIndex(){
            byte[] manifest;
            using(var reader=new BinaryReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("package.manifest"))){
                manifest=reader.ReadBytes((int)reader.BaseStream.Length);
            }
            foreach(string s in Encoding.UTF8.GetString(manifest).Split(new[]{'\n'},StringSplitOptions.RemoveEmptyEntries)){
                var file=new Entry(s); Entries.Add(file);Size+=file.Length;
            }
            if(Removing)return;
            using(var input=new BinaryReader(File.OpenRead(Self))){
                input.BaseStream.Seek(-52,SeekOrigin.End);
                byte[] digest=input.ReadBytes(32);
                Stub=input.ReadInt64(); int len=input.ReadInt32();
                if(Encoding.ASCII.GetString(input.ReadBytes(8))!="DOUKPKG2" || Stub<8192 ||
                   len!=manifest.Length || Stub+Entries.Sum(x=>x.Packed)+len+52!=input.BaseStream.Length ||
                   !SHA256.Create().ComputeHash(manifest).SequenceEqual(digest))
                    throw new InvalidDataException("安装包不完整，请重新复制文件。");
            }
        }
        public static string LinkPath{get{return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"DouK 声稿.lnk");}}
        public static void Desktop(string dir,bool remove){
            string link=LinkPath;
            string target=Path.Combine(dir,App);
            if(remove&&!File.Exists(link))return;
            dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            dynamic sc=shell.CreateShortcut(link);
            if(remove){
                if(string.Equals((string)sc.TargetPath,target,StringComparison.OrdinalIgnoreCase))File.Delete(link);
                return;
            }
            if(File.Exists(link)&&!string.Equals((string)sc.TargetPath,target,StringComparison.OrdinalIgnoreCase))
                throw new IOException("桌面已有同名快捷方式，已保留原文件。");
            sc.TargetPath=target;sc.WorkingDirectory=dir;sc.IconLocation=target+",0";sc.Save();
        }
        public static string VerifyFolder(string s){
            if(string.IsNullOrWhiteSpace(s)||!Path.IsPathRooted(s))throw new IOException("请选择有效的安装位置。");
            string full=Path.GetFullPath(s.Trim()).TrimEnd('\\');
            if(full.Length<4||full.Length>102)throw new IOException("请选择路径不超过 102 个字符的独立文件夹。");
            if(Directory.Exists(full)&&Directory.EnumerateFileSystemEntries(full).Any())
                throw new IOException("这个目录已有文件。请选择一个新目录，原程序和个人数据会保留。");
            if(new DriveInfo(Path.GetPathRoot(full)).AvailableFreeSpace<Size+300L*1024*1024)
                throw new IOException("此盘空间不足，请选择至少有 3.2 GB 可用空间的硬盘。");
            return full;
        }
        public static void Install(string dest,Action<int,string> report,Func<bool> cancel){
            string dir=VerifyFolder(dest);
            bool existed=Directory.Exists(dir);
            string stage=dir;
            Directory.CreateDirectory(stage);
            var created=new List<string>();
            var dirs=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            byte[] buf=new byte[512*1024];
            bool success=false;
            try{
                using(var file=new FileStream(Self,FileMode.Open,FileAccess.Read,FileShare.Read,1024*1024,FileOptions.SequentialScan)){
                    file.Position=Stub;
                    long done=0;
                    var sw=Stopwatch.StartNew();
                    foreach(var e in Entries){
                        if(cancel())throw new OperationCanceledException();
                        string path=Path.Combine(stage,e.Name);
                        string parent=Path.GetDirectoryName(path);
                        if(!Directory.Exists(parent)){
                            for(var d=new DirectoryInfo(parent);d!=null&&!d.Exists;d=d.Parent)dirs.Add(d.FullName);
                            Directory.CreateDirectory(parent);
                        }
                        long next=file.Position+e.Packed;
                        using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                            created.Add(path);
                            var part=new Bound(file,e.Packed);
                            using(Stream src=e.Deflate?(Stream)new DeflateStream(part,CompressionMode.Decompress):part)
                            using(var hash=new SHA256CryptoServiceProvider()){
                                int n;long count=0;
                                while((n=src.Read(buf,0,buf.Length))>0){
                                    if(cancel())throw new OperationCanceledException();
                                    count+=n;done+=n;
                                    if(count>e.Length)throw new InvalidDataException(e.Name);
                                    hash.TransformBlock(buf,0,n,buf,0);
                                    output.Write(buf,0,n);
                                    if(sw.ElapsedMilliseconds>140){
                                        report((int)(done*99/Size),string.Format("{0:N0} / {1:N0} MB    ·    {2}",done/1048576,Size/1048576,Path.GetFileName(path)));
                                        sw.Restart();
                                    }
                                }
                                hash.TransformFinalBlock(new byte[0],0,0);
                                if(count!=e.Length||Hex(hash.Hash)!=e.Hash)throw new InvalidDataException("校验未通过，请重新复制安装包。文件为 "+e.Name);
                            }
                        }
                        file.Position=next;
                    }
                    if(cancel())throw new OperationCanceledException();
                    string un=Path.Combine(stage,Uninstaller);
                    file.Position=0;
                    using(var u=new FileStream(un,FileMode.CreateNew,FileAccess.Write)){
                        created.Add(un);
                        new Bound(file,Stub).CopyTo(u);
                    }
                }
                success=true;
                report(100,"全部组件安装完成，文件校验通过。");
            }finally{
                if(!success){
                    foreach(var path in created)try{File.Delete(path);}catch{}
                    foreach(var path in dirs.OrderByDescending(x=>x.Length))try{Directory.Delete(path,false);}catch{}
                    if(!existed)try{Directory.Delete(stage,false);}catch{}
                }
            }
        }
        static bool UnderHome(string path){
            for(var d=Directory.GetParent(path);d!=null;d=d.Parent){
                if((d.Attributes&FileAttributes.ReparsePoint)!=0)return false;
                if(d.FullName.Equals(Home,StringComparison.OrdinalIgnoreCase))return true;
            }
            return false;
        }
        public static int Uninstall(Action<int,string> report){
            if(File.Exists(Path.Combine(Home,@"workspace\app.lock")))throw new IOException("请先退出当前安装目录中的 DouK 声稿。");
            if(!File.Exists(Path.Combine(Home,App)))throw new IOException("请从软件安装目录运行卸载程序。");
            long done=0;int keep=0;
            var dirs=new HashSet<string>();
            var sw=Stopwatch.StartNew();
            foreach(var entry in Entries){
                string path=Path.Combine(Home,entry.Name);
                done+=entry.Length;
                try{
                    if(!File.Exists(path))continue;
                    if(!UnderHome(path)||(File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0||new FileInfo(path).Length!=entry.Length){keep++;continue;}
                    using(var hash=new SHA256CryptoServiceProvider())
                    using(var source=File.OpenRead(path)){
                        if(Hex(hash.ComputeHash(source))!=entry.Hash){keep++;continue;}
                    }
                    File.Delete(path);
                    for(var p=Directory.GetParent(path);p!=null&&!p.FullName.Equals(Home,StringComparison.OrdinalIgnoreCase);p=p.Parent)
                        dirs.Add(p.FullName);
                }catch{keep++;}
                if(sw.ElapsedMilliseconds>=200){report((int)(done*99/Size),Path.GetFileName(path));sw.Restart();}
            }
            foreach(var p in dirs.OrderByDescending(x=>x.Length))try{Directory.Delete(p,false);}catch{}
            try{Desktop(Home,true);}catch{}
            return keep;
        }
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
        [STAThread] static int Main(string[] args){
            try{
                SetProcessDPIAware(); Application.EnableVisualStyles();
                ReadIndex();
                if(args.Length==2 && args[0]=="--test-install"&&!Removing){
                    if(Directory.Exists(args[1]))return 5;
                    Install(args[1],delegate(int a,string b){},()=>false);
                    return 0;
                }
                if(args.Length==1&&args[0]=="--verify-package")return 0;
                Application.Run(new Wizard());return 0;
            }catch(Exception ex){
                if(args.Length>0){try{File.WriteAllText(Path.Combine(Path.GetTempPath(),"DouK-setup-test.txt"),ex.ToString());}catch{}}
                else MessageBox.Show(ex.Message,"DouK 声稿 · 安装",MessageBoxButtons.OK,MessageBoxIcon.Error);
                return 1;
            }
        }
    }
    class Wizard:Form {
        TextBox path=new TextBox();
        CheckBox desktop=new CheckBox();
        Button browse=new Button(),next=new Button(),exit=new Button();
        Label status=new Label(),title=new Label(),subtitle=new Label();
        ProgressBar bar=new ProgressBar();
        bool busy,complete;
        volatile bool cancelled;
        bool remove=Setup.Removing;
        Color ink=Color.FromArgb(33,40,63),muted=Color.FromArgb(87,96,119),accent=Color.FromArgb(87,76,209);
        Label TextAt(string text,int x,int y,int width,int height,float size,bool bold){
            Label l=new Label();l.Text=text;l.SetBounds(x,y,width,height);
            l.Font=new Font("Microsoft YaHei UI",size,bold?FontStyle.Bold:FontStyle.Regular);l.ForeColor=bold?ink:muted;
            l.TextAlign=ContentAlignment.MiddleLeft;l.AutoEllipsis=true;Controls.Add(l);return l;
        }
        void ButtonAt(Button b,string s,int x,int y,int width,bool main){
            b.Text=s;b.SetBounds(x,y,width,39);b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=main?0:1;
            b.FlatAppearance.BorderColor=Color.FromArgb(215,219,229);
            b.BackColor=main?accent:Color.White;b.ForeColor=main?Color.White:ink;
            b.Cursor=Cursors.Hand;Controls.Add(b);
        }
        public Wizard(){
            AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
            ClientSize=new Size(630,420);Font=new Font("Microsoft YaHei UI",10);
            Text=remove?"卸载 DouK 声稿":"DouK 声稿 2.0  ·  离线安装";
            BackColor=Color.White;FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;
            StartPosition=FormStartPosition.CenterScreen;Icon=Icon.ExtractAssociatedIcon(Setup.Self);
            var logo=new PictureBox();logo.Image=Icon.ToBitmap();logo.SizeMode=PictureBoxSizeMode.Zoom;logo.SetBounds(33,30,53,53);Controls.Add(logo);
            title=TextAt(remove?"卸载 DouK 声稿":"安装 DouK 声稿",100,20,500,39,17,true);
            subtitle=TextAt(remove?"保留个人数据、缓存和被修改的文件":"抖音文案提取   ·   Windows x64   ·   版本 2.0",101,59,490,27,10,false);
            TextAt(remove?"软件目录":"安装位置",34,108,550,30,10.5f,true);
            path.SetBounds(36,148,448,34);path.ReadOnly=remove;
            string drive=Path.GetPathRoot(Setup.Self);
            try{if(new DriveInfo(drive).DriveType!=DriveType.Fixed)drive=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);}catch{}
            path.Text=remove?Setup.Home:Path.Combine(drive,"DouK-Studio");
            Controls.Add(path);ButtonAt(browse,"更改目录",495,141,100,false);
            browse.Enabled=!remove;
            browse.Click+=delegate{
                using(var dialog=new FolderBrowserDialog()){
                    dialog.Description="选择安装位置，已有文件的目录下会新建 DouK-Studio 子目录";
                    dialog.SelectedPath=Directory.Exists(path.Text)?path.Text:Path.GetDirectoryName(path.Text);
                    if(dialog.ShowDialog()==DialogResult.OK){
                        string p=dialog.SelectedPath;
                        path.Text=Directory.EnumerateFileSystemEntries(p).Any()||p==Path.GetPathRoot(p)?Path.Combine(p,"DouK-Studio"):p;
                    }
                }
            };
            var info=TextAt(remove?"仅删除安装时写入且校验一致的文件。":"已包含 DouK 5.8、Python、FFmpeg、Whisper 模型及 CUDA 运行库",33,186,565,28,9.5f,false);
            desktop.Text="创建桌面快捷方式";desktop.SetBounds(35,224,460,30);desktop.Checked=true;desktop.Visible=!remove;Controls.Add(desktop);
            bar.SetBounds(36,273,558,10);bar.Style=ProgressBarStyle.Continuous;Controls.Add(bar);
            status=TextAt(remove?"请先退出软件。":"安装需预留 3.2 GB 磁盘空间，无需另行下载模型。",33,290,562,32,9.5f,false);
            ButtonAt(exit,"取消",367,348,85,false);ButtonAt(next,remove?"确认卸载":"立即安装",465,348,130,true);
            exit.Click+=delegate{Close();};next.Click+=delegate{Run();};
            FormClosing+=delegate(object sender,FormClosingEventArgs e){if(busy){e.Cancel=true;if(!remove){cancelled=true;status.Text="正在停止安装…";}}};
        }
        void UpdateProgress(int p,string line){BeginInvoke((Action)delegate{bar.Value=p;status.Text=p+"%     "+line;});}
        void Run(){
            if(busy)return;
            if(complete){
                if(!remove){
                    var ps=new ProcessStartInfo(Path.Combine(path.Text,Setup.App));ps.WorkingDirectory=path.Text;Process.Start(ps);
                }
                Close();return;
            }
            if(!remove){
                try{path.Text=Setup.VerifyFolder(path.Text);}catch(Exception e){MessageBox.Show(this,e.Message,"安装位置");return;}
            }else if(MessageBox.Show(this,"确认卸载此目录中的 DouK 声稿？","卸载",MessageBoxButtons.YesNo)!=DialogResult.Yes)return;
            var folder=path.Text;bool shortcut=desktop.Checked;
            next.Enabled=browse.Enabled=desktop.Enabled=false;path.ReadOnly=true;busy=true;cancelled=false;
            if(remove)exit.Enabled=false;
            title.Text=remove?"正在卸载":"正在安装并校验文件";
            var task=new BackgroundWorker();
            task.DoWork+=delegate(object sender,DoWorkEventArgs a){
                if(remove){a.Result=Setup.Uninstall(UpdateProgress);return;}
                Setup.Install(folder,UpdateProgress,()=>cancelled);
                a.Result=0;
            };
            task.RunWorkerCompleted+=delegate(object sender,RunWorkerCompletedEventArgs a){
                busy=false;next.Enabled=exit.Enabled=true;
                if(a.Error!=null){
                    if(a.Error is OperationCanceledException){Close();return;}
                    title.Text=remove?"未能卸载":"未能完成安装";
                    path.ReadOnly=remove;browse.Enabled=desktop.Enabled=!remove;
                    MessageBox.Show(this,a.Error.Message,"DouK 声稿",MessageBoxButtons.OK,MessageBoxIcon.Warning);
                    return;
                }
                complete=true;bar.Value=100;
                title.Text=remove?"卸载完成":"安装完成";
                status.Text=remove?"保留了用户文件与卸载工具。":"已通过文件完整性校验，首次启动会自动检测本机环境。";
                if(!remove&&shortcut)try{Setup.Desktop(folder,false);}catch(Exception e){MessageBox.Show(this,"已完成安装，快捷方式未创建。\n"+e.Message);}
                next.Text=remove?"完成":"启动软件";exit.Text="关闭";exit.Visible=!remove;
            };
            task.RunWorkerAsync();
        }
    }
}
