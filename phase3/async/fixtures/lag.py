from pathlib import Path
import sys,time,os,subprocess,select,hashlib
sys.path.insert(0,str(Path.cwd() / 'test'))
import bar_desktop_proof as b
b.fenced()
e=Path(os.environ['XDG_RUNTIME_DIR']) / 'lag';e.mkdir(exist_ok=True)
d=b.Desk(e,b.bar_binary())
d.config_text=d.config_text.replace('WORKSPACES=10','WORKSPACES=5')
d.configure('BAR_PINS=light out\nBAR_GAUGES=light out\nBAR_OVERFLOW=out\n')
def start(script,*args):
 p=subprocess.Popen([os.environ.get('FIXTURE_PYTHON',sys.executable),'-I',str(Path(__file__).with_name(script+'.py')),*args],env=d.env,stdout=subprocess.PIPE,bufsize=0)
 d.children.append(p)
 return p
def read(p,want):
 assert select.select([p.stdout],[],[],10)[0],want
 got=p.stdout.readline().decode().strip()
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
 bus=subprocess.Popen(['dbus-daemon','--session','--nofork','--print-address=1'],stdout=subprocess.PIPE,bufsize=0)
 d.env['DBUS_SESSION_BUS_ADDRESS']=bus.stdout.readline().decode().strip()
 d.env['SPARK_SHELL_FENCE']='prove'
 print('binary',hashlib.sha256(b.bar_binary().read_bytes()).hexdigest())
 d.start()
 d.sway('output',b.OUT,'mode','760x1200');d.space=(760,1200)
 term=d.terminal('rail-proof')
 for args in [('tray','on'),('top',),('right',)]:
  r=d.shell('bar',*args);assert not r.returncode,r.said
 assert b.settle(lambda:d.area()==(0,36,700,1164))

 import signal

 a=start('cmb-named','32');read(a,'registered')
 for mode,x,y in [('native',682,18),('combined',730,1178)]:
  if mode=='combined':
   swap(True);read(a,'registered');targ(1)
  time.sleep(.8)
  shot(mode)
  # Hold up the second client only during its first property request.
  lag=start('slow-item','32');read(lag,'registered');read(lag,'busy')
  t=time.monotonic()
  d.click(x,y)
  read(a,'activated')
  print(mode,'other app activation seconds',round(time.monotonic()-t,3))
  read(lag,'resumed')
  time.sleep(8);shot(mode+'-recovered')
  assert lag.poll() is None
  if mode=='native':
   d.click(646,18);read(lag,'activated')
  else:
   print('after 8s',len([t for t in d.state().targets() if t.id.startswith('tray')]))
   assert len([t for t in d.state().targets() if t.id.startswith('tray')])==2;d.click(730,1178);read(lag,'activated')
   swap(False);read(lag,'registered');read(a,'registered');time.sleep(1);shot('native-restored')
   d.click(646,18);time.sleep(.3);d.click(682,18);read(lag,'activated');read(a,'activated')
  lag.terminate();lag.wait()
  time.sleep(.7)
 logs()
finally:
 d.stop();bus.terminate()
