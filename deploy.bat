@echo off
REM Deployment script for Windows
REM Copies files to the Raspberry Pi and optionally runs installation

setlocal

REM Load environment variables from .env file
if exist .env (
    for /f "usebackq tokens=1,2 delims==" %%a in (".env") do (
        if not "%%a"=="" if not "%%b"=="" (
            set %%a=%%b
        )
    )
) else (
    echo ERROR: .env file not found
    echo Please copy .env.example to .env and configure your Pi credentials
    echo.
    pause
    exit /b 1
)

REM Verify required variables are set
if not defined PI_HOST (
    echo ERROR: PI_HOST not set in .env
    pause
    exit /b 1
)
if not defined PI_USER (
    echo ERROR: PI_USER not set in .env
    pause
    exit /b 1
)
if not defined PI_PASSWORD (
    echo ERROR: PI_PASSWORD not set in .env
    pause
    exit /b 1
)

set PI_HOME=/home/scanner

echo ===================================
echo Art Scanner Deployment Script
echo ===================================
echo.
echo Target: %PI_USER%@%PI_HOST%
echo.

REM Check if pscp is available (from PuTTY)
where pscp >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: pscp.exe not found in PATH
    echo.
    echo Please install PuTTY or use WSL/Git Bash to run deploy.sh instead
    echo Download PuTTY from: https://www.putty.org/
    echo.
    pause
    exit /b 1
)

echo Copying files to Pi...
echo.

REM Copy each file individually
pscp -pw %PI_PASSWORD% art_scanner.py %PI_USER%@%PI_HOST%:%PI_HOME%/
pscp -pw %PI_PASSWORD% art-scanner.service %PI_USER%@%PI_HOST%:%PI_HOME%/
pscp -pw %PI_PASSWORD% install.sh %PI_USER%@%PI_HOST%:%PI_HOME%/
pscp -pw %PI_PASSWORD% requirements.txt %PI_USER%@%PI_HOST%:%PI_HOME%/
pscp -pw %PI_PASSWORD% config.example.yml %PI_USER%@%PI_HOST%:%PI_HOME%/

echo.
echo Files copied successfully!
echo.

set /p INSTALL="Run installation script on the Pi now? (y/n): "
if /i "%INSTALL%"=="y" (
    echo Running installation script...
    plink -pw %PI_PASSWORD% %PI_USER%@%PI_HOST% "cd %PI_HOME% && chmod +x install.sh && ./install.sh"
) else (
    echo.
    echo Skipping installation. To install later, run:
    echo   ssh %PI_USER%@%PI_HOST%
    echo   cd %PI_HOME%
    echo   chmod +x install.sh
    echo   ./install.sh
)

echo.
echo ===================================
echo Deployment complete!
echo ===================================
echo.
pause
