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


def find_cli():
    folders = [Path(entry.strip('"')) for entry in os.get_exec_path() if entry]
    for key, suffix in [('ProgramW6432','GitHub CLI'), ('ProgramFiles','GitHub CLI'),
                        ('ProgramFiles(x86)','GitHub CLI'), ('LOCALAPPDATA','Programs/GitHub CLI'),
                        ('LOCALAPPDATA','Microsoft/WinGet/Links'), ('USERPROFILE','scoop/shims')]:
        if os.getenv(key):
            folders.append(Path(os.environ[key])/suffix)
    for folder in folders:
        if folder.is_absolute() and (folder/'gh.exe').is_file():
            return str(folder/'gh.exe')
    raise RuntimeError('GitHub CLI was not found. Install GitHub CLI or restart WhySlow if you just installed it. Your sign-in was not checked.')


def explain(error):
    msg = error.lower()
    if 'rate limit' in msg:
        return 'GitHub’s request limit was reached. Try later.'
    if '401' in msg or 'bad credentials' in msg or 'gh auth login' in msg or 'not logged' in msg:
        return 'GitHub CLI has no valid session for github.com. Run gh auth login --hostname github.com in Terminal.'
    if '403' in msg or '404' in msg:
        return 'GitHub denied access or could not find this build. Check that your active account can read MOOKIEPIE/WhySlow and its Actions. Use gh auth switch if needed.'
    if 'certificate' in msg or 'x509' in msg:
        return 'GitHub certificate verification failed. Check your PC clock and connection.'
    if any(s in msg for s in ('connection','timeout','dial tcp','no such host','network','proxy')):
        return 'Cannot connect to GitHub. Check your internet connection or proxy and retry.'
    return 'GitHub CLI could not finish the request. Run gh api repos/MOOKIEPIE/WhySlow/actions/workflows/windows.yml in Terminal for details.'


def request(path, binary=False):
    gh = find_cli()
    endpoint = 'user' if path == 'user' else API + path
    try:
        result = subprocess.run([gh, 'api', '--hostname', 'github.com', '/' + endpoint],
                                cwd=str(Path(gh).parent), capture_output=True, stdin=subprocess.DEVNULL,
                                env=dict(os.environ, GH_PROMPT_DISABLED='1', GH_NO_UPDATE_NOTIFIER='1'),
                                timeout=120 if binary else 20, creationflags=FLAGS)
    except subprocess.TimeoutExpired:
        raise RuntimeError('GitHub timed out. Check your connection and try again.') from None
    except OSError:
        raise RuntimeError('Windows could not start GitHub CLI. Check its installation.') from None
    if result.returncode:
        raise RuntimeError(explain(result.stderr.decode(errors='replace'))) from None
    return result.stdout if binary else json.loads(result.stdout)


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
        try:
            state['account'] = request('user').get('login')
        except (RuntimeError, ValueError):
            pass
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
  if ([IO.File]::Exists($stage)) { [IO.File]::Delete($stage) }
}
exit 0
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
