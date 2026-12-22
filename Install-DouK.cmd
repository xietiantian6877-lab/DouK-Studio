@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "DOUK_EXE=DouK-Studio-2.0-Windows-x64-Setup.exe"
set "DOUK_HASH=6abf5d8e9fe1d9f98ec601c812055f32af3d9fc9277122bcd65e626b707a7e29"
set "DOUK_TEMP=%DOUK_EXE%.%RANDOM%-%RANDOM%.tmp"
echo DouK 声稿 2.0   Windows x64
if exist "%DOUK_EXE%" goto check
for %%V in (001 002 003 004) do (
    if not exist "%DOUK_EXE%.%%V" (
        echo 缺少 %DOUK_EXE%.%%V
        echo 请下载全部四个分卷并与本脚本放到同一文件夹，保留原文件名。
        goto error
    )
)
if exist "%DOUK_TEMP%" goto error
echo 正在合并四个分卷，请稍候…
copy /b /-y "%DOUK_EXE%.001"+"%DOUK_EXE%.002"+"%DOUK_EXE%.003"+"%DOUK_EXE%.004" "%DOUK_TEMP%" >nul
if errorlevel 1 (
    echo 合并失败，请检查文件夹写入权限，并为合并预留至少 2.4 GB 空间。
    goto cleanup
)
set "DOUK_FILE=%DOUK_TEMP%"
goto verify
:check
set "DOUK_FILE=%DOUK_EXE%"
:verify
echo 正在校验安装程序 SHA-256…
set "DOUK_PATH=%CD%\%DOUK_FILE%"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $sha=[System.Security.Cryptography.SHA256]::Create(); $stream=[IO.File]::OpenRead($env:DOUK_PATH); try { $actual=[BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','') } finally { $stream.Dispose(); $sha.Dispose() }; if ($actual -ne $env:DOUK_HASH) { exit 1 }"
if errorlevel 1 (
    echo 校验未通过，已停止安装。请检查已有 EXE 或对照 SHA256SUMS.txt 重新下载损坏的分卷。
    if "%DOUK_FILE%"=="%DOUK_TEMP%" goto cleanup
    goto error
)
if "%DOUK_FILE%"=="%DOUK_TEMP%" (
    ren "%DOUK_TEMP%" "%DOUK_EXE%"
    if errorlevel 1 goto cleanup
)
echo 安装程序校验通过。
if /i "%~1"=="--verify-only" goto done
start "" "%CD%\%DOUK_EXE%"
if errorlevel 1 goto error
:done
popd
exit /b 0
:cleanup
if exist "%DOUK_TEMP%" del /q "%DOUK_TEMP%"
:error
popd
if /i not "%~1"=="--verify-only" pause
exit /b 1
