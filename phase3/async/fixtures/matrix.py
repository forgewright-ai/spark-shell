from pathlib import Path
import sys,time,os,subprocess,select,hashlib
sys.path.insert(0,str(Path.cwd() / 'test'))
import bar_desktop_proof as b
b.fenced()
e=Path(os.environ['XDG_RUNTIME_DIR']) / 'matrix';e.mkdir(exist_ok=True)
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
 d.start()
 d.sway('output',b.OUT,'mode','760x1200');d.space=(760,1200)
 term=d.terminal('rail-proof')
 for args in [('tray','on'),('top',),('right',)]:
  r=d.shell('bar',*args);assert not r.returncode,r.said
 assert b.settle(lambda:d.area()==(0,36,700,1164))

 import signal
 # Reuse installed artwork under an app-private name.
 import shutil
 shutil.copy('/usr/share/icons/hicolor/32x32/apps/chromium.png',d.home/'spark-test-private.png')
 app=start('private-item','32');read(app,'registered');time.sleep(1);shot('native-private')
 print('native private colors',len(d.grab(671,6,23,23).colors()))
 swap(True);read(app,'registered');targ(1);shot('probe-private')
 print('probe private colors',len(d.grab(715,1163,30,30).colors()));logs()
 app.terminate();app.wait();targ(0)
 a=start('matrix-item','32','dual');read(a,'registered');assert len(targ(1))==1;shot('dual')
 for state in ('Passive','NeedsAttention','Active'):
  a.send_signal(signal.SIGUSR1);read(a,state);targ(int(state!='Passive'));shot(state)
 a.terminate();a.wait();targ(0)
 saved=d.settings.read_bytes()
 large=start('matrix-item','2048');read(large,'registered');targ(1);shot('large');logs();print("large icon pixels", (224,64,32) in d.grab(715,1163,30,30).colors())
 print('high water',next(l for l in Path('/proc/%d/status'%d.bar_pid()).read_text().splitlines() if l.startswith('VmHWM')))
 large.terminate();large.wait();targ(0)
 items=[]
 for i in range(8):
  a=start('matrix-item','32');items.append(a);read(a,'registered')
 time.sleep(1);shot('eight')
 for edge in ['top','bottom','left','right']:
  r=d.shell('bar',edge);assert not r.returncode,r.said
  d.until(lambda s:s.bar() and s.bar().edge==edge and any(t.id.startswith('tray') for t in s.targets()),'items on '+edge)
  time.sleep(.7);shot(edge)
 print('after manual movement',set(d.settings.read_text().splitlines())^set(saved.decode().splitlines()))
 saved=d.settings.read_bytes()
 d.shell('desktop','keyboard','screen','on');time.sleep(1);shot('docked')
 d.sway('fullscreen','enable');time.sleep(1);shot('fullscreen')
 d.sway('fullscreen','disable')
 d.shell('desktop','keyboard','screen','off')
 d.sway('create_output');time.sleep(1)
 d.sway('output','HEADLESS-2','mode','1600x2400','scale','2');time.sleep(2)
 def outputs():
  print('outputs',[(k,v.scale,[(t.id,t.rect) for t in v.targets if t.id.startswith('tray')]) for k,v in d.state().outputs.items()])
 outputs()
 d.sway('output',b.OUT,'unplug');time.sleep(3);outputs()
 d.shot('survivor','HEADLESS-2')
 for p in items:p.terminate();p.wait()
 time.sleep(1);outputs();print('hotplug profile',saved==d.settings.read_bytes())
finally:
 logs();d.stop();bus.terminate()
