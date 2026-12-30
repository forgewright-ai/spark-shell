# spark-shell

A minimal desktop for Linux, and a terminal setup for Linux, macOS and
Windows under WSL 2. One command sets up either. The desktop has home
(Super+Space) for apps, files, windows, notes, the calendar and the
settings, a bar, minimized windows, a lock screen and a login
screen. The terminal gets the everyday tools, a prompt and a color
theme. With a local AI installed, you can ask for things in words;
everything else works without one.

## This repository has moved

spark-shell now lives at https://github.com/forgewright-ai/sks. This
repository ends at v0.246 and gets no more releases. For a new install,
follow the README there.

`spark-shell update` cannot make this move: it says v0.246 is the
newest. Move an install in `~/.spark-shell` by hand, once. These steps
worked on a Linux desktop at v0.246. If yours is older, run
`spark-shell update` first.

1. Download the new repository beside the old one:

       git clone --filter=blob:none --no-checkout \
           -c http.followRedirects=false \
           -c http.https://github.com/forgewright-ai/sks.followRedirects=false \
           https://github.com/forgewright-ai/sks ~/.spark-shell-new

2. Check its signature with the key you already have. Stop unless it
   says `Good "git" signature for spark-shell-release`:

       cd ~/.spark-shell-new && git -c gpg.format=ssh \
           -c gpg.ssh.allowedSignersFile="$HOME/.spark-shell/allowed-signers" \
           verify-tag v0.248 && git checkout -q --detach v0.248

3. Swap the folders and preview the changes. This changes no settings:

       cd ~ && mv ~/.spark-shell ~/.spark-shell-v0.246 &&
           mv ~/.spark-shell-new ~/.spark-shell &&
           spark-shell on terminal --dry-run

4. Apply them. It keeps the parts you already set up, the desktop
   included, and may ask for your sudo password:

       spark-shell on terminal --yes

5. Move to the newest release. Later updates work the same way:

       spark-shell update

The new releases leave out 23 of the old themes. If yours is one of
them, the preview says `no palette named` and its name, and your colors
stay until you pick another: `spark-shell theme list` shows them.

To go back after step 3 or 4, run these lines. We have not tried this
on a real machine.

    mv ~/.spark-shell ~/.spark-shell-failed &&
        mv ~/.spark-shell-v0.246 ~/.spark-shell &&
        spark-shell on terminal --yes

Keep `~/.spark-shell-v0.246` until you are happy with the new release.

## Before you install

spark-shell changes your machine. `spark-shell on` shows what it can
set up as numbered rows, each kept or dropped: the terminal, the
desktop, the login screen, quiet boot and voice input. A number and
Enter changes a row. On a new machine, `spark-shell on` answered
Enter and y sets up the desktop, the login screen and quiet boot, and
so does `spark-shell on --yes`. `spark-shell on terminal` sets up the
terminal and no part your config does not already hold. Before the
rows, a clean clone moves to the newest signed release.

`spark-shell on` replaces your shell
files and the settings of the tools it sets up (yours are saved as
`.bak` files), installs packages (sudo) and sets the console colors,
also at boot. On a Mac it sets a terminal profile instead.
`spark-shell on desktop` makes a login on tty1 start the desktop.
`spark-shell on login` puts a login screen on tty1 from the next boot.
`spark-shell quiet boot on` changes how the machine boots: GRUB's two
lines, "loading operating system" in the system's language, for two
seconds at the top left, then black until the login screen. It holds
no name of the system or the machine. Press Esc on the black to see
the messages; updates at startup show their own progress. A disk check
can keep the screen black for minutes; leave the computer on. A computer
with an encrypted disk or a serial console keeps the plain quiet boot.

Each of these says what it will change and asks first. `--dry-run`
shows every change and changes nothing. `spark-shell off` undoes it
all; the packages stay installed. On Arch, installing the missing
packages upgrades the whole system in the same transaction, and it
asks first.

## Install

The lines below need git. Where it is missing, install it as root:
`apt install git` (Debian, Ubuntu), `dnf install git` (Fedora),
`zypper install git` (openSUSE), `pacman -S git` (Arch) or
`xbps-install git` (Void). On a Mac, git comes with the developer
tools: `xcode-select --install`.

    git clone https://github.com/forgewright-ai/spark-shell ~/.spark-shell
    cd ~/.spark-shell
    git checkout -q "$(git describe --abbrev=0)"
    ./spark-shell on

