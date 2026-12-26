#!/usr/bin/env python3
"""Jobs (#a4-archive-jobs): an extract, a compress or the keep of an exhibition, apart from its page, one at a time.

    archive_job.py new DIR KIND NAME WHERE      -> a job's id, its record made, waiting; WHERE the folder it writes to
    archive_job.py run DIR ID extract ARCHIVE FOLDER
    archive_job.py run DIR ID compress FOLDER NAME PATH...
    archive_job.py run DIR ID keep FOLDER NAME COMMAND WORK:BYTES...   -> lib/exhibition_job.py, FOLDER the exhibitions' own
    archive_job.py status DIR ID                -> its record; a look by a person, so it ends with no notification
    archive_job.py stop DIR ID                  -> its record, once it ended (2 s at most)
    archive_job.py claim DIR ID                 -> an ended job's record, taken once: it is gone after
    archive_job.py claim-in DIR FOLDER          -> the record of a job that ended writing to FOLDER, taken once; {} for none
    archive_job.py list DIR                     -> every job's record, the dead ones swept first
    archive_job.py end DIR                      -> every live job stopped: the desktop's end

DIR is the jobs' folder, mode 700: the runtime folder's, or the state folder's where there is none (the Mac). Per id:
ID.json the record (a name, two counts, a state; nothing of the archive's contents), ID.lock held by the job for as
long as it runs, which is how a job proves it is alive, ID.pid its pid and its start, ID.seen touched when a person
looks. A pid is signalled only while that lock is held, and only when it still started when the job did.
"""
import fcntl
import json
import os
import re
import secrets
import signal
import stat
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import archive  # noqa: E402
import exhibition_job  # noqa: E402
from spark_lang import tr  # noqa: E402

ID = re.compile(r'[0-9a-f]{16}\Z')
FINAL = ('done', 'failed', 'stopped', 'ended')
LOOKED = 3          # seconds: a job looked at this recently is seen by a person, who needs no notification
UNTOLD = 86400      # seconds an ended record waits to be shown (#a4-archive-jobs, correction 8): then it goes unshown
STOP_WAIT = 2.0     # seconds a stop waits for the job to end
TELL_EVERY = 0.25   # seconds between two writes of the record
STARTING = 10       # seconds a new job has to take its lock before it counts as dead
LOCKING = 5         # seconds a job waits for its own lock: a look holds it shared for an instant (held), a second run of the same job for good


class Refused(Exception):
    pass


class Stopped(BaseException):
    """A stop or the session's end, raised where the job is, so the engine removes what it wrote."""


# --- the folder and an id, checked before any file is opened
def folder_ok(d):
    st = os.lstat(d)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o077:
        raise Refused('the jobs folder is not ours')


def path_of(d, job, part):
    if not isinstance(job, str) or not ID.match(job):
        raise Refused('no such job')
    folder_ok(d)
    p = os.path.join(d, job + part)
    try:
        st = os.lstat(p)
    except FileNotFoundError:
        raise Refused('no such job') from None
    if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid():
        raise Refused('no such job')
    return p


def read(d, job):
    fd = os.open(path_of(d, job, '.json'), os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd) as f:
        rec = json.load(f)
    rec['id'] = job
    return rec


def write(d, job, rec):
    tmp = os.path.join(d, '.%s.%d' % (job, os.getpid()))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump({k: v for k, v in rec.items() if k != 'id'}, f)
    os.replace(tmp, os.path.join(d, job + '.json'))


# --- alive: the job's lock held, and its pid still the process that started then
def born(pid):
    """When a process started: /proc's clock tick, or ps's start time where there is no /proc (the Mac)."""
    try:
        with open('/proc/%d/stat' % pid, encoding='utf-8', errors='replace') as f:
            return f.read().rsplit(') ', 1)[1].split()[19]
    except (OSError, IndexError):
        pass
    if os.path.isdir('/proc/self'):
        return ''
    try:
        # in one zone and one language whoever asks: a stop from a shell of another TZ or LANG reads the same start
        return subprocess.run(['ps', '-o', 'lstart=', '-p', str(pid)], capture_output=True, text=True, timeout=5,
                              env={**os.environ, 'TZ': 'UTC0', 'LC_ALL': 'C'}).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def held(d, job):
    """Whether a job holds its lock: alive, whatever else can be read of it. Never marked ended, nothing swept."""
    try:
        fd = os.open(path_of(d, job, '.lock'), os.O_RDONLY | os.O_NOFOLLOW)
    except (Refused, OSError):
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False   # free: no job holds it
    except BlockingIOError:
        return True
    finally:
        os.close(fd)


