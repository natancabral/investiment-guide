@echo off
rem Duplo clique: instala o Node se faltar e abre o app.
cd /d "%~dp0"
where npm >nul 2>nul
if errorlevel 1 (
  winget install --id OpenJS.NodeJS.LTS --exact
  echo Node instalado. Feche esta janela e abra o start.cmd de novo.
  pause
  exit /b
)
call npm start
if errorlevel 1 pause
