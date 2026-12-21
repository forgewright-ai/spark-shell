from pathlib import Path
import sys,time,os,subprocess,select,hashlib
sys.path.insert(0,str(Path.cwd() / 'test'))
import bar_desktop_proof as b
b.fenced()
e=Path(os.environ['XDG_RUNTIME_DIR']) / 'stall';e.mkdir(exist_ok=True)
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
 import shutil
 pidfile=d.run/'helperpid'
 helper=d.work/'bin/python3'
 helper.write_text('#!/bin/sh\ncase "$*" in *"--tray-icon stall"*) echo $$ >'+str(pidfile)+';exec sleep 12;;esac\nexec '+shutil.which('python3')+' "$@"\n')
 helper.chmod(0o700)
 d.start()
 d.sway('output',b.OUT,'mode','760x1200');d.space=(760,1200)
 term=d.terminal('rail-proof')
 d.shell('bar','right')
 swap(True)
 a=start('matrix-item','32');read(a,'registered');targ(1)
 for mode in ['cancel','timeout']:
  slow=start('stall-item','32');read(slow,'registered')
  b.wait_for(lambda:pidfile.exists() and pidfile.read_text().strip(),'blocked artwork')
  p=Path('/proc')/pidfile.read_text().strip()
  assert p.exists()
  start_at=time.monotonic()
  d.click(730,1178);read(a,'activated')
  print(mode,'input during lookup seconds',round(time.monotonic()-start_at,3));assert p.exists()
  if mode=='cancel':
   slow.terminate();slow.wait()
  b.wait_for(lambda:not p.exists(),'helper reaped',4)
  duration=time.monotonic()-start_at
  print(mode,'helper gone seconds',round(duration,3))
  if mode=='cancel':
   assert duration<1.8
  else:
   targ(2);shot('fallback-pixmap')
   assert (224,64,32) in d.grab(715,1163,30,30).colors()
   d.click(730,1178);read(slow,'activated')
   slow.terminate();slow.wait()
  pidfile.unlink()
  targ(1)
 print('STALL PASS')
finally:
 d.stop();bus.terminate()