The third line takes the clone from main to its newest release.

To update, run `spark-shell update`: the clone moves forward to the
newest release signed by a key in its `allowed-signers`, never to a
commit nobody signed, and `on` runs again from it. A release that does
not hold the commit the clone is at moves nothing. Nor does a tag whose
release is not published yet: run it again a few minutes later. Two
kinds of key sign: the release key any release, and a patch key, on a
machine that tags fixes by the rule in `test/tag.sh`, a patch (vX.Y.Z)
alone. The clone checks by its own copy of that rule's list,
`test/lane.sh`, that the patch changes nothing the list guards.

To go back to an earlier release, check its tag's signature, check it
out and run `on` from it, with the release's number in place of X.Y:

    cd ~/.spark-shell
    git -c gpg.format=ssh -c gpg.ssh.allowedSignersFile=allowed-signers \
        verify-tag vX.Y
    git checkout -q --detach vX.Y
    ./spark-shell on

Stop if the second command does not say the signature is good: `update`
moves only to a release it has checked this way, and a tag it passed
over is in the clone all the same. An earlier release lacks the fixes
made since it (CHANGELOG.md). `git tag --sort=-v:refname` lists the
releases, newest first. Your settings stay as they are: one the
earlier release does not know is left alone and counts again after the
next update. `spark-shell update` moves forward again.

## Where it runs

| system                   | terminal | desktop              | login screen    |
| ------------------------ | -------- | -------------------- | --------------- |
| Debian 13                | yes      | yes                  | yes             |
| Ubuntu 24.04 or newer    | yes      | yes, proven headless | yes, not proven |
| Arch                     | yes      | yes                  | yes             |
| Void (glibc)             | yes      | yes                  | yes             |
| Fedora                   | yes      | yes, proven headless | yes, not proven |
| openSUSE Tumbleweed      | yes      | yes, proven headless | yes, not proven |
| macOS                    | yes      | no, its own          | no, its own     |
| Windows, Ubuntu on WSL 2 | yes      | no                   | no              |

"Proven headless" means CI ran the desktop in a container of that
family and no more: a screen, a keyboard and sound are a machine's
proof. The desktop's own programs are built for x86_64 alone today.

### A very new Intel laptop on Debian stable

A stable release keeps the kernel, Mesa and the firmware it came out
with. On a laptop whose chip is newer, the desktop can end on a blank
screen and the sound can have no card. Install newer ones, which Debian
builds for its stable release too, before `spark-shell on`. On Debian 13,
as root:

    cat > /etc/apt/sources.list.d/backports.list <<'END'
    deb http://deb.debian.org/debian trixie-backports main non-free-firmware
    END
    apt update
    apt install -t trixie-backports linux-image-amd64 libgl1-mesa-dri \
        libegl-mesa0 libgbm1 mesa-vulkan-drivers \
        firmware-intel-graphics firmware-sof-signed
    reboot

Then set up the parts one at a time: `spark-shell on desktop`, and once
the desktop opens at a login on tty1, `spark-shell on login` and
`spark-shell quiet boot on`. Both hold back where they find no working
graphics driver, and `spark-shell check` says so. Neither sees every
fault: a card can take a driver and still show nothing.

No sound card after that: `spark-shell check` says when the chip is
there and its firmware is the likely cause. Where Debian has none new
enough yet, Intel publishes the files in the releases of
github.com/thesofproject/sof-bin: the folders `sof-ipc4` and
`sof-ipc4-tplg` go into `/lib/firmware/intel`, then restart.
spark-shell never fetches or installs firmware itself.

If the screen stays blank, Ctrl+Alt+F2 opens the console login on tty2.
Log in there and go back to a machine that starts in text:

    spark-shell off login
    spark-shell quiet boot off
    sudo reboot

Where no console opens, press Esc in the first two seconds of the boot
for GRUB's menu and take the recovery entry under Advanced options, or
start a rescue system. Then by hand, as root inside the installed one:

    rm /etc/default/grub.d/zz-spark-shell-quiet*.cfg
    rm /etc/grub.d/99_spark_shell_quiet
    sed -i '/^Theme=spark-shell-quiet$/d' /etc/plymouth/plymouthd.conf
    update-alternatives --remove default.plymouth \
        /usr/share/plymouth/themes/spark-shell-quiet/spark-shell-quiet.plymouth
    update-initramfs -u -k all
    update-grub
    systemctl disable greetd
    systemctl enable getty@tty1

