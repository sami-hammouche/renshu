@echo off
rem Construit le logiciel : dist\Renshu\Renshu.exe
cd /d "%~dp0"
python -m pip install --quiet PySide6 pyinstaller || goto :err
python tools\make_icon.py || goto :err
python -m unittest discover -s tests || goto :err
python -m PyInstaller --noconfirm --clean --windowed --name Renshu ^
  --icon assets\renshu.ico ^
  --add-data "data\questions.json;data" ^
  --add-data "data\cours.json;data" ^
  --add-data "data\adminsys\questions.json;data\adminsys" ^
  --add-data "data\adminsys\cours.json;data\adminsys" ^
  --add-data "assets\renshu.ico;assets" ^
  --add-data "templates\qcm_standalone.html;templates" ^
  main.py || goto :err
echo.
echo Termine : dist\Renshu\Renshu.exe
exit /b 0
:err
echo.
echo La construction a echoue.
exit /b 1
