from pathlib import Path
import sys,time,os,subprocess,select,hashlib
sys.path.insert(0,str(Path.cwd() / 'test'))
import bar_desktop_proof as b
b.fenced()
e=Path(os.environ['XDG_RUNTIME_DIR']) / 'pressure';e.mkdir(exist_ok=True)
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
 d.machine("class/power_supply/BAT0/capacity","9\n");d.flag("pw-dump",True,b.RECORDING)
 d.start()
 d.sway('output',b.OUT,'mode','760x1200');d.space=(760,1200)
 term=d.terminal('rail-proof')
 for args in [('tray','on'),('top',),('right',)]:
  r=d.shell('bar',*args);assert not r.returncode,r.said
 assert b.settle(lambda:d.area()==(0,36,700,1164))

 swap(True)
 d.shell('bar','top')
 d.until(lambda s:s.status=='ok' and s.bar().width==760 and s.find('mic.name').state=='records' and s.find('bat.name').state=='wrong','warnings')
 saved=d.settings.read_bytes()
 def sample(size,full):
  d.sway('output',b.OUT,'mode',str(size)+'x760');d.space=(size,760)
  d.until(lambda s:s.bar().width==size and s.status=='ok' and (not full or any(t.id.startswith('tray') for t in s.targets())),'correct width')
  time.sleep(.35)
  s=d.state()
  print(size,'busy' if full else 'empty',[(t.id,t.rect,t.state) for t in s.targets() if t.id in ('mic.name','bat.name','more','tray')])
  if size in (510,460,410,350):d.shot(('full' if full else 'empty')+str(size))
  return {t.id for t in s.targets() if t.id in ('mic.name','bat.name') and t.state in ('wrong','records')}
 sizes=[700,560,510,490,460,440,410,390,350,320]
 empty={size:sample(size,False) for size in sizes}
 wave=[start('matrix-item','32') for i in range(8)]
 for a in wave:read(a,'registered')
 time.sleep(1)
 for size in sizes:
  gone=empty[size]-sample(size,True)
  if gone:print('lost warning',size,sorted(gone))
 assert saved==d.settings.read_bytes()
 d.sway('output',b.OUT,'mode','1100x264');d.space=(1100,264)
 for edge in ('left','right'):
  r=d.shell('bar',edge);assert not r.returncode,r.said
  s=d.until(lambda s:s.bar().edge==edge and s.find('tray') and s.find('mic.name').state=='records' and s.find('bat.name').state=='wrong','minimum-height warnings')
  time.sleep(.6);print('minimum rail',edge,[(t.id,t.rect) for t in s.targets()]);d.shot('minimum-'+edge)
  assert s.find('more') and s.find('menu') and s.find('workspace:1')
  rows=sorted((t.y,t.h) for t in s.targets());assert rows==[(44*i,44) for i in range(6)]
  d.click(30 if edge=='left' else 1070,242);time.sleep(.8);d.shot(edge+'-list')
  d.key('Escape');time.sleep(.2);d.key('Escape');time.sleep(.5)
 print('PRESSURE PASS')
finally:
 logs();d.stop();bus.terminate()
