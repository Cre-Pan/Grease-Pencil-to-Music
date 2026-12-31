@echo off
rem SPDX-License-Identifier: GPL-3.0-or-later
rem Builds windows\build\Doodle.exe, one file with everything inside.
rem Needs the "Desktop development with C++" tools of Visual Studio (run it from their x64 prompt),
rem Python with Pillow, and the WebView2 SDK, a NuGet package unpacked in windows\build\sdk:
rem   nuget install Microsoft.Web.WebView2 -Version 1.0.4443.33 -ExcludeVersion -OutputDirectory windows\build\sdk
setlocal
cd /d "%~dp0"
set SDK=build\sdk\Microsoft.Web.WebView2\build\native
if not exist "%SDK%\include\WebView2.h" (echo The WebView2 SDK is missing: see the top of build.cmd & exit /b 1)
python pack.py || exit /b 1
rc /nologo /i build /i src /fo build\app.res src\app.rc || exit /b 1
cl /nologo /std:c++20 /utf-8 /permissive- /W4 /WX /external:W0 /external:I "%SDK%\include" /EHsc /O2 /GL /Gy /Gw /MT /guard:cf ^
  /DWINVER=0x0A00 /D_WIN32_WINNT=0x0A00 /Fobuild\ /Febuild\Doodle.exe src\main.cpp build\app.res ^
  /link /LTCG /OPT:REF /OPT:ICF /guard:cf /CETCOMPAT /SUBSYSTEM:WINDOWS /MANIFEST:NO "%SDK%\x64\WebView2LoaderStatic.lib" ^
  user32.lib gdi32.lib shell32.lib shlwapi.lib ole32.lib oleaut32.lib advapi32.lib dwmapi.lib winhttp.lib bcrypt.lib hid.lib setupapi.lib uuid.lib || exit /b 1
echo build\Doodle.exe
