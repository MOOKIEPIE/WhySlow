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
