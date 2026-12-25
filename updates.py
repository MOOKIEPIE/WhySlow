"""Fetch only successful pushes to the project's main branch."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

try:
    from build_info import NUMBER, REVISION
except ImportError:
    NUMBER, REVISION = 0, 'source'

REPO = 'MOOKIEPIE/WhySlow'
API = 'repos/' + REPO + '/actions/'
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def request(path, binary=False):
    # Exclude implicit searches of the app's working directory on Windows.
    paths = (Path(entry) for entry in os.get_exec_path() if entry)
    gh = next((str(folder/'gh.exe') for folder in paths
               if folder.is_absolute() and (folder/'gh.exe').is_file()), None)
    if not gh:
        raise RuntimeError('Install GitHub CLI, restart WhySlow and run gh auth login once in Terminal.')
    try:
        raw = subprocess.run([gh, 'api', '--hostname', 'github.com', API + path],
                             cwd=str(Path(gh).parent), capture_output=True, check=True,
                             timeout=120 if binary else 20, creationflags=FLAGS).stdout
    except subprocess.TimeoutExpired:
        raise RuntimeError('GitHub timed out. Check your connection and try again.') from None
    except subprocess.CalledProcessError:
        raise RuntimeError('Cannot reach the private repo. Check your connection and run gh auth login with an account that can read WhySlow.') from None
    return raw if binary else json.loads(raw)


def latest():
    runs = request('workflows/windows.yml/runs?branch=main&event=push&status=success&per_page=10')
    candidates = [r for r in runs['workflow_runs'] if r['head_branch'] == 'main'
                  and r['event'] == 'push' and r['conclusion'] == 'success'
                  and r['head_repository']['full_name'].lower() == REPO.lower()]
    if not candidates:
        raise RuntimeError('No successful Windows build found on main yet.')
    return max(candidates, key=lambda r: r['run_number'])


def check():
    state = dict(current=NUMBER, revision=REVISION[:7], available=False)
    if not NUMBER or not getattr(sys, 'frozen', False):
        return dict(state, message='Source mode. Use the Windows executable to install updates.')
    try:
        run = latest()
        if run['run_number'] <= NUMBER:
            return dict(state, message='You have the latest successful build.')
        return dict(state, available=True, number=run['run_number'], sha=run['head_sha'],
                    message=f"Build {run['run_number']} is ready. WhySlow will restart after installation.")
    except RuntimeError as e:
        return dict(state, message=str(e))
    except Exception:
        return dict(state, message='Could not check GitHub. Try again later.')


def verified_exe(archive, digest):
    if 'sha256:' + hashlib.sha256(archive).hexdigest() != digest:
        raise RuntimeError('Download verification failed. Your current version is unchanged.')
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        if z.namelist() != ['WhySlow.exe'] or z.infolist()[0].file_size > 200_000_000:
            raise RuntimeError('Unexpected package contents.')
        exe = z.read('WhySlow.exe')
        if not exe.startswith(b'MZ'):
            raise RuntimeError('Invalid Windows executable.')
        return exe


# All paths are passed as environment data, never interpolated into commands.
SWAP = r"""
$ErrorActionPreference = 'Stop'
$target = $env:WHY_TARGET
$stage = $env:WHY_STAGE
$backup = $target + '.previous'
try {
  $owner = Get-Process -Id ([int]$env:WHY_PID) -ErrorAction SilentlyContinue
  if ($owner -and !$owner.WaitForExit(45000)) { throw 'WhySlow is still running' }
  $hasher = [Security.Cryptography.SHA256]::Create()
  try { $digest = [BitConverter]::ToString($hasher.ComputeHash([IO.File]::ReadAllBytes($stage))).Replace('-','') }
  finally { $hasher.Dispose() }
  if ($digest -ne $env:WHY_HASH) { throw 'Invalid file' }
  for ($i=0; $i -lt 60; $i++) {
    try { [IO.File]::Replace($stage,$target,$backup); break }
    catch { if ($i -eq 59 -or $env:WHY_TEST) { throw }; Start-Sleep -Milliseconds 500 }
  }
  try {
    $app = [System.Diagnostics.Process]::Start($target)
    if ($app.WaitForExit(5000) -and $app.ExitCode -ne 0) { throw 'Startup failed' }
  } catch {
    [IO.File]::Replace($backup,$target,$null)
    throw
  }
} catch {
  if ($env:WHY_TEST) { [Console]::Error.WriteLine($_.Exception.ToString()); exit 1 }
  Add-Type -AssemblyName PresentationFramework
  [System.Windows.MessageBox]::Show('Update failed. Reopen WhySlow from a writable folder. The backup, if created, ends in .previous.','WhySlow')
} finally {
  Remove-Item -LiteralPath $stage -Force -ErrorAction SilentlyContinue
}
"""


def install(expected_sha):
    if not NUMBER or not getattr(sys, 'frozen', False):
        raise RuntimeError('Install updates from the Windows app.')
    run = latest()
    if run['head_sha'] != expected_sha or run['run_number'] <= NUMBER:
        raise RuntimeError('The build changed. Check for updates again.')
    items = request(f"runs/{run['id']}/artifacts")['artifacts']
    item = next((a for a in items if a['name'] == 'WhySlow-Windows' and not a['expired']), None)
    if not item or not item.get('digest'):
        raise RuntimeError('No verifiable package is available. Rebuild on GitHub.')
    exe = verified_exe(request(f"artifacts/{item['id']}/zip", True), item['digest'])
    target = Path(sys.executable).resolve()
    shell = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix='.pending', delete=False) as f:
        stage = Path(f.name)
        f.write(exe)
    try:
        env = dict(os.environ, WHY_PID=str(os.getpid()), WHY_STAGE=str(stage),
                   WHY_TARGET=str(target), WHY_HASH=hashlib.sha256(exe).hexdigest(),
                   PYINSTALLER_RESET_ENVIRONMENT='1')
        script = base64.b64encode(SWAP.encode('utf-16le')).decode('ascii')
        subprocess.Popen([str(shell), '-NoProfile', '-NonInteractive', '-EncodedCommand', script],
                         env=env, creationflags=FLAGS)
    except Exception:
        stage.unlink(missing_ok=True)
        raise
