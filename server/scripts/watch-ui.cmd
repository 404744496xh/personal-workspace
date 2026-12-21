@echo off
rem Rebuild web\build\dist whenever web\src changes.
rem Called by scheduled task PersonalWorkspace-UI at logon.
rem Node is installed by FlyEnv and is not on the system PATH.
setlocal
set "PATH=D:\DevEnv\FlyEnv-Data\app\nodejs\v26.15.0;%PATH%"
cd /d "%~dp0..\..\web"
if not exist "..\..\server\logs" mkdir "..\..\server\logs"
node node_modules\vite\bin\vite.js build --watch > "..\..\server\logs\ui.log" 2>&1
