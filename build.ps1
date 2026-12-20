$ErrorActionPreference = 'Stop'
if (!(Test-Path .venv\Scripts\python.exe)) { python -m venv .venv }
.venv\Scripts\python -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw 'Dependency installation failed' }
.venv\Scripts\python -m unittest discover -v
if ($LASTEXITCODE) { throw 'Tests failed' }
.venv\Scripts\python -m PyInstaller --noconfirm --onefile --windowed --collect-data pycountry --collect-submodules dns.rdtypes --name MyXiaomiRouter app.py
if ($LASTEXITCODE) { throw 'Build failed' }
$credentialTest = Start-Process -FilePath .\dist\MyXiaomiRouter.exe -ArgumentList '--credential-self-test' -WindowStyle Hidden -PassThru -Wait
if ($credentialTest.ExitCode) { throw 'Packaged Credential Manager round trip failed' }

.venv\Scripts\python -m PyInstaller --noconfirm --onefile --windowed --collect-data pycountry --collect-submodules dns.rdtypes --add-data "templates:templates" --copy-metadata cheroot --name MyXiaomiRouter-LAN lan.py
if ($LASTEXITCODE) { throw 'LAN build failed' }
$check = Start-Process -FilePath .\dist\MyXiaomiRouter-LAN.exe -ArgumentList '--self-test' -WindowStyle Hidden -PassThru -Wait
if ($check.ExitCode) { throw 'LAN self-test failed' }
