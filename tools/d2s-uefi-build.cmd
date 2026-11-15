@echo off
REM Build Mu-Silicium UEFI for d2s (Galaxy Note10+, Exynos 9825) on this Windows host.
REM
REM   tools\d2s-uefi-build.cmd            RELEASE build
REM   tools\d2s-uefi-build.cmd DEBUG      DEBUG build
REM   tools\d2s-uefi-build.cmd RELEASE -c clean rebuild
REM   tools\d2s-uefi-build.cmd update RELEASE   fetch stuart external dependencies
REM   tools\d2s-uefi-build.cmd setup  RELEASE   stuart setup (BaseTools)
REM
REM Needs: LLVM (clang + lld-link) and GNU make under tools\toolchain, Python 3.12,
REM VS 2022 Build Tools for the EDK2 BaseTools and nmake.
setlocal

set ROOT=%~dp0..
set TOOLCHAIN=%ROOT%\tools\toolchain
set MAKE_BIN=%TOOLCHAIN%\bin
set LLVM_BIN=%TOOLCHAIN%\clang+llvm-19.1.7-x86_64-pc-windows-msvc\bin
set PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe

if not exist "%LLVM_BIN%\clang.exe" (echo error: clang not found at %LLVM_BIN% & exit /b 1)
if not exist "%MAKE_BIN%\make.exe"   (echo error: GNU make not found at %MAKE_BIN% & exit /b 1)
if not exist "%PY%"                  (echo error: Python 3.12 not found at %PY% & exit /b 1)

REM The LLVM Windows package here ships no llvm-objcopy.exe; tools\toolchain\shim bridges it to zig objcopy.
set PATH=%TOOLCHAIN%\shim;%LLVM_BIN%;%MAKE_BIN%;%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%

REM Workspace paths exceed MAX_PATH, so every git process stuart spawns needs core.longpaths.
set GIT_CONFIG_GLOBAL=%TOOLCHAIN%\gitconfig
if not exist "%GIT_CONFIG_GLOBAL%" (echo [core]> "%GIT_CONFIG_GLOBAL%" & echo.	longpaths = true>> "%GIT_CONFIG_GLOBAL%")

REM VS environment is required for BaseTools (nmake/link) during stuart setup.
set VCVARS=C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat
if exist "%VCVARS%" call "%VCVARS%" >nul

cd /d "%ROOT%\research\mu-silicium" || exit /b 1

REM "setup" / "update" run the stuart steps that fetch BaseTools and tool binaries.
if /i "%1"=="update" ("%PY%" Platforms\Samsung\d2sPkg\DeviceBuild.py --update -t %2 & exit /b %ERRORLEVEL%)
if /i "%1"=="setup"  ("%PY%" Platforms\Samsung\d2sPkg\DeviceBuild.py --setup  -t %2 & exit /b %ERRORLEVEL%)

"%PY%" build_uefi.py -d d2s -r %1 %2 %3
exit /b %ERRORLEVEL%
