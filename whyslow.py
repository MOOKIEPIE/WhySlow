"""Local performance monitor for Windows."""
import os
import threading
import updates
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
        self._cores = []
        self._lock = threading.Lock()
        self._owner = psutil.Process().username()
        self._protected = {os.getpid(), os.getppid()}
        self._boot = psutil.boot_time()

    def sample(self):
        now = time.monotonic()
        elapsed = now - self.last if self.last else 0
        states, rows = {}, []
        cores = psutil.cpu_count() or 1
        for p in psutil.process_iter(['pid', 'name', 'create_time', 'cpu_times', 'memory_info', 'num_threads', 'status']):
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
            rows.append(dict(name=a['name'], pid=p.pid, cpu=used, started=a['create_time'],
                             threads=a['num_threads'], status=a['status'],
                             ram=round(a['memory_info'].rss/1048576, 1) if a['memory_info'] else None))
        cpu = psutil.cpu_times()
        total = cpu.user + cpu.system + cpu.idle
        idle = cpu.idle
        load = None
        if elapsed and total > self.total:
            load = round(max(0, min(100, 100*(1-(idle-self.idle)/(total-self.total)))))
        self.total, self.idle = total, idle
        per = [(t.user+t.system+t.idle, t.idle) for t in psutil.cpu_times(percpu=True)]
        loads = [round(max(0, min(100, 100*(1-(i-j)/(a-b))))) if a>b else None
                 for (a,i),(b,j) in zip(per,self._cores)]
        self._cores = per
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage(self.drive)
        net = psutil.net_io_counters()
        try:
            io = psutil.disk_io_counters()
        except (OSError, RuntimeError):
            io = None
        def rate(counter, old, fields):
            if not elapsed or not counter or not old:
                return None
            return round(sum(max(0, getattr(counter,f)-getattr(old,f)) for f in fields)/elapsed/1e6, 2)
        throughput = rate(io, self.io, ['read_bytes','write_bytes'])
        traffic = rate(net, self.net, ['bytes_sent','bytes_recv'])
        extra = dict(read=rate(io,self.io,['read_bytes']), write=rate(io,self.io,['write_bytes']),
                     up=rate(net,self.net,['bytes_sent']), down=rate(net,self.net,['bytes_recv']),
                     logical=cores, cores=loads, uptime=int(time.time()-self._boot),
                     threads=sum(r['threads'] or 0 for r in rows),
                     diskSize=round(disk.total/2**30,1), drive=self.drive)
        self.last, self.previous, self.net, self.io = now, states, net, io
        if elapsed > 10:
            self.history.clear()
            load = None
        if load is not None:
            self.history = (self.history + [load])[-5:]
        return dict(**extra, cpu=load, ram=round(mem.percent), free=round(mem.available/2**30,1),
                    capacity=round(mem.total/2**30,1), disk=round(disk.percent),
                    space=round(disk.free/2**30,1), io=throughput, net=traffic,
                    busy=len(self.history)==5 and min(self.history)>=85, rows=rows)

    def end_task(self, pid, started):
        # Recheck identity after the confirmation dialog to prevent PID reuse.
        try:
            p = psutil.Process(int(pid))
            if not started or p.create_time() != started:
                return 'This process has changed. Refresh and try again.'
            if (p.pid in self._protected or p.pid <= 4 or p.username() != self._owner
                    or p.name().lower() in {'explorer.exe','winlogon.exe','csrss.exe','lsass.exe',
                                           'svchost.exe','dwm.exe','whyslow.exe','msedgewebview2.exe'}
                    or Path(p.exe()).is_relative_to(Path(os.environ.get('SystemRoot', 'C:/Windows')))):
                return 'Protected process. Only your own non-system apps can be ended.'
            p.terminate()
            return 'End request sent.'
        except psutil.NoSuchProcess:
            return 'This process has already closed.'
        except (psutil.Error, OSError, ValueError, TypeError):
            return 'Windows could not end this process.'

    def tools_info(self):
        drives = []
        seen = set()
        for part in psutil.disk_partitions():
            if part.mountpoint in seen or any(x in part.opts for x in ('cdrom','remote')):
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except OSError:
                continue
            seen.add(part.mountpoint)
            drives.append(dict(name=part.mountpoint, percent=usage.percent,
                               free=round(usage.free/2**30,1), total=round(usage.total/2**30,1)))
        try:
            power = psutil.sensors_battery()
        except (AttributeError, OSError, NotImplementedError):
            power = None
        return dict(drives=drives, battery=None if not power else dict(
            percent=round(power.percent), plugged=power.power_plugged, seconds=power.secsleft))

    def open_builds(self):
        import webbrowser
        return webbrowser.open('https://github.com/MOOKIEPIE/WhySlow/actions/workflows/windows.yml')

    def check_updates(self):
        return updates.check()

    def install_update(self, sha):
        if not self._lock.acquire(blocking=False):
            return 'An update is already running.'
        try:
            updates.install(sha)
        except RuntimeError as e:
            self._lock.release()
            return str(e)
        except Exception:
            self._lock.release()
            return 'Update failed. Check your connection and move WhySlow to a writable folder.'
        import webview
        threading.Timer(0.6, webview.windows[0].destroy).start()
        return 'Restarting WhySlow…'


if __name__ == '__main__':
    import webview
    webview.create_window('WhySlow', (Path(__file__).parent/'index.html').resolve().as_uri(),
                          js_api=Monitor(), width=1140, height=800, min_size=(760,600),
                          background_color='#EDF5FF')
    webview.start(gui='edgechromium')