If the start stops, press e at the boot menu, add `plymouth.enable=0`
to the line that starts with `linux`, then press Ctrl+X to start.
Where the menu is hidden, press Esc as soon as the first line shows.
On Debian and Ubuntu, at the `(initramfs)` prompt, `echo "$REASON"`
says why the start stopped. `spark-shell quiet boot off` leaves the
plymouth packages installed.

## Commands

`spark-shell -h` lists every command. `spark-shell status` says what is
set up, and `spark-shell check` tests it.

`spark-shell want "WORDS"` asks spark for a plan. An unresolved output
device, microphone, app or window gets a choice from the current list. A model's
guess does not settle a name shared by several current targets. If any
proposed step fails a check, the whole plan is held. In home, a proposal
waits for Enter; `want --json` returns it without running it. A failure
while running stops the remaining steps; earlier changes are not undone.

The CLI keeps a plan's validated JSON arguments through execution. Note
append preserves spaces, tabs and line breaks; note rename keeps the title
as supplied. Optional desktop context gives way to the request when they
approach the planner's input limit. Output schemas stay in MCP discovery
and are omitted from the CLI's planning input.

## Desktop operations

Audio operations live in `src/sound.sh`, display operations in
`src/screen.sh` and `src/trial.sh`, and network profile transactions in
`lib/network.py`. The CLI, MCP providers, native controls and audio keys
call these operations. They resolve a native target, check it again before
writing, and read the result back. They need no LLM. The compositor adapter
and native audio and network managers remain responsible for the platform.

Audio and display changes keep private operation receipts under
`$XDG_STATE_HOME/spark-shell/operations`; network changes use the existing
network receipt store at `$XDG_STATE_HOME/spark-shell/network`. An intent
is recorded before mutation. A completed receipt is written only after
readback. Undo compares the state with the
receipt before changing it and verifies the result. An external volume
change prevents volume undo; a later mute change is preserved. Display
undo conservatively refuses any later display or configuration change.
An interrupted or timed-out operation may have changed state: inspect it
before retrying. A failed undo remains available in the CLI journal.

Screens sit edge to edge: one turned off, unplugged or resized leaves no
gap, and one that comes back takes its place again. If every screen
is off at startup or after you unplug one, login and the desktop turn
one back on. They try the built-in screen first and leave your saved
choices alone. Each screen has its own brightness, through its
backlight or DDC/CI (ddcutil). A screen can
show another's picture through wl-mirror. Resolution, refresh rate,
variable refresh rate and HDR are set apart, the last two only where the
screen has them. `spark-shell desktop screen` lists them. A touchscreen
or pen goes on one screen and turns with it; left automatic, a built-in
one stays on the built-in screen and any other spans them all.
`spark-shell desktop touch` lists them.

The sound page lists every output device and microphone a sound card
offers, each named by its device and port: a screen's speakers over HDMI
or DisplayPort, headphones, a laptop's mic. A card plays through one
profile at a time, so picking a port of another profile switches the
card, and undo switches it back. The volume is on the page too.

Files reads an archive as a folder: what it holds by kind, the newest
and the largest. Enter extracts it beside it and Alt+F5 compresses to a
zip; undo moves what was made to the trash. An archive that writes
outside its folder, has a password or is a zip bomb is refused. 7z and
rar need bsdtar.

Storage connects network drives through gvfs, as GNOME Files does: an
SMB share or an NFS export, by its address. The password goes to the
keyring, never to a file. A saved share can connect at each login.
An encrypted USB drive unlocks with its passphrase, typed by a person
and passed only to UDisks, then mounts; lock and eject lock it again.
The disks inside are shown, to look at only. `spark-shell desktop
storage` lists them.

**settings > power** warns at 15% and 5%, and near empty shuts down
after a minute you can cancel.

Printing works through CUPS. It adds a printer CUPS finds on the
network or one typed by its address: IPP Everywhere first, needing no
driver, else an installed driver for its model. No printer is shared.
Each printer has a page for a test page, printing on or off, its jobs,
and paper, source, two-sided, color and quality, kept for your account
alone. Adding and removing printers is for CUPS's administrators, the
lpadmin group on most systems. `spark-shell panel printers` lists them.

