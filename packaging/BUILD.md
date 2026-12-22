# 在 Windows 上构建 DouK 声稿

从仓库根目录运行下面的 PowerShell 命令。构建工具使用 64 位 Windows、Python 3.13 和 .NET Framework 4.x 自带的 C# 编译器。可以用 `--csc` 指定其他兼容的 `csc.exe`。输出目录必须尚不存在，建议选用较短的路径。构建脚本只读取本地依赖，不联网下载组件，也不安装系统软件。

## 只构建桌面启动器

```powershell
py -3.13 -B packaging\build.py --launcher-only --out build\launcher
```

生成的 `build\launcher\bundle\DouK-Studio.exe` 内嵌 `studio/` 的副本，启动时会补齐缺失的源码文件。这个模式没有打包 Python、模型或其他运行库。编译后会自动运行 `--check-files` 检查启动器的内嵌资源。

## 准备离线安装包的依赖

原版使用三个独立的 Windows x64 Python 解释器。采集进程使用 Python 3.12.10 和 DouK 自带的库，桌面使用 3.13.7，语音识别使用 3.14.3。后两套依赖的版本来自原安装包清单。建议使用官方完整安装的 CPython 和独立虚拟环境。以下安装命令需要可访问的 Python 包源，依赖会安装到对应的虚拟环境中。

```powershell
py -3.13 -m venv build\ui
py -3.14 -m venv build\speech
build\ui\Scripts\python.exe -m pip install --no-deps --only-binary=:all: -r packaging\requirements-313.txt
build\speech\Scripts\python.exe -m pip install --no-deps --only-binary=:all: -r packaging\requirements-314.txt
```

构建时请准备以下独立目录。示例使用仓库旁边的 `..\components`，可以替换为实际位置。

| 路径 | 需要的内容 |
| --- | --- |
| `DouK` | DouK-Downloader 5.8 Windows x64 解压目录，含 `DouK-Downloader.exe` 和 `lib` 等目录。构建脚本只复制 `douk-5.8.sha256` 列出的文件并逐个校验。 |
| `large-v3-turbo` | `mobiuslabsgmbh/faster-whisper-large-v3-turbo` 的本地副本，版本为 `0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf`。包含 `config.json`、`model.bin`、`preprocessor_config.json`、`tokenizer.json` 和 `vocabulary.json`。必须提供实际文件，脚本按 `studio/runtime.py` 中的大小和 SHA-256 校验。 |
| `cuda` | CUDA 12 运行组件。根目录有 `LICENSE`，`bin` 下有 `cublas64_12.dll`、`cublasLt64_12.dll` 和 `cudart64_12.dll`。 |
| `ffmpeg` | Windows x64 静态版 `bin\ffmpeg.exe` 和根目录的 `LICENSE`。许可证在其他位置时用 `--ffmpeg-license` 指定。 |

## 生成和验证安装程序

在同一个磁盘上保留组件副本、包体和最终安装程序需要约 8 GB 的额外空间。以下命令用 PowerShell 参数数组传递各组件的位置。

```powershell
$components = Resolve-Path ..\components
$python312 = py -3.12 -c "import sys; print(sys.executable)"
$buildArgs = @(
    '--out', 'build\offline'
    '--python312', $python312
    '--python313', 'build\ui\Scripts\python.exe'
    '--python314', 'build\speech\Scripts\python.exe'
    '--douk', "$components\DouK"
    '--model', "$components\large-v3-turbo"
    '--cuda', "$components\cuda"
    '--ffmpeg', "$components\ffmpeg\bin\ffmpeg.exe"
)
py -3.13 -B packaging\build.py @buildArgs
```

构建入口 `build.py` 先准备应用源文件，再用 `stage.py` 复制三套 Python 运行环境。脚本按发行包元数据筛选依赖，排除测试文件、构建缓存和 `direct_url.json`。打包前会检查暂存目录中的 `workspace`、`Volume`、个人配置、音视频和表格等文件。请使用干净的源码和发行依赖，避免在源码里写入个人信息。

`pack.py` 将包体和逐文件的 SHA-256 写到输出目录。`Setup.cs` 编译后与包体及清单合并为 `build\offline\DouK-Studio-Setup.exe`。脚本自动执行 `--verify-package` 校验清单和包体长度。该模式不会解压每个文件。

要验证完整解压及每个文件的 SHA-256，在有至少 3.2 GB 剩余空间的磁盘上选择一个尚不存在的目录。下面的命令不会创建快捷方式或启动桌面应用。

```powershell
$testDir = Join-Path (Get-Location) 'build\test-install'
$process = Start-Process -FilePath .\build\offline\DouK-Studio-Setup.exe -ArgumentList @('--test-install', ('"' + $testDir + '"')) -WindowStyle Hidden -Wait -PassThru
if ($process.ExitCode -ne 0) { throw "安装验证失败，退出码 $($process.ExitCode)" }
Get-FileHash .\build\offline\DouK-Studio-Setup.exe -Algorithm SHA256
```

输出目录还保留 `bundle`、`studio.zip`、`stub.exe`、`payload.bin` 和 `manifest.txt` 供排查。再次构建请使用新目录。此脚本生成完整的单文件安装程序，发行页的分卷属于分发步骤。
