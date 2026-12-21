from pathlib import Path
import sys,time,os,subprocess,select,hashlib
sys.path.insert(0,str(Path.cwd() / 'test'))
import bar_desktop_proof as b
b.fenced()
e=Path(os.environ['XDG_RUNTIME_DIR']) / ('benchdata-'+sys.argv[1]);e.mkdir(exist_ok=True)
d=b.Desk(e,b.bar_binary())
d.config_text=d.config_text.replace('WORKSPACES=10','WORKSPACES=5')
d.configure('BAR_PINS=light out\nBAR_GAUGES=light out\nBAR_OVERFLOW=out\n')
def start(script,*args):
 p=subprocess.Popen([os.environ.get('FIXTURE_PYTHON',sys.executable),'-I',str(Path(__file__).with_name(script+'.py')),*args],env=d.env,stdout=subprocess.PIPE,text=True)
 d.children.append(p)
 return p
def read(p,want):
 assert select.select([p.stdout],[],[],10)[0],want
 got=p.stdout.readline().strip()
 print('received',p.pid,got)
 assert got.startswith(want),(got,want)
def hosts():
 return len([p for p in d.ours() if Path('/proc/%d/comm'%p).exists() and Path('/proc/%d/comm'%p).read_text().strip()=='swaybar'])
def shot(label):
 time.sleep(.55)
 print(label,d.area(),d.sway_focus(),hosts(),[(t.id,t.rect) for t in d.state().targets() if t.id.startswith('tray')])
 print('mem', [v for v in Path('/proc/%d/smaps_rollup'%d.bar_pid()).read_text().splitlines() if v.startswith(('Rss:','Pss:'))])
 d.shot(label)
def targ(n):
 s=d.until(lambda s:s.bar() and len([t for t in s.targets() if t.id.startswith('tray')])==n,'target count '+str(n))
 return [t for t in s.targets() if t.id.startswith('tray')]
def pointer(x,y,button):
 d.move(x,y);time.sleep(.13)
 for down in (1,0):
  d.pointer.send(5,2,d.stamp(),button,down);d.pointer.send(5,4);d.pointer.sync();time.sleep(.13)
def swap(on):
 marker=d.run/"spark-shell-bar.probe"
 if on: marker.touch()
 else: marker.unlink(missing_ok=True)
 for k in ['off','on']:
  r=d.shell('bar','tray',k);assert r.returncode==0,r.said
 assert b.settle(lambda:hosts()==int(not on))
 time.sleep(.7)
def logs():
 print((d.run/'spark-shell-bar.log').read_text(errors='replace')[-900:])
try:
 bus=subprocess.Popen(['dbus-daemon','--session','--nofork','--print-address=1'],stdout=subprocess.PIPE,text=True)
 d.env['DBUS_SESSION_BUS_ADDRESS']=bus.stdout.readline().strip()
 d.env['SPARK_SHELL_FENCE']='prove'
 print('binary',hashlib.sha256(b.bar_binary().read_bytes()).hexdigest())
 import shutil,statistics,math
 helper=d.work/'bin/python3'
 profile=d.work/'lookup'
 helper.write_text('#!/bin/sh\ncase "$*" in *--tray-icon*) t=$(date +%s%N); '+shutil.which('python3')+' "$@"; rc=$?; echo "$t $(date +%s%N)" >>'+str(profile)+'; exit $rc;; esac\nexec '+shutil.which('python3')+' "$@"\n')
 helper.chmod(0o700)
 d.start()
 d.sway('output',b.OUT,'mode','760x1200');d.space=(760,1200)
 term=d.terminal('rail-proof')
 for args in [('tray','on'),('top',),('right',)]:
  r=d.shell('bar',*args);assert not r.returncode,r.said
 assert b.settle(lambda:d.area()==(0,36,700,1164))

 import signal
 a=start('burst-item','32');read(a,'registered')

 def summary(values):
  a=sorted(values)
  return [round(i,2) for i in [statistics.median(a),a[math.ceil(.95*len(a))-1],max(a)]]
 for mode,x,y in [('native',682,18),('integrated',730,1178)]:
  if mode=='integrated':swap(True);read(a,'registered');targ(1)
  time.sleep(1)
  d.move(x,y);time.sleep(.2)
  for stress in [0,2]:
   loads=[subprocess.Popen([sys.executable,'-I','-c','while True: pass'],env=d.env) for _ in range(stress)]
   try:
    results=[]
    for i in range(32):
     a.send_signal(signal.SIGUSR1);read(a,'sent')
     time.sleep(.12)
     t=time.time_ns();d.move(x,y);time.sleep(.08);d.button(True);time.sleep(.04);release=time.time_ns();d.button(False)
     assert select.select([a.stdout],[],[],6)[0] and a.stdout.readline().strip()=='activated'
     end=time.time_ns()
     time.sleep(.18)
     lookups=[tuple(map(int,l.split())) for l in profile.read_text().splitlines()] if profile.exists() else []
     hit=max([(stop-start)/1e6 for start,stop in lookups if start<end and stop>t],default=0)
     row=[(end-t)/1e6,(end-release)/1e6,hit]
     if i>=2:
      results.append(row);print('sample',mode,stress,*[round(n,2) for n in row])
    print('summary',mode,stress,*map(summary,zip(*results)), 'helpers',len(lookups))
   finally:
    for p in loads:p.terminate();p.wait()
finally:
 d.stop();bus.terminate()
