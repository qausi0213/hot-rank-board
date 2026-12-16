@echo off
chcp 65001 >nul
rem 把控制台切到 UTF-8，保证下方中文注释和程序输出正常显示
rem 关闭命令回显，让窗口只显示程序输出
cd /d "%~dp0"
rem 无论从哪里双击启动，都先切到脚本所在目录（%~dp0 即本脚本目录）

rem === 第 1 步：挑一个可用的 Python（只接受正式版 3.10+）===
set "PYCMD="
rem 先清空变量，下面按方案 A → B → C 逐级探测
python -c "import sys;sys.exit(0 if sys.version_info[:2]>=(3,10) and sys.version_info.releaselevel=='final' else 1)" >nul 2>nul
rem 方案 A：直接调 python，用一行探针检查「版本 >= 3.10 且是正式版」；预发布版会返回错误码 1
if not errorlevel 1 set "PYCMD=python"
rem 探针通过（errorlevel 0）则采用方案 A
if not defined PYCMD py -3 -c "import sys;sys.exit(0 if sys.version_info[:2]>=(3,10) and sys.version_info.releaselevel=='final' else 1)" >nul 2>nul
rem 方案 B：改用 Windows 的 py 启动器（py -3 指向已安装的最新版 Python）
if not defined PYCMD if not errorlevel 1 set "PYCMD=py -3"
if not defined PYCMD if exist "%APPDATA%\uv\python\cpython-3.14.8-windows-x86_64-none\python.exe" set "PYCMD=%APPDATA%\uv\python\cpython-3.14.8-windows-x86_64-none\python.exe"
rem 方案 C：直接找 uv 托管的稳定版 Python 3.14.8 的绝对路径
if not defined PYCMD goto :nopython
rem 三个方案都没有 → 跳到报错段落

rem === 第 2 步：确保 venv 虚拟环境可用（存在且是正式版就跳过）===
if not exist "venv\Scripts\python.exe" goto :create
rem venv 里的 python 不存在 → 需要创建
venv\Scripts\python.exe -c "import sys;sys.exit(0 if sys.version_info.releaselevel=='final' else 1)" >nul 2>nul
rem 再探测 venv 的 Python 是不是正式版（预发布版建的 venv 会残缺，必须重建）
if errorlevel 1 goto :create
goto :run
rem venv 可用 → 直接跳到运行

:create
rem === 第 2.5 步（仅首次运行或环境损坏时执行）：创建虚拟环境并安装依赖 ===
echo [First run] Creating virtual environment and installing dependencies...
if exist venv rmdir /s /q venv
rem 先删除旧 venv，防止坏环境残留
%PYCMD% -m venv venv
rem 用第 1 步选定的 Python 创建全新虚拟环境
if not exist "venv\Scripts\python.exe" (
    echo [Error] Failed to create the virtual environment.
    pause
    exit /b 1
)
rem 创建失败则报错并退出（exit /b 1 = 返回错误码 1）
venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
rem 用清华镜像安装依赖（国内下载快）；-r 表示按 requirements.txt 清单安装
if errorlevel 1 (
    echo [Error] Failed to install dependencies. Check your network and try again.
    pause
    exit /b 1
)
rem 安装失败则报错并退出

:run
rem === 第 3 步：运行全部单元测试（不联网，验证逻辑正确）===
venv\Scripts\python.exe -m unittest discover -s tests -v
pause
rem 窗口停住方便查看输出，按任意键关闭
exit /b

:nopython
rem === 没有可用 Python 时的处理：给出安装指引 ===
echo [Error] No usable Python found: need a stable Python 3.10+ release.
echo Install it from https://www.python.org/downloads/ and check "Add to PATH".
pause
exit /b 1
