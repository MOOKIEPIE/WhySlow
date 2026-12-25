import os
import time
import unittest
from whyslow import Monitor


class Readings(unittest.TestCase):
    def test_sampling(self):
        m = Monitor()
        self.assertIsNone(m.sample()['cpu'])
        time.sleep(1)
        d = m.sample()
        self.assertTrue(d['rows'])
        for key in ['cpu', 'ram', 'disk']:
            self.assertTrue(0 <= d[key] <= 100)
        self.assertFalse(d['busy'])


class Tasks(unittest.TestCase):
    def test_identity_and_self(self):
        import psutil
        p = psutil.Process()
        m = Monitor()
        self.assertIn('changed', m.end_task(p.pid, p.create_time()-1))
        self.assertIn('Protected', m.end_task(p.pid, p.create_time()))

    def test_advanced(self):
        m = Monitor()
        m.sample()
        d = m.sample()
        self.assertTrue(d['cores'])
        self.assertGreater(d['threads'], 0)
        self.assertIn('down', d)
        self.assertIn('write', d)


class Updates(unittest.TestCase):
    def test_package(self):
        import updates, io, zipfile, hashlib
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('WhySlow.exe', b'MZexample')
        raw = buf.getvalue()
        digest = 'sha256:' + hashlib.sha256(raw).hexdigest()
        self.assertEqual(updates.verified_exe(raw, digest), b'MZexample')
        with self.assertRaises(RuntimeError):
            updates.verified_exe(raw+b'bad', digest)

    def test_check(self):
        from unittest.mock import patch
        import updates
        with patch.object(updates.sys, 'frozen', True, create=True), patch.object(updates, 'NUMBER', 4), patch.object(updates, 'request') as req:
            run = dict(head_branch='main', event='push', conclusion='success',
                       head_repository=dict(full_name=updates.REPO), head_sha='abc', run_number=5)
            req.return_value = dict(workflow_runs=[run, dict(run, run_number=6, head_branch='dev')])
            self.assertEqual(updates.check()['number'], 5)
            run['run_number'] = 4
            self.assertFalse(updates.check()['available'])


class WindowsIntegration(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Windows integration')
    def test_update_in_temporary_directory(self):
        """Exercise the replacement helper using only disposable files."""
        import hashlib
        import io
        import os
        from pathlib import Path
        import subprocess
        import tempfile
        from unittest.mock import patch
        import updates
        import zipfile

        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/"WhySlow trial.exe"
            target.write_bytes(b'old build')
            new = (Path(os.environ['SystemRoot'])/'System32/whoami.exe').read_bytes()
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, 'w') as package:
                package.writestr('WhySlow.exe', new)
            raw = buf.getvalue()
            artifact = dict(id=1, name='WhySlow-Windows', expired=False,
                            digest='sha256:' + hashlib.sha256(raw).hexdigest())
            run = dict(id=1, head_sha='trial', run_number=2)
            finished = subprocess.Popen([updates.sys.executable, '-c', 'pass'])
            finished.wait(timeout=15)
            launch = subprocess.Popen
            helpers = []

            def observe(args, **kw):
                kw['env']['WHY_PID'] = str(finished.pid)
                kw['env']['WHY_TEST'] = '1'
                kw['stderr'] = subprocess.PIPE
                helpers.append(launch(args, **kw))
                return helpers[-1]

            with (patch.object(updates.sys, 'executable', str(target)),
                  patch.object(updates.sys, 'frozen', True, create=True),
                  patch.object(updates, 'NUMBER', 1),
                  patch.object(updates, 'latest', return_value=run),
                  patch.object(updates, 'request', side_effect=[dict(artifacts=[artifact]), raw]),
                  patch.object(subprocess, 'Popen', side_effect=observe)):
                updates.install('trial')
            try:
                _, error = helpers[0].communicate(timeout=55)
                self.assertEqual(helpers[0].returncode, 0, error.decode(errors='replace')[:900])
            finally:
                if helpers[0].poll() is None:
                    helpers[0].kill()
                    helpers[0].wait()
            self.assertTrue(target.read_bytes() == new)
            self.assertEqual(Path(str(target)+'.previous').read_bytes(), b'old build')


class Diagnostics(unittest.TestCase):
    def test_connection_errors(self):
        import updates
        for reason in ('HTTP 403', 'HTTP 404', 'dial tcp', 'rate limit', 'x509', 'unknown'):
            self.assertNotIn('gh auth login', updates.explain(reason))
        self.assertIn('gh auth login', updates.explain('HTTP 401'))

    def test_tools(self):
        result = Monitor().tools_info()
        self.assertIn('battery', result)
        for drive in result['drives']:
            self.assertTrue(0 <= drive['percent'] <= 100)
