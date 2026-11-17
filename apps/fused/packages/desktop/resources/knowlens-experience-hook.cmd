@echo off
setlocal
set ELECTRON_RUN_AS_NODE=1
"%~dp0..\KnowLens.exe" "%~dp0knowlens-experience-hook.mjs" %*