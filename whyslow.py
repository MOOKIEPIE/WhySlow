"""Local, read-only performance monitor for Windows."""
import os
import subprocess
import time
from pathlib import Path
import psutil


class Monitor:
    def __init__(self):
        self.drive = os.environ.get("SystemDrive", "") + os.sep
        self.previous = {}
        self.last = None
        self.net = self.io = None
        self.history = []

    def sample(self):
        now = time.monotonic()
        elapsed = now - self.last if self.last else 0
        states, rows = {}, []
        cores = psutil.cpu_count() or 1
        for p in psutil.process_iter(['pid', 'name', 'create_time', 'cpu_times', 'memory_info']):
            a = p.info
            if not a['pid'] or not a['name']:
                continue
            key = (p.pid, a['create_time'])
            t = a['cpu_times']
            used = None
            if t:
                states[key] = t.user + t.system
                if elapsed and key in self.previous:
                    used = round(max(0, min(100, (states[key]-self.previous[key])*100/elapsed/cores)), 1)
            rows.append(dict(name=a['name'], pid=p.pid, cpu=used,
                             ram=round(a['memory_info'].rss/1048576, 1) if a['memory_info'] else None))
        cpu = psutil.cpu_times()
        total = cpu.user + cpu.system + cpu.idle
        idle = cpu.idle
        load = None
        if elapsed and total > self.total:
            load = round(max(0, min(100, 100*(1-(idle-self.idle)/(total-self.total)))))
        self.total, self.idle = total, idle
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage(self.drive)
        net = psutil.net_io_counters()
        io = psutil.disk_io_counters()
        def rate(counter, old, fields):
            if not elapsed or not counter or not old:
                return None
            return round(sum(max(0, getattr(counter,f)-getattr(old,f)) for f in fields)/elapsed/1e6, 2)
        throughput = rate(io, self.io, ['read_bytes','write_bytes'])
        traffic = rate(net, self.net, ['bytes_sent','bytes_recv'])
        self.last, self.previous, self.net, self.io = now, states, net, io
        if elapsed > 10:
            self.history.clear()
            load = None
        if load is not None:
            self.history = (self.history + [load])[-5:]
        return dict(cpu=load, ram=round(mem.percent), free=round(mem.available/2**30,1),
                    capacity=round(mem.total/2**30,1), disk=round(disk.percent),
                    space=round(disk.free/2**30,1), io=throughput, net=traffic,
                    busy=len(self.history)==5 and min(self.history)>=85, rows=rows)

    def task_manager(self):
        subprocess.Popen([str(Path(os.environ['SystemRoot'])/'System32'/'Taskmgr.exe')])
        return True


if __name__ == '__main__':
    import webview
    webview.create_window('WhySlow', (Path(__file__).parent/'index.html').resolve().as_uri(),
                          js_api=Monitor(), width=1140, height=800, min_size=(760,600),
                          background_color='#EDF5FF')
    webview.start(gui='edgechromium')
