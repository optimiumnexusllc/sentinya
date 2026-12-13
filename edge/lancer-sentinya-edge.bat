@echo off
rem Sentinya Edge : double-cliquez pour ouvrir l'application de bureau hors ligne (Python 3.11+ requis).
cd /d "%~dp0"
python sentinya_edge.py app || py -3 sentinya_edge.py app
pause