Scanning works through SANE: a document in gray to a PDF in
documents/scans, a photo in color to a JPEG or a PNG in pictures/scans.
A document takes every sheet in the feeder, else the page on the glass;
add a page puts more in the same PDF until it is saved. A network
scanner is found through sane-airscan, as GNOME's Document Scanner does,
and a person allows each scan a model asks for. Network discovery is
off on a new install. Turn it on from printing or network, or add a
printer or scanner by its address without it.
`spark-shell panel scanners` lists them.

Providers use MCP 2025-06-18 over stdio. Initialize, then send
`notifications/initialized` before discovery or calls. Subscriptions are
owned by their URI and released on unsubscribe or disconnect. Calls have
a deadline covering native preflight, execution and readback; progress
does not extend it. Cancellation stops the remaining
work, sends no result for the cancelled request, and does not claim to
reverse changes already made. A failure or unconfirmed result stops a
CLI or native plan.
With the Python runtime, a private transient ticker replaces repeated sleep
processes while a provider waits; completion and shutdown reap it. A failed
ticker stops the worker with an unconfirmed result. The portable runtime
retains its polling fallback.
Request IDs are unique within a session. Numeric IDs must be integers in
the exact range supported by the JSON engine, from -(2^53-1) to 2^53-1.
Input is queued in order with a 2 MiB budget (at least 4 KiB per
message). The Python reader keeps requests in memory; the recovery reader
uses private temporary files and refuses credential arguments. A full
queue closes the session. Both readers continue receiving
cancellation while another request waits to execute; no extra process
is needed.

Protected operations require a grant from the native interaction path at
the execution boundary. `clientInfo`, a tool annotation, an MCP argument
or a model's confirmation cannot grant authority. The native host passes
a private Unix socket on descriptor 9. Each grant binds one request ID,
tool and complete typed arguments, is consumed once, and is kept outside
MCP. Mutation workers close that descriptor before running native commands.
Display Keep and Back grants also bind the exact trial token. A pending
trial must be answered explicitly before another display change; an
ordinary mutation cannot implicitly keep it. Failed recovery stays available
after reconnecting. Timer expiry alone does not confirm recovery; conflicting
external changes are preserved and recorded as unconfirmed.
Credential fields are omitted from model discovery; native credentials
travel through pipes, not command arguments or operation receipts. Native
OS permissions still apply: a grant cannot confer root privileges.

An undo journal is data, not authorization. Its whole list is validated
before execution, and protected or credential-bearing entries are refused.
Client file roots cannot expose hidden folders, internal state or the host
programs. These boundaries also apply when a client names those paths as
roots rather than as files under its home.
Recursive copy, move, rename and replacement also refuse ancestors of
protected trees; browsing their public siblings remains available.

This boundary assumes the model can request MCP operations but cannot run
arbitrary code as the desktop user. A hostile same-user process can read
or replace that user's programs and files, or create its own host and
socket. Unix permissions alone do not isolate such processes. Native
managers also do not offer a transaction shared with every external editor;
readback and compare-before-write detect conflicting edits but cannot
eliminate every race with an unrelated process.

On Linux, VPN is on Settings, Network, and the firewall is a row there that
opens its own page. In a terminal,
`spark-shell panel vpn` and `spark-shell panel firewall` open those same
native forms; `spark-shell dialog vpn` and `spark-shell dialog firewall`
also open them directly. These workflows need no model. VPN profiles use
NetworkManager's WireGuard and OpenVPN backends. Private credentials and
imported profiles stay in the human interface, with a separate review
before saving or connecting.

`spark-shell firewall status` inspects the native state; `spark-shell firewall
--help` lists its exact authorized commands. Changes affect Spark's managed
nftables policy and preserve other native policies. A trial restores the
previous policy unless the person explicitly keeps it after checking
connectivity. Installing the backend does not enable the firewall.

Opening Firewall starts one native status authorization, valid for at most
five minutes. Leaving the view closes it. If it ends or expires, close and
reopen Firewall to refresh. Background discovery never asks for firewall
authentication; changes require their own authorization.

