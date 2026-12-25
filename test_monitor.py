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
