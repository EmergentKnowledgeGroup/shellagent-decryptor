@echo off
REM Build a single-file Windows .exe (no Python needed to run the result).
REM Usage:  double-click, or run  build_windows.bat  in a terminal.
REM Output: dist\ShellAgentDecryptor.exe

setlocal
cd /d "%~dp0"

echo ==^> Installing build dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt || goto :err

echo ==^> Building ShellAgentDecryptor.exe ...
python -m PyInstaller --noconfirm --clean --windowed --onefile ^
  --name "ShellAgentDecryptor" ^
  --collect-submodules PIL ^
  gui.py || goto :err

echo.
echo ==^> Done:  dist\ShellAgentDecryptor.exe
goto :eof

:err
echo.
echo Build failed. See messages above.
exit /b 1
