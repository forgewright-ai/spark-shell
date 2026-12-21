from pathlib import Path
import sys,time,os,subprocess,select,hashlib
sys.path.insert(0,str(Path.cwd() / 'test'))
import bar_desktop_proof as b
b.fenced()
e=Path(os.environ['XDG_RUNTIME_DIR']) / 'actions';e.mkdir(exist_ok=True)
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
 ini=d.home/'.config/keepassxc/keepassxc.ini';ini.parent.mkdir(parents=True,exist_ok=True)
 ini.write_text("[General]\nConfigVersion=2\n\n[GUI]\nShowTrayIcon=true\nMinimizeToTray=true\nMinimizeOnStartup=true\nTrayIconAppearance=monochrome-light\n")
 lib=os.environ.get('QT_FIXTURE_LIB','')
 qt=subprocess.Popen([os.environ.get('KEEPASSXC','keepassxc')],env=dict(d.env,LD_LIBRARY_PATH=lib,QT_PLUGIN_PATH=(lib+'/qt5/plugins' if lib else ''),QT_QPA_PLATFORM='wayland',QT_ACCESSIBILITY='0'),cwd=d.home)
 d.children.append(qt);time.sleep(3);shot('native')
 swap(True);targ(1);shot('inline')
 assert not d.node(qt.pid)
 pointer(730,1178,273);time.sleep(.8);shot('exported')
 d.key('Return');assert b.settle(lambda:d.node(qt.pid));shot('return');logs()
 swap(False);shot('rollback')
 d.click(682,18);assert b.settle(lambda:not d.node(qt.pid)) and qt.poll() is None;shot('native-click')
 swap(True);targ(1);d.click(730,1178);assert b.settle(lambda:d.node(qt.pid));shot('handoff')
 qt.terminate();qt.wait(7)
 targ(0)
 d.shell('bar','tray','off');time.sleep(.8)
 d.until(lambda s:s.status=="ok" and s.bar().edge=="right" and s.bar().height==1200 and s.parts(),"settled disabled")
 time.sleep(1.5);shot("disabled")
 baseline=[(t.id,t.rect) for t in d.state().targets()]
 print("baseline",baseline)
 assert 'libsystemd.so' not in Path('/proc/%d/maps'%d.bar_pid()).read_text()
 holder=start('active-watch');read(holder,'ready')
 named=start('cmb-named','32');read(named,'registered');read(holder,'item joins')
 d.shell('bar','tray','on');read(holder,'host joins')
 targ(1);shot('external');d.click(730,1178);read(named,'activated')
 holder.terminate();holder.wait();read(named,'registered');time.sleep(.6);targ(1);shot('recovered');d.click(730,1178);read(named,'activated');logs()
 d.move(730,1178);d.wheel(1);read(named,'scroll')
 pix=subprocess.Popen(['/usr/bin/python3',str(Path(__file__).with_name('cmb-player.py'))],env=dict(d.env,PYTHONPATH=os.environ.get('GTK_FIXTURE_PATH',''),GDK_BACKEND='wayland'),stdout=subprocess.PIPE,text=True)
 d.children.append(pix);read(pix,'registered')
 targ(2);shot('named-and-pixmap')
 colors=d.grab(715,1163,30,30).colors()
 assert (224,64,32) in colors, list(colors)[:4]
 assert len(d.grab(715,1119,30,30).colors())>20
 pointer(730,1178,273);read(pix,'context');assert b.settle(lambda:d.node(pix.pid));shot('app-menu')
 r=d.node(pix.pid)['rect'];d.click(r['x']+r['width']//2,r['y']+52)
 read(pix,'paused');shot('app-action')
 pix.terminate();pix.wait();targ(1)
 saved=d.settings.read_bytes()
 others=[]
 for i in range(7):
  a=start('cmb-named','32');others.append(a);read(a,'registered')
  if i in (1,2,6): time.sleep(.6);shot('count-'+str(i+2))
 d.sway('output',b.OUT,'mode','760x740');d.space=(760,740)
 d.until(lambda s:s.find('tray'),'compact')
 time.sleep(1);shot('compact')
 d.click(730,718);shot('activation-only');d.key('Return');read(named,'activated');time.sleep(.6);assert d.sway_focus() and d.sway_focus()[2]=='foot'
 for btn,event in [(274,'secondary'),(273,'context')]:
  d.click(730,718);shot('list-'+event)
  pointer(420,365,btn);read(named,event)
 for a in others:a.terminate();a.wait()
 time.sleep(.8);assert d.state().find('tray');shot('stable')
 d.click(730,718);time.sleep(.5);shot("single-list");d.move(360,675);time.sleep(.25);d.wheel(1)
 if select.select([named.stdout],[],[],1.5)[0]:read(named,'scroll')
 else:raise AssertionError('compact wheel')
 d.key('Right')
 if select.select([named.stdout],[],[],1.5)[0]:read(named,'scroll')
 else:raise AssertionError('compact Right')
 d.click(360,675);read(named,'activated')
 named.terminate();named.wait();targ(0);shot('gone')
 d.sway('output',b.OUT,'mode','760x1200');d.space=(760,1200)
 time.sleep(1.5);shot('restored')
 print("final",[(t.id,t.rect) for t in d.state().targets()])
 print('same empty geometry',baseline==[(t.id,t.rect) for t in d.state().targets()],'settings',saved==d.settings.read_bytes())
 assert saved==d.settings.read_bytes() and baseline==[(t.id,t.rect) for t in d.state().targets()]
 print('COMBINED PASS')
finally:
 logs();d.stop();bus.terminate()
