@echo off
rem Wrapper do CLI para o Prompt de Comando / PowerShell do Windows.
rem Sem blocos ( ) em volta de %* : argumentos como "KAWE0010 (1).MOV" quebrariam o cmd.
setlocal
set "RO_DIR=%~dp0.."
set "PYTHONPATH=%RO_DIR%\scripts;%PYTHONPATH%"
where py >nul 2>nul
if errorlevel 1 goto :python
py -3 -m raw_organize %*
exit /b %ERRORLEVEL%
:python
python -m raw_organize %*
exit /b %ERRORLEVEL%
