# Windows Installation

```powershell
Set-Location "E:\Medical Review App"
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python release_check_cli.py --strict
.\scripts\start_app.ps1 -SkipInstall
```

The default URL is `http://127.0.0.1:8000`.

To stop:

```powershell
.\scripts\stop_app.ps1
```

To update a clean Git checkout:

```powershell
.\scripts\update_app.ps1
```