def alive(d, job):
    """The pid a stop may signal: the job's while it holds its lock and started when it did; None otherwise, an
    unreadable start included (a held lock alone keeps a job alive, but proves no pid)."""
    if not held(d, job):
        return None
    try:
        with open(path_of(d, job, '.pid')) as f:
            pid, start = f.read().split('\t', 1)
        pid = int(pid)
    except (Refused, OSError, ValueError):
        return None
    now = born(pid)
    return pid if pid > 1 and now and now == start.strip() else None


# --- the job itself
def notify(summary, body):
    """How a job ended, when no one looked: the desktop's notifications, or the Mac's own."""
    try:
        if sys.platform == 'darwin':
            subprocess.run(['osascript', '-e', 'on run argv', '-e', 'display notification (item 2 of argv) with title (item 1 of argv)',
                            '-e', 'end run', summary, body], capture_output=True, timeout=10)
        elif os.environ.get('WAYLAND_DISPLAY'):
            subprocess.run(['notify-send', '-a', 'spark-shell', '-c', 'transfer', '--', summary, body], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


def reason(why):
    """A record's why as a person reads it: its format in their language, the values it names filled in."""
    fmt, *values = why.split('\t')
    try:
        return tr(fmt) % tuple(values)
    except (TypeError, ValueError):
        return ' '.join([tr(fmt), *values])


def session_gone():
    name = os.environ.get('WAYLAND_DISPLAY')
    if not name:
        return False
    path = name if os.path.isabs(name) else os.path.join(os.environ.get('XDG_RUNTIME_DIR', ''), name)
    return not os.path.exists(path)


def watch_session(why):
    """The session's end stops the job, as it ends the notifications server: nothing else would at a logout."""
    while True:
        time.sleep(1)
        if session_gone():
            why.append('the session ended')
            os.kill(os.getpid(), signal.SIGTERM)
            return


def run(d, job, kind, args):
    try:
        os.setsid()   # a group of its own, which a stop ends whole, however it was started (the Mac has no setsid command)
    except OSError:
        pass          # it leads one already
    folder_ok(d)
    lock = os.open(os.path.join(d, job + '.lock'), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    # its lock, waited for a moment: every look at a job (its status, the page's row, a stop) takes the lock shared
    # for an instant to see whether it is held. With one try and no wait, a look that landed on this instant made
    # the start fail without a word, and its record read "ended without finishing" once STARTING was over. A second
    # run of the same job holds it for good and is still refused, LOCKING seconds later.
    wait_until = time.monotonic() + LOCKING
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if time.monotonic() >= wait_until:
                raise
            time.sleep(0.02)
    with open(os.path.join(d, '.%s.pid' % job), 'w') as f:
        f.write('%d\t%s\n' % (os.getpid(), born(os.getpid())))
    os.replace(os.path.join(d, '.%s.pid' % job), os.path.join(d, job + '.pid'))
    rec = read(d, job)
    if rec['state'] in FINAL:
        return 0   # stopped before it began
    # where it writes, and the name its leftover there carries: a dead job's partial is found by them
    where, part = (args[1], archive.cut(os.path.basename(args[0]))) if kind == 'extract' else (args[0], archive.cut(args[1]))
    rec.update(where=rec.get('where') or where, part=part)   # the folder its record was made with, else the one it writes to
    write(d, job, rec)
    why = []
    asked = []

    def stopped(_sig, _frame):
        # raised once, its cleanup whole: a second TERM (a logout sends two, a person may press twice) must not cut the
        # engine's removal of what it wrote short. Remembered as well: where Python drops an error, as in the end of a
        # file object no one holds, the job went on to its end, deaf to every later stop (2 of 1600, 2026-12-25)
        first = not asked
        asked.append(True)
        if first:
            raise Stopped()
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, stopped)
    threading.Thread(target=watch_session, args=(why,), daemon=True).start()
    told = [0.0]

    def progress(done, total):
        # a stop whose error was dropped is taken here: at the next piece, and once more before the result is put in place.
        # A keep's last word comes when its works are in place: that one is done, and says so
        if asked and not (kind == 'keep' and done >= total):
            raise Stopped()
        rec.update(done=done, total=total)   # always the last count; written four times a second at most
        now = time.monotonic()
        if now - told[0] >= TELL_EVERY:
            told[0] = now
            write(d, job, rec)
    try:
        queue = os.open(os.path.join(d, 'run.lock'), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        fcntl.flock(queue, fcntl.LOCK_EX)   # one job at a time: a second waits here, stoppable
        rec.update(state='running')
        write(d, job, rec)
        if kind == 'extract':
            out = archive.extract(args[0], args[1], progress)
        elif kind == 'keep':
            out = exhibition_job.keep(args[2], args[1], args[0], args[3:], progress)
        else:
            out = archive.compress(args[0], args[1], args[2:], progress)
        rec.update(state='done', made=out['made'], files=out['files'])
    except Stopped:
        rec.update(state='stopped', why=why[0] if why else '')
        try:
            sweep_partial(d, rec)   # a stop in the instant its work folder was made: no one had its name yet to remove it
        except OSError:
            pass   # a folder that cannot be listed any more: it was stopped all the same, and the record says so
    except archive.Refused as e:
        rec.update(state='failed', why=e.line())
    except Exception as e:   # noqa: BLE001  a job ends in a state, whatever the archive did
        rec.update(state='failed', why='%s\t' + archive.CONTROL.sub('?', str(e)[:300]))
    write(d, job, rec)
    if not looked(d, job) and not why:
        said = {'done': tr('%s is ready'), 'failed': tr('%s did not finish'), 'stopped': tr('%s was stopped')}[rec['state']]
        notify(said.replace('%s', rec['name'], 1), os.path.basename(rec.get('made', '')) or reason(rec.get('why', '')))
    return 0


def looked(d, job):
    try:
        return time.time() - os.stat(os.path.join(d, job + '.seen')).st_mtime < LOOKED
    except OSError:
        return False


# --- what the provider asks
def new(d, kind, name, where=''):
    folder_ok(d)
    while True:
        job = secrets.token_hex(8)
        try:
            fd = os.open(os.path.join(d, job + '.json'), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            break
        except FileExistsError:
            continue
    with os.fdopen(fd, 'w') as f:
        json.dump({'kind': kind, 'name': archive.CONTROL.sub('?', name)[:200], 'state': 'waiting', 'done': 0, 'total': 0,
                   'started': time.time(), 'where': where}, f)
    open(os.path.join(d, job + '.lock'), 'a').close()
    return job


def status(d, job):
    rec = read(d, job)
    seen = os.path.join(d, job + '.seen')
    os.close(os.open(seen, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600))
    os.utime(seen)
    return settled(d, rec)


def settled(d, rec):
    """A record as it stands: one still waiting or running whose job is gone ended without finishing, swept."""
    if rec['state'] in FINAL or held(d, rec['id']):
        return rec
    if not os.path.exists(os.path.join(d, rec['id'] + '.pid')) and time.time() - rec.get('started', 0) < STARTING:
        return rec   # started a moment ago: it takes its lock as it begins
    fresh = read(d, rec['id'])
    if fresh['state'] in FINAL:
        return fresh   # it ended between the two looks
    rec.update(state='ended', why='it ended without finishing')
    write(d, rec['id'], rec)
    sweep_partial(d, rec)
    return rec


def sweep_partial(d, rec):
    """What a dead job wrote: its marked leftover in the folder it wrote to, unlocked now, whatever its age."""
    where = rec.get('where')
    if not where:
        return
    for entry in os.scandir(where) if os.path.isdir(where) else []:
        if entry.name.startswith(archive.MARK + rec['part'] + '.'):
            full = os.path.join(where, entry.name)
            try:
                st = os.lstat(full)
                if st.st_uid == os.geteuid():
                    if stat.S_ISLNK(st.st_mode):
                        os.unlink(full)
                    elif stat.S_ISREG(st.st_mode) or (stat.S_ISDIR(st.st_mode) and archive.shutil.rmtree.avoids_symlink_attacks):
                        archive.removed_unlocked(full, st)
            except OSError:
                pass


def stop(d, job):
    rec = read(d, job)
    if not held(d, job) and rec['state'] == 'waiting' and not os.path.exists(os.path.join(d, job + '.pid')):
        rec.update(state='stopped')   # not begun yet: it reads this as it begins, and ends
        write(d, job, rec)
        time.sleep(0.05)   # one that began between the two looks is stopped as any other
    if held(d, job):
        pid = alive(d, job)
        if not pid:
            raise Refused('could not stop it, try again')   # alive, but its start unread: no pid is signalled
        try:
            os.killpg(pid, signal.SIGTERM)   # its group: the job leads its own session
        except OSError:
            pass
        end = time.monotonic() + STOP_WAIT
        while time.monotonic() < end and held(d, job):
            time.sleep(0.05)
        rec = read(d, job)
    return settled(d, rec)


def claim(d, job):
    """An ended job's record, taken once (#a4-archive-jobs, correction 8): renamed in one step before it is read, so of
    a watch's answer and a folder's read only one shows it; then the job's files are gone."""
    rec = read(d, job)
    if rec['state'] not in FINAL:
        raise Refused('the job is still running')
    told = os.path.join(d, '.%s.told' % job)
    try:
        os.rename(path_of(d, job, '.json'), told)
    except FileNotFoundError:
        raise Refused('no such job') from None
    with open(told) as f:
        rec = json.load(f)
    rec['id'] = job
    for part in (told, os.path.join(d, job + '.lock'), os.path.join(d, job + '.pid'), os.path.join(d, job + '.seen')):
        try:
            os.unlink(part)
        except FileNotFoundError:
            pass
    return rec


def claim_in(d, folder):
    """The record of a job that ended writing to FOLDER, taken once; {} when none waits."""
    for rec in jobs(d):
        if rec['state'] in FINAL and rec.get('where') == folder:
            try:
                return claim(d, rec['id'])
            except Refused:
                continue   # another took it first
    return {}


def jobs(d):
    folder_ok(d)
    out = []
    for name in sorted(os.listdir(d)):
        if name.endswith('.json') and ID.match(name[:-5]):
            try:
                rec = settled(d, read(d, name[:-5]))
                if rec['state'] in FINAL and time.time() - os.stat(os.path.join(d, name)).st_mtime > UNTOLD:
                    for part in ('.json', '.lock', '.pid', '.seen'):   # a day unshown: it goes, unshown
                        try:
                            os.unlink(os.path.join(d, name[:-5] + part))
                        except FileNotFoundError:
                            pass
                    continue
                out.append(rec)
            except (Refused, OSError, ValueError):
                continue
    return sorted(out, key=lambda r: r.get('started', 0))


def end(d):
    for rec in jobs(d):
        if rec['state'] not in FINAL:
            try:
                stop(d, rec['id'])
            except Refused:
                pass   # its start unread: it stops itself as the session goes
    return jobs(d)


def main(argv):
    try:
        if argv[:1] == ['run'] and len(argv) >= 6:
            return run(argv[1], argv[2], argv[3], argv[4:])
        if argv[:1] == ['new'] and len(argv) in (4, 5):
            print(new(*argv[1:]))
            return 0
        if argv[:1] == ['claim-in'] and len(argv) == 3:
            print(json.dumps(claim_in(argv[1], argv[2]), ensure_ascii=False))
            return 0
        acts = {'status': status, 'stop': stop, 'claim': claim}
        if argv[:1] and argv[0] in acts and len(argv) == 3:
            print(json.dumps(acts[argv[0]](argv[1], argv[2]), ensure_ascii=False))
            return 0
        if argv[:1] in (['list'], ['end']) and len(argv) == 2:
            print(json.dumps((jobs if argv[0] == 'list' else end)(argv[1]), ensure_ascii=False))
            return 0
        print(__doc__.split('\n\n')[1], file=sys.stderr)
        return 2
    except Refused as e:
        print(e, file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print('%s' % e, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
