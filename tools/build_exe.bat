@echo off
rem Gera bin\SavageHub\SavageHub.exe (pasta completa, nao arquivo unico: abre mais rapido e
rem dispara menos falso positivo de antivirus). Backend\, config\ e Modules\ ficam na raiz do projeto.
pushd "%~dp0.."
set ROOT=%CD%
if exist "%ROOT%\bin\SavageHub" rmdir /s /q "%ROOT%\bin\SavageHub"
if exist "%ROOT%\build" rmdir /s /q "%ROOT%\build"
"%ROOT%\.venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --name SavageHub ^
  --icon "%ROOT%\app\assets\savagehub.ico" ^
  --add-data "%ROOT%\app\assets;app\assets" ^
  --distpath "%ROOT%\bin" --workpath "%ROOT%\build" --specpath "%ROOT%\build" ^
  "%ROOT%\app\main.py"
set RC=%ERRORLEVEL%
if exist "%ROOT%\build" rmdir /s /q "%ROOT%\build"
popd
if %RC% neq 0 (echo FALHA no build & exit /b %RC%)
echo.
echo Pronto: %ROOT%\bin\SavageHub\SavageHub.exe
