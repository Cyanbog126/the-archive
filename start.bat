@echo off
rem Double-click to start. The window has to stay open while the page is used.
chcp 65001 >nul
cd /d "%~dp0"
rem Started inside the zip, Windows takes out this file alone.
if not exist app\__main__.py (echo Unzip first: right-click the zip, Extract All, then start.bat in the new folder. & goto end)
rem The zip brings a Python of its own; the source code alone needs one that is installed.
if exist python\python.exe (python\python.exe -m app & goto end)
rem Without Python there is still a python.exe in Windows that only names the store, so each one has to show first what it is.
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && (py -3 -m app & goto end)
python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && (python -m app & goto end)
echo Python 3.10 or later is needed: https://www.python.org/downloads/
:end
pause