The release checks remain `test/gate.sh` and `test/prove.sh`. For manual
measurements, `python3 test/provider_measure.py PATH/TO/spark-shell`
reports startup, discovery and idle process costs. Use the same script
for both revisions on an idle machine. `test/planner_measure.py` compares
synthetic proposals through a local model without executing them.
`python3 test/audio_native_proof.py` checks real PipeWire operations in a
private runtime on Linux with WirePlumber 0.5; hardware discovery is off.
Its optional `--spark PATH` executes and undoes a compound request using
the configured local model. History and memory are disabled for the proof.
`python3 test/network_native_proof.py` checks NetworkManager in a private
network namespace with a dummy interface. It requires bwrap and accepts
`--native-root PATH` for extracted native packages, without installing them.
The full proof runner runs these checks when their dependencies are present.
`test/desktop_measure.py` measures an isolated headless desktop with explicit
component binaries: installation with dependencies already present, sampled
CPU, RSS, process counts and section request latency. It uses the existing
desktop proof's namespace fence and does not change the running desktop.

## Your apps

foot and mpv are spark-shell's own apps, in your theme's colors.
spark-shell installs no browser, mail app or editor. Home opens a file,
a note, a link or a web page with your system's default app
(`xdg-open`; `open` on macOS). Where none opens that kind of file, one
line says so. Home's apps show every app your machine has.

Releases v0.224 to v0.235.2 installed Firefox and Thunderbird and
styled them. `spark-shell on` and `spark-shell off` now take that
styling back where it is as spark-shell left it, and leave the apps,
your profiles and your changes. `spark-shell notes` at a terminal
opens a note in `$EDITOR`, else your text app, nano or vi.

## Passwords and accounts

Saved passwords live in the standard keyring (gnome-keyring's Secret
Service), opened by the login password when you log in and closed with
the lock, whose own PAM service opens it again. Passwords, in
**settings > accounts**, saves, generates, copies, renames, changes and
removes entries; a copied password leaves the clipboard after 30
seconds, and no clipboard history keeps it. A model learns whether the
keyring is locked and nothing else: no entry's name reaches it.

Clipboard history is off until you turn it on in **settings > home dialog** or
with `spark-shell home clipboard on`. It keeps the last 50 texts you
copied in `$XDG_STATE_HOME/spark-shell/clipboard`, mode 600, as plain
text, until you remove them. A password manager's copy is never kept,
nor one over 64 KB; any other copy is, a password copied from a browser
or a token from a terminal too.
Super+Shift+V opens it: type to filter, Enter copies an entry back,
Delete removes one, and **clear history** empties it; undo puts them
back while the dialog is open. No model sees it. Turning it off, and
`spark-shell off desktop`, delete it.

