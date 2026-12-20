@echo off
rem Builds the Windows .exe version of Bad Company Workbench into "dist\Bad Company Workbench".
rem Needs Python 3 (64-bit, from python.org) on this computer. Double-click to run.
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller || goto fail
python -m PyInstaller --noconfirm --clean --windowed --name "Bad Company Workbench" --icon fbwb\icon.ico --collect-submodules fbwb --collect-data fbwb BCWorkbench.pyw || goto fail
copy /Y README.txt "dist\Bad Company Workbench\" >NUL
copy /Y CHANGELOG.md "dist\Bad Company Workbench\" >NUL
copy /Y LICENSE "dist\Bad Company Workbench\" >NUL
for /f "delims=" %%v in ('python -c "from fbwb.app import VERSION; print(VERSION)"') do set VER=%%v
powershell -NoProfile -Command "Compress-Archive -Force -Path 'dist\Bad Company Workbench' -DestinationPath 'dist\Bad_Company_Workbench_%VER%_Windows.zip'"
echo.
echo Done: dist\Bad_Company_Workbench_%VER%_Windows.zip
pause
exit /b 0
:fail
echo.
echo The build failed. See the messages above.
pause
exit /b 1
