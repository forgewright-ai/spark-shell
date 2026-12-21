"""Run from a clean, prebuilt #425 checkout. --smoke uses a headless output.
--tablet requires a separate local text VT, an external keyboard, and a free seat.
Only exercise bar, pad and keyboard controls. This is not an OS sandbox.
"""
from pathlib import Path
import os, shutil, subprocess, sys, tempfile, time

HEAD = 'da908ac1b2553bd7a2136e1e07e51836b711ad31'
repo = Path.cwd().resolve()
native = sys.argv[2:] == ['--native']
if native:
    sys.argv.pop()
if sys.argv[1:] not in (['--smoke'], ['--tablet']) or os.geteuid() == 0:
    sys.exit('Run as a regular user with --smoke or --tablet')
tablet = sys.argv[1] == '--tablet'
if tablet and (not os.isatty(0) or not os.ttyname(0).startswith('/dev/tty') or os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY')):
    sys.exit('Use a fresh text VT, outside any graphical session')
if subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip() != HEAD or subprocess.check_output(['git','status','--porcelain']):
    sys.exit('Expected a clean checkout at ' + HEAD)
if any(ch not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/.-_' for ch in str(repo)):
    sys.exit('Use a simple checkout path without spaces')
from gi.repository import GLib
import dbus
tools = ['sway','swaymsg','swaybar','foot','jq','dbus-daemon','wtype','grim']
for t in tools:
    if not shutil.which(t):
        sys.exit('Missing ' + t)
bins = repo / 'component/target/release'
for n in ('bar','winpad','dialog'):
    if not os.access(bins / ('spark-'+n),os.X_OK):
        sys.exit('Missing local build of spark-'+n)
keep = {k:v for k,v in os.environ.items() if k in ('PATH','USER','LOGNAME','LANG','XDG_SESSION_ID','XDG_SEAT','XDG_VTNR')}
os.environ.clear()
if tablet:
    keep['PATH']='/usr/bin:/bin'
os.environ.update(keep)
os.umask(0o077)
with tempfile.TemporaryDirectory(dir='/tmp',prefix='rail-') as tmp:
    base=Path(tmp)
    for n in ('home','tmp','run','pts'):
        (base/n).mkdir()
    os.environ.update(HOME=str(base/'home'), TMPDIR=str(base/'tmp'), XDG_RUNTIME_DIR=str(base/'run'),
                      SPARK_SHELL_PTS_DIR=str(base/'pts'), SPARK_SHELL_FENCE='prove',
                      SPARK_SHELL_NO_APPLY='1', SPARK_SHELL_SEMANTIC_URL='none',
                      SPARK_SHELL_WINPAD=str(bins/'spark-winpad'), SPARK_SHELL_BAR=str(bins/'spark-bar'))
    sys.path.insert(0,str(repo/'test'))
    import bar_desktop_proof as b
    b.fenced()
    d=b.Desk(base,b.bar_binary())
    d.config_text=d.config_text.replace('WORKSPACES=10','WORKSPACES=5').replace('POINTER=proof-blank 24\n','')
    d.configure('BAR_PINS=light out\nBAR_GAUGES=light out\nBAR_OVERFLOW=out\n')
    for v in ('XCURSOR_THEME','XCURSOR_PATH','XCURSOR_SIZE'):
        d.env.pop(v,None)
    for tool in ('sudo','doas','pkexec','systemctl','loginctl','poweroff','shutdown','reboot','nmcli','rfkill','pactl','playerctl'):
        file=d.work/'bin'/tool
        file.write_text('#!/bin/sh\nexit 1\n')
        file.chmod(0o700)
    # Keep the proof's device doubles. Let Home open a real terminal.
    (d.work/'bin/foot').unlink()
    (d.home/'.config/foot').mkdir(exist_ok=True)
    (d.home/'.config/foot/dialog.ini').write_text('[main]\nfont=monospace:size=12\n')
    d.env.update(SPARK_SHELL_DIALOG=str(bins/'spark-dialog'),SHELL='/bin/sh',PATH=str(repo)+':'+d.env['PATH'])
    if not native:
        d.env['SPARK_SHELL_FENCE']='prove'
        (d.run/'spark-shell-bar.probe').touch()
    if tablet:
        d.env.update({k:v for k,v in keep.items() if k.startswith('XDG_')})
        d.env['WLR_BACKENDS']='drm,libinput'
        d.env.pop('WLR_RENDERER',None)
        d.env['XDG_SESSION_TYPE']='wayland'
    else:
        d.env['DBUS_SYSTEM_BUS_ADDRESS']='unix:path='+str(base/'absent')
    binds=['bindsym Ctrl+F7 exec spark-shell desktop pad place bar 0 44',
           'bindsym Ctrl+F8 exec spark-shell desktop pad place "left center" 0 44',
           'bindsym Ctrl+F9 exec spark-shell desktop pad place "right center" 0 44',
           'bindsym Ctrl+F1 output * transform normal','bindsym Ctrl+F2 output * transform 90',
           'bindsym Ctrl+F3 output * transform 270','bindsym Ctrl+F4 output * scale 1',
           'bindsym Ctrl+F5 output * scale 1.5','bindsym Ctrl+F6 output * scale 2',
           'set $mod Mod4','xwayland disable','focus_follows_mouse no','mouse_warping none','bindsym Ctrl+Alt+BackSpace exit','bindsym F12 exit',
           'bindsym F10 exec foot','bindsym F11 kill','bindsym F9 exec spark-shell desktop keyboard screen toggle']
    for i,cmd in enumerate(['top','bottom','left','right','size 12','size 18','tray on','tray off'],1):
        binds.append('bindsym F%d exec spark-shell bar %s'%(i,cmd))
    item=d.work/'item.py'
    if not native:
        binds.append('bindsym Ctrl+F10 exec python3 -I '+str(item)+' '+str(repo/'test')+' 32 crowd')
    if not tablet:
        binds.append('output HEADLESS-1 mode 760x1200')
    d.config.write_text('\n'.join(binds+d.keys_line+d.own)+'\n')
    try:
        bus=b.tray_bus(d)
        d.start()
        sway=d.children[1]
        print('Started',HEAD,'native' if native else 'integrated','F12 exits. F1-F4 edges. F5/F6 sizes. F7/F8 tray. F9 keyboard. F10 terminal. F11 close focused window.',flush=True)
        terminal=subprocess.Popen(['foot','--title','Bar test','/bin/sh'],cwd=d.home,env=d.env,stderr=subprocess.DEVNULL)
        d.children.append(terminal)
        b.wait_for(lambda:d.node(terminal.pid),'foot')
        held=d.terminal('Waiting window','proofpad')
        result=d.shell('desktop','window','min',str(d.node(held.pid)['id']))
        if result.returncode:
            raise RuntimeError(result.said)
        b.wait_for(lambda:d.pad_pid() and d.pad_says()==(False,1),'one window on the test Winpad',30)
        print('Winpad ready',flush=True)
        # One client follows the session watcher. An activation opens a
        # distinct terminal so a misplaced tap is immediately visible.
        item.write_text("""import sys, subprocess, os
sys.path.insert(0,sys.argv.pop(1))
import tray_standin as t
import dbus.service
t.DBusGMainLoop(set_as_default=True)
bus=dbus.SessionBus()
name=t.ITEM+'-'+str(os.getpid())+'-1'
held=dbus.service.BusName(name,bus)
class Example(t.Item):
    @dbus.service.method(t.ITEM,in_signature='ii',out_signature='')
    def Activate(self,x,y):
        subprocess.Popen(['foot','--app-id','tray-hit','--title',self.title,'sh','-c','echo "$1"; sleep 4','sh',self.title])
    def props(self):
        props=super().props()
        props['Title']=self.title
        return props
items=[]
for n in (range(1,31) if 'crowd' in sys.argv else [0]):
    obj=Example(held,'/Orange/'+str(n) if n else '/StatusNotifierItem')
    obj.title='Orange '+str(n) if n else 'Tray hit'
    items.append(obj)
def register(owner):
    if owner:
        watcher=bus.get_object('org.kde.StatusNotifierWatcher','/StatusNotifierWatcher')
        for obj in items:
            watcher.RegisterStatusNotifierItem(obj.__dbus_object_path__ if len(items)>1 else name,dbus_interface='org.kde.StatusNotifierWatcher')
watch=bus.watch_name_owner('org.kde.StatusNotifierWatcher',register)
t.GLib.MainLoop().run()
""")
        d.children.append(subprocess.Popen([sys.executable,'-I',str(item),str(repo/'test'),'32'],env=d.env))
        if tablet:
            inputs=[i['name'] for i in d.ask('get_inputs') if i['type']=='touch']
            if not inputs:
                raise RuntimeError('No touchscreen on this seat. Physical acceptance remains open.')
            print('Touch devices',inputs,flush=True)
            sway.wait()
            if not native and (d.run/'spark-shell-bar.native').exists():
                raise RuntimeError('The host fell back. Integrated acceptance remains open.')
        else:
            d.space=(760,1200)
            d.until(lambda s:s.status=='ok' and s.find('menu'),'Home')
            d.click(22,18)
            b.wait_for(lambda:(d.sway_focus() or [None]*3)[2]=='spark-dialog','real Home dialog')
            time.sleep(2)
            print('Home',d.sway_focus(),flush=True)
            assert d.sway_focus()[2]=='spark-dialog'
            d.sway('kill')
            for key,edge in [('F2','bottom'),('F3','left'),('F4','right'),('F1','top')]:
                d.key(key)
                d.until(lambda s:s.status=='ok' and s.bar().edge==edge,edge)
                print(edge,d.area(),flush=True)
            d.key('F6')
            d.until(lambda s:s.status=='ok' and s.bar().height>36,'large bar')
            d.key('F5')
            d.until(lambda s:s.status=='ok' and s.bar().height==36,'standard bar')
            d.key('F7')
            if native:
                b.wait_for(lambda:(224,64,32) in d.grab(725,0,35,36).colors(),'native orange icon',30)
                d.click(742,18)
            else:
                st=d.until(lambda s:s.status=='ok' and any(t.id.startswith('tray') for t in s.targets()),'integrated tray')
                target=next(t for t in st.targets() if t.id.startswith('tray'))
                d.click(target.mid,18)
                if target.id=='tray':
                    time.sleep(.6)
                    d.key('Return')
            b.wait_for(lambda:(d.sway_focus() or [None]*3)[2]=='tray-hit','activation from test icon')
            print('Tray icon activated',flush=True)
            if not native:
                d.chord('ctrl','F10')
                d.until(lambda s:s.status=='ok' and s.find('tray'),'compact Tray')
                print('Crowd ready',flush=True)
            d.key('F8')
            b.wait_for(lambda:(224,64,32) not in d.grab(725,0,35,36).colors(),'tray off')
            d.until(lambda s:not any(t.id.startswith('tray') for t in s.targets()),'no integrated icon')
            d.until(lambda s:s.status=='ok' and s.find('menu'),'bar ready')
            d.key('F9')
            b.wait_for(lambda:d.area()[3]<1100,'docked keyboard')
            print('Keyboard docked',flush=True)
            d.key('F9')
            b.wait_for(lambda:d.area()[3]==1164,'keyboard closed')
            d.key('F12')
            sway.wait(timeout=15)
    finally:
        d.stop()
        if d.left:
            print('Proof cleanup',d.left,flush=True)
        if d.ours():
            raise RuntimeError("A test process outlived Sway")
    print('Session ended')
