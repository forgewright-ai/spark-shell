from pathlib import Path
import sys,time,os,subprocess,select,hashlib
sys.path.insert(0,str(Path.cwd() / 'test'))
import bar_desktop_proof as b
b.fenced()
e=Path(os.environ['XDG_RUNTIME_DIR']) / 'restart';e.mkdir(exist_ok=True)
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
 print(round(time.monotonic(),3),'received',p.pid,got)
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

 swap(True)
 saved=d.settings.read_bytes();focus=d.sway_focus()
 a=start('cmb-named','32');read(a,'registered');targ(1)
 slow=start('async-slow-name','32');read(slow,'registered');read(slow,'busy')
 t=time.monotonic()
 extra=start('matrix-item','32');read(extra,'registered');targ(2)
 print('new registration to visible seconds',round(time.monotonic()-t,3))
 assert time.monotonic()-t<3
 extra.terminate();extra.wait();targ(1)
 slow.terminate();slow.wait()
 replacement=start('async-fast-name','32');read(replacement,'registered')
 targ(2);shot('replacement')
 d.click(730,1178);read(replacement,'activated')
 before=[(t.id,t.rect) for t in d.state().targets()]
 d.move(730,1178);time.sleep(.2)
 def hold(n):
  d.pointer.send(5,2,d.stamp(),272,n);d.pointer.send(5,4);d.pointer.sync();time.sleep(.12)
 hold(1)
 wave=[start('matrix-item','32') for i in range(20)]
 for p in wave:read(p,'registered')
 time.sleep(.5);shot('held')
 assert before==[(t.id,t.rect) for t in d.state().targets()]
 hold(0);read(replacement,'activated')
 d.until(lambda s:s.find('tray'),'compact under load')
 d.click(730,1178);time.sleep(.5);shot('open')
 for p in wave:p.terminate();p.wait()
 time.sleep(1);shot('frozen')
 d.key('Escape');time.sleep(.3);d.key('Escape');time.sleep(1)
 assert d.state().find('tray');shot('stable')
 d.sway('output',b.OUT,'mode','760x1250');d.space=(760,1250)
 targ(2);time.sleep(1);shot('settled')
 assert len([t for t in d.state().targets() if t.id.startswith('tray')])==2
 d.click(730,1228);read(replacement,'activated')
 d.click(730,1184);read(a,'activated')
 assert d.sway_focus()==focus and saved==d.settings.read_bytes()
 replacement.terminate();replacement.wait();targ(1)
 a.terminate();a.wait();targ(0);shot('empty')
 print('RESTART PASS')
finally:
 logs();d.stop();bus.terminate()