**settings > accounts** lists the users of the computer, each with its
role: administrator (the distribution's admin group, sudo or wheel) or
standard. An administrator adds, promotes, demotes, disables, enables,
resets and removes accounts and manages the groups made here through
one root helper with fixed operations
(`/usr/local/lib/spark-shell/accounts`), allowed by sudo to administrators
alone and asked the administrator's password for each change where sudo
asks one. The last administrator, the caller, a signed-in account and the
system's accounts and groups stay as they are. A new account starts with
spark-shell at the release the administrator's install holds, and its
desktop is set up once its password is set. `AI_ACCESS` in the config
sets how far the AI acts for an account: `off`, `read`, or `act`, where
each step waits for the person. Passwords and accounts are never a
model's, whatever it says.

The lock is spark-shell's own, on the compositor's session lock, once
`spark-shell on desktop` wrote its PAM service
(`/etc/pam.d/spark-shell-lock`, which includes the system's own stack);
swaylock locks where it did not. The login screen asks every question an
account's PAM stack has after the password. A touchscreen types a
password on a keypad drawn by the login screen, the lock and the dialog;
in the dialog, a tap on any line brings it, for a request or an answer.
Super+k, the bar's keyboard button and the keyboard page show or hide the
on-screen keyboard. It starts at the foot of the screen. Tap **float**
to lift it, **redock** to return it to the foot or **hide** to put it
away. Drag the grip or the floating keyboard's header to move it. Hold
near an edge to see where it will snap. Turn **header** off under
**on-screen keyboard** in **settings > input** to use the grip alone.
It remembers the last place that fits until you log out.
Login and unlock use the same keys in a fixed panel. A PIN prompt
starts with a number pad. Both screens handle input locally.

The keyboard takes up to 33% of the screen's height. It has a 65% layout
across and a 60% layout upright. Tap fn, then a key from 1 through = for
f1 through f12. The arrows, home, end, page up and down, delete and the
backtick stay on fn too. Hold a letter, backspace or an arrow to repeat.
Login draws the same keys in its own window and keeps a number pad for a
pin. It takes your answer there and never uses the desktop's keyboard.

## Keys

`spark-shell desktop keys` lists the desktop's keys as bound, and home's
help lists them by subject. The bindings are named actions in
`~/.config/spark-shell/desktop-keys.json` and, for home,
`~/.config/spark-shell/home-keys.json`. A key you give an action in
desktop-keys.json wins over a default on the same key, which is then
unbound. The defaults:

    Super+Return opens a terminal window.
    Super+Space opens home; held, it listens and types what you say.
    Super+period held listens too, with your prefix and suffix around the words.
    Super+Alt+Space switches focus between floating and tiled windows.
    Super+q closes the window.
    Super+Shift+c reloads the desktop after spark-shell on.
    Super+Shift+e leaves the desktop.
    Super+arrow moves the focus to the window in sight, and Super+h/j/k/l too.
    Super+Tab goes back to the window before, and again to the one before that.
    Super+Ctrl+arrow places the window at a half, a quarter, then minimizes it.
    Super+Ctrl+arrow twice quickly sends the window to the next screen.
    Super+m minimizes the window; Super+minus puts the keys on
      minimized windows.
    Among minimized windows, Shift+arrow moves an icon; p or a right
      click pins its app.
    Super+Shift+f fills the screen below the bar, or puts the window back.
    Super+Shift+space floats the window, or tiles it again.
    Super+Shift+arrow moves the window a place over, then to the next screen.
    Super+Shift+h/j/k/l move the window in the tiling too.
    A title's buttons close, minimize and fill; at its right end, float or tile.
    The mic on a title bar listens until clicked again.
    Super+f makes a window full screen, over the bar.
    Super+r resizes the window, until Enter.
    The mouse resizes too: drag the strip between two windows.
    Super+right-drag resizes a window by its corner, Super+left-drag moves it.
    Super+w makes tabs, Super+Shift+s a stack, Super+e side by side again.
    Super+b puts the next window beside this one, and Super+v below it.
    Super+1..0 go to workspaces 1 to 10; with Shift the window goes there.
    Super+PageUp/PageDown go to the previous or next workspace.
    Super+Shift+PageUp/PageDown take the window there too.
    Super+Escape locks the screen; it locks by itself after idle minutes.
    Super+n puts the keys on the notifications: arrows move, Delete dismisses.
    Super+Shift+v opens the clipboard's history: Enter copies, Delete removes.
    Print captures the screen, Shift+Print an area, Super+Print the window.
    Super+Ctrl+space goes to the next keyboard layout, kept across a restart.
    Super+k shows or hides the on-screen keyboard; Super+Up moves the focus up.
    The volume and mute keys set the volume, and the microphone mute key
    mutes the microphone.
    The media keys play, pause, skip and stop what plays.
    The brightness keys set the brightness of the screen in focus.
    Super+equal puts the keyboard on the bar: arrows move and set, Enter acts.
    Drag a dotted grip to move a group or module. Escape cancels the move.
    Ctrl+Left moves earlier and Ctrl+Right later, including on a side bar.
    On a side bar Up and Down navigate. Left and Right adjust a level.
    Choose the place in settings > bar or with spark-shell bar top, bottom,
    left or right. On a side the system tray stays at the last horizontal edge.

## Config

The settings live in `~/.config/spark-shell/config`. `config.example`
lists every key with its default, and the commands write them.

## Language

Open **settings > time & language** to choose English, Spanish, Brazilian
Portuguese or the system's language. Spark-shell reads `SPARK_LANG`, then
`LANG_UI` in the config, then the first of `LC_ALL`, `LC_MESSAGES`,
`LANGUAGE` and `LANG` that names a language it has. A locale's region comes
first: `pt_BR.UTF-8` reads Brazilian Portuguese, `es_MX.UTF-8` reads Spanish.
No system locale is needed. A choice takes effect at once: home, the bar and
every open page switch without a reopen.

Every on-screen word goes through the catalog. Numbers use the language's
decimal comma or point, dates and clocks use its names, and a typed yes can
be "si" or "sim". Each language is one gettext file, `lang/es.po` or
`lang/pt_BR.po`, with English as the key. To add one, copy `lang/es.po`,
translate it and run `python3 -I test/lang_test.py`.
`test/lang_leaks.py --lang=CODE` lists any English left on a page in that
language.

## Theme settings

In **Home > settings**, choose **theme** under **appearance**. **The gallery**
has 39 bundled works (34 in five permanent sections and five in Cinematic
Worlds), followed by your own. Moving through the list only highlights a
work. Press F3 to preview it and Esc to return to the same position.
Enter opens details. **Apply theme** changes your desktop only.

**Login screen** sets the login screen's look for everyone on a managed
machine. **None** uses the built-in ground. **Colors** uses one of the
approved palettes on a solid ground, picked with the same colors list
as your theme. **Theme's own** puts the theme you wear on the login
screen in one step: its picture, up to 3840 by 2160, or its colors when
it has none. It stays until an administrator picks the row again. Only
an administrator can change it. Select a row, preview with F3 if wanted,
then choose **apply**. The terminal runs sudo once. Esc before Apply
makes no change.

Lock and idle are each person's own: they wear your theme, its picture
where it has one, else a plain ground in its colors. Changing your theme
changes them at once and never the login screen.

Upgrade a managed login screen with `spark-shell on login` at a
terminal. An existing valid machine snapshot stays in use. Older
installations copied a desktop without a separate machine choice, so
they start with **none**. A damaged snapshot falls back to the built-in
ground. An older version does not understand snapshots and can reinstall
its desktop-derived login files. Keep the newer managed login installed
to retain isolation.

The other 23 works stay local until all four exhibitions are signed and
verified online and existing selections, personal themes and Back history
can be retained offline. Finish Line remains personal.

Each work identifies its source palette. Press F4 on a work to inspect the
**Terminal palette**; select a color to copy its hex value, or choose
**Export palette** to save its colors in the downloads folder.
The same palette is available from the command line:

```sh
spark-shell theme export amber-drizzle kitty > amber-drizzle.conf
```

Formats are `env` (all 20 colors), `foot`, `kitty`, `ghostty`, and
`alacritty`. With no format, the command prints `env`.

The sections are listed in `gallery/core/curation.json` and the theme
names in `gallery/core/themes.tsv`. Both ship with spark-shell and work
offline. Every theme keeps its name, settings and command. Wallpaper and
motion, fonts and icons, and interface settings can also be changed on
their own.

`spark-shell theme variant dark|light` switches a theme that has both.
Every theme is three pictures: one for a portrait screen and two
landscapes, so a portrait screen beside two others shows three different
pictures. `spark-shell theme screens` says what each screen shows.

Saved themes have their own entry. Personal themes take precedence when
names match; they live in `$XDG_CONFIG_HOME/spark-shell/themes/` (default
`~/.config/spark-shell/themes/`). To add a collection of your own, put its
theme names, one per line, in the adjacent `galleries/` directory, for
example `studio.list`.

**Your themes** lists the themes you made or installed and the ways to
make one: from the theme in use, a picture or a theme file. A theme's
own page has rename, duplicate and remove. **Colors** changes
the 20 colors of the theme in use and names its other variant. Enter on
a color opens a picker: a strip of swatches each for its hue, its shade
and its strength, the theme's other colors, and the prompt for a value
typed (`#rrggbb` or a color's name). The theme page holds the wallpaper,
wallpaper motion, the screen saver, the clock over the art and the login
screen. **Interface** holds the pointer and home motion, with a theme's
own opening and closing. A bundled theme changes as a look of its own
until you save it.

The Gallery shows exhibitions online. In Home, the gallery's exhibitions
online shows the one that is open: each work's picture and size, and what
keeps it. Home asks you once before it reads them from github.com, and
`spark-shell theme online off` makes it ask again. In the terminal,
`spark-shell theme exhibition` shows it, `spark-shell theme keep NAME` keeps
it, or one of its works, and `spark-shell theme let go NAME` takes it off your
computer again. Your look does not change, what you keep works with no
network, and a work in use stays. An exhibition is taken only when the release
key signed it, and every file is checked against the sha256 that release
names.

To share a theme, `spark-shell theme export NAME spark-theme` writes
`NAME.spark-theme` to the downloads folder: its colors, look and still
pictures. The pointer and text size stay yours. Every picture loses its
metadata: the place, camera, date, color profile, comments and small
preview. A photo that only its metadata turns upright is refused, as is a
file that cannot be cleaned.

A shared theme holds still pictures. An animated wallpaper or a dialog
animation of your own stays on your machine, its still goes, and the
answer says so. The moving pictures spark-shell ships can travel: each is
named with its sha256 in `gallery/core/ours.tsv`. One of an exhibition you
kept can go to a computer that keeps it too.

`spark-shell theme install FILE` reads one as data, checks it as the
gallery's themes are, and saves it in your themes; `spark-shell theme
NAME` uses it. Only a person installs a theme file. A picture is a PNG,
or a JPG of 64 scans at most. `spark-shell theme check FILE`
judges a theme file the same way and changes nothing.

To offer a theme of yours to everyone, choose "publish" on
its page, or `spark-shell theme publish NAME`. It says first what that
means: the theme becomes public, your GitHub name is shown as its author,
you state it is your own work, you give it to the public domain (CC0
1.0), and it appears in the Gallery after a check and a review. Then it
writes the theme file to the downloads folder, with moving pictures of
your own left out, and opens the
[Gallery's](https://github.com/forgewright-ai/spark-shell-gallery) page
in your browser, where you add the file yourself. spark-shell sends
nothing.

## Contributing

The dialog, bar and winpad share the Rust library in `component/theme`.
It defines native palette colors, terminal slots and icon sets.
The shell reads the palette files in `gallery/theme`, manages saved looks
and applies them through `spark-shell theme`. From `component/theme`,
`cargo test --locked` compares every shipped palette with the shell.

    git config core.hooksPath .githooks
    sh test/gate.sh

`sh test/gate.sh` runs every check CI runs, on this machine; the
pre-push hook runs `sh test/gate.sh --quick`. `sh test/prove.sh` adds
the suite as CI's containers run it and the desktop's proofs, each in
a home of its own with sudo refused. `sh test/lane.sh` names the jobs
CI runs for a change. The suite,
`sh test/shell_test.sh`, runs in a throwaway HOME and never touches
yours. Report a problem at
https://github.com/forgewright-ai/spark-shell/issues.

### Voice

Every word a person reads follows this rule. English is plain ASCII.
Spanish and Portuguese use their own letters and accents.

1. One fact a line, present tense. Software is not a person.
2. Lowercase. A question, a name and a key take a capital. Labels and
   values stay lowercase, key names, bluetooth and wi-fi included; a key
   drawn as a key and a shortcut to press keep the key's spelling.
3. No final period outside docs.
4. No semicolons.
5. Cause, then " -- fix" if you can act. Cuts drop the fix, never the
   cause. In home the fix is a key or row, not a command.
6. Unknown word: the usage line. Known word: its values, from one table.
7. Fit the budget. Drop whole words, never abbreviate.
8. What happened, not how. Keep any doubt.
9. Never turn unknown into yes or no.
10. One term per concept. Bans bind new text, not literals.
11. A terminal command comes last, in full: "-- run spark-shell check".
12. Press keys, select items, type text, turn on or off.
13. Digits. Counts by msgid_plural with %d, never "(s)".
14. Loss, sudo and administrator prompts keep the whole consequence.
15. Never translate an argument or use it as a format. Code never
    branches on words.
16. Cover the hint. If nothing is lost, delete it.
17. Check the claim against the code.

Spanish says tu, Portuguese says voce. Screen readers and AI tools
follow the same rule.

Budgets in characters (provisional): status row or hint 53, key bar
sentence 27, row name 18, row value 22, key bar word 7, card title 22,
card body 50, terminal line 56, help description 40.

Never say: please, sorry, successfully, simply, just, easily, our, we,
its own, of yours, so that, wear, the look, lit, hand back, let go,
sign-in, launch. Nor a success in view, progress or the typed command.

Glossary: login screen, log in, log out, lock screen, idle screen,
screen saver, home (not dialog or panel), settings, apps, folder,
delete, remove, move to trash, forget, open (not launch), close,
update, computer, system (the OS), device (hardware), you, users
(accounts), select, press, turn on or off, selected (not lit),
minimized windows (not pad).

`python3 -I test/voice_check.py` checks rules 2 to 7, 10 and 13 and
the letters. `test/voice.known` lists the messages that break them
today; a new or changed message passes, and the list only shrinks.
`test/voice.allow` holds the names and keys that take a capital,
`test/voice.never` every form of each word never said, checked in
this README, the help and what template/ prints too.

## License

MIT, see `LICENSE`. `CREDITS.md` names the software spark-shell uses
and its licenses.
