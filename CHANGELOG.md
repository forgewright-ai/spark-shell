# Changelog

## vnext

- Changing the workspace count waits for the bar to restart. If the bar
  cannot restart, the count stays saved and the command says what failed.
  If another change takes its place, the command shows the newer count.

## v0.246

- Files and Notes show messages and receipts in your language. If every
  file is skipped or refused, the batch no longer reports success.
- In Files, Ctrl+Z after a copy or move with Replace or Replace All
  brings back the files that were there.
- New notes use the chosen Markdown app or a text editor. Without an
  editor, no empty file stays behind. On a console or over SSH without
  a desktop, F7 leaves no note and says opening a file needs the desktop.
  The empty folder shows F7, and renaming a note keeps .md.

## v0.245

- Files uses more of the available width for names and shows the
  selected name in full. The Enter key shows what it does on each row.

## v0.244

- With network discovery off, you can add a printer found by its raw
  port without a driver if it answers over IPP. If it needs a driver,
  its row says so before you try to add it.
- On Arch, the boot screen can be set up, repaired and removed when
  only root can read `/boot`. If setup fails, run `spark-shell quiet boot on` again.
- The app menu shows its built-in categories in your language. You can
  search for them in English or in your language.
- In home, typing a name with or without accents finds it either way.

## v0.243.2

- `spark-shell on` in a second account keeps the boot screen, and
  `spark-shell off` keeps the console colors another account set at boot.
- An update keeps your shell startup file and repairs the desktop
  programs. From an older release, run `spark-shell update` again
  if home still reports an old program.

## v0.243.1

- An update keeps home working without sudo. Run `spark-shell update`
  again to repair missing or outdated programs.
- Home opens a text file in a terminal when its editor needs one.

## v0.243

- Known problem: an update at a terminal in an account without sudo
  stops halfway. The old programs stay, and home may not open. To
  finish the update, run `spark-shell on terminal --yes < /dev/null`
  in that account.
- `spark-shell on` prints less. `on desktop`, `on login` and
  `on terminal` show the same screen of parts as a plain `on` before
  they ask, in place of their lists of packages and changes. A run no
  longer prints a row for each step that worked, and `spark-shell
  check` no longer prints the checks that do not apply. Downloads,
  failures and what is left to do still show. Add `-v` to see every
  row and the old lists.
- `spark-shell on` ends with a short list of the files it wrote as
  root, the groups it added an account to, the services it turned on
  or off and a login screen it removed, also when it stops halfway. A
  dry run lists none and still shows every change.
- `spark-shell on login --dry-run` now names every change after the
  login screen's files too: the PAM lines, the login screen's own
  folder, the tty1 switch and the default target.
- `spark-shell on --dry-run` now names the polkit rule that lets you
  read the firewall's status, when the run would write it. When
  nftables, pkexec, polkit, bluez or PipeWire is not installed yet, it
  names the step that waits for it, in place of a todo or skip row.
- Settings, theme: wallpaper, wallpaper motion, screensaver, the clock
  over the art and the login screen are rows of the theme page. The
  wallpaper, screensaver and login screen pages are gone. Each screen
  and the animated wallpapers are on the wallpaper list, after this
  theme. A screen that cannot take a picture is shown as a fact.
- The portrait animated wallpaper can be set when home is not in
  English.
- The login screen is one list: none, the theme's own, then the
  approved palettes. A standard account sees which one is in use.
- Theme pages show no lines that explain a row, such as "the theme
  gives 5%".
- Theme, colors: palette and the light or dark variant are picks, one
  under the other, each with its value. The colors have their names in
  your language.
- The gallery shows a dot on the theme in use and says its medium,
  its variant and in use.
- A theme's page: apply theme is gone for the theme in use. Terminal
  palette says where its colors come from when they are not the
  theme's own. Wallpaper opens its pictures for a landscape screen, a
  portrait screen and two or three screens. Transparency is under
  includes.
- Your themes: a theme opens its page, which has rename, duplicate and
  remove. Terminal default colors is the last row.
- Publish has one step, export and open the gallery.
- F3 is view on every theme page. F4 no longer opens the palette.
- The wallpaper motion switch is dimmed when this computer cannot play
  a moving wallpaper.
- Fonts and icons: choosing the font or icon set the theme already
  gives now keeps it as yours.
- The gallery opens on the theme in use, and your themes on the first
  theme of yours.
- Display: main screen is a pick under the picture of the screens, and
  the page opens on it. A screen's row shows its whole name and its
  resolution. With one screen, its settings are on the page itself.
  One backlight is one row, brightness. Lock screen is now screen
  lock.
- A screen's page: make it the main screen is gone. Where the other
  screen stands and mirror are under that screen's name, as this
  screen and mirror. In use is now use this screen, the last row. One
  refresh rate is a fact.
- Workspaces: a window's row puts it in front, and view opens its
  page. Arrange windows and the two captures follow the windows after
  a gap. Save this workspace is now save as a layout, the last row of
  layouts. The line under a window is gone.
- A window's page: put in front, workspace and placement as picks
  (minimized among them), its screen and size, capture this window
  and close.
- A layout's page: open, what it puts in front and beside, rename and
  remove.
- In settings, display, choosing a time for idle screen or screen lock
  changes it again. Since v0.177 the choice was refused and the value
  stayed.
- The theme page opens with the gallery lit, and a theme's page with
  apply theme lit, or terminal palette for the theme in use. The key
  row says what Enter does there.
- The path line names the page back goes to: the gallery / Rose Pine,
  main, your themes / evening. At full screen a theme's own rows stand
  beside the page it opened, that page's row lit.
- At full screen the gallery shows the lit work's poster in the
  middle. On a turned screen the poster of a work, the gallery and
  wallpaper is across the top, the rows and actions under it.
- Colors names the palette in use under its title. A color's swatch
  stands in the sign's column, and its name where every row's name
  starts.
- At full screen fonts and icons and interface list the lit row's
  values in the pane, the one in use checked.
- A window's page names its screen by its model, as display does,
  never by its port. A window's pane no longer repeats its row.
- With two screens or more, a window's workspace pick says the screen
  each workspace is on. A window's page is in your language.
- At full screen, colors' palette and variant picks list their themes
  in the pane, as every pick does.
- The map of your screens names each workspace in your language. At
  full screen a window's page lights that window in the list beside
  it.
- Brazilian Portuguese: a workspace is espaco de trabalho throughout,
  and the search line says pesquisar followed by the page.
- On a turned screen, the gallery and a theme's pages put the poster
  across the top, the rows under it and the lit row's actions beside
  them.
- At full screen a screen's resolution lists its sizes in the pane, and
  terminal palette's export lists its five formats there; Enter opens
  them as a list. A screen of one size states it, with no list to
  open.
- Workspaces no longer leaves an empty line's height above arrange
  windows.
- A layout's page speaks your language. Beside a window's page or a
  layout's, the list is all of workspaces. Wallpaper's screens say
  view on Enter, and the palette line under its poster is gone.
- Workspaces: the lit window's line at the foot is gone, F3 opens a
  window's page, and that page opens on its workspace.
- At full screen, a row found by search and a row's actions beside it
  no longer show the text written for the model.
- A window on a workspace that has a name and no number says that name
  on its page, not workspace 1.
- Interface: dialog motion is now home motion. In Brazilian Portuguese
  and Spanish, home motion, wallpaper motion and the bar's motion have
  shorter names.
- Spanish: a saved window layout is diseno everywhere; the keyboard's
  layout stays distribucion.
- Spanish: refresh rate is frecuencia, and variable refresh rate
  frecuencia variable; Brazilian Portuguese says atualizacao variavel.
- Workspaces: in Spanish, the layouts heading has its own word, apart
  from the keyboard layouts.
- Settings, home dialog: the first row is text size, the name the
  theme page gives the same look; spacing under apps; clipboard
  history stands under search. No line under the page explains a
  row. File types shows its value where every typed value stands.
- Settings, home dialog, without spark: search by meaning and attach
  say needs spark, and file types is not shown.
- Settings, spark: model is a pick that shows the model in use, then
  answers as a switch, then runs on and tools as facts; after a gap,
  model chip and talk as switches. Talk says needs spark's voice
  while spark's voice is off. Talk no longer opens a page of its own.
- Settings, spark, model: the installed models first, the one in use
  checked, each with its size; then the models not downloaded under
  their heading, smallest first, dimmed. At full screen the pane says
  a model's size, memory and score.
- The settings list says palette, wallpaper, text for theme; apps,
  search, ask for home dialog; and model, tools, talk for spark.
- The tool home_talk is removed: talk is a switch on the spark page.
- Help is a short page: the common tasks in eight groups, each with
  its count, then problems, keys, mouse and touch, voice and readme.
  Enter opens a part as its own list. At full screen the pane shows
  the lit part's rows. Typing still searches every task and key.
- F1 opens help / keys, the page's own keys first; F1 again goes
  back. The this page part and the paragraph on changing keys are
  gone. Voice and desktop keys that are not set up are facts.
- Help's words follow the system's: appearance, sound and display,
  calendar and notes, typing and system as groups; snap a window,
  restore a file, capture the screen, log out or shut down.
- In a terminal, a home or settings row whose name is longer than
  its column keeps a space before its line: time & language, and
  espacos de trabalho in Portuguese, no longer run into it.
- Home's search says a found setting's page and the count of the
  rest in your language: energia and mais 2 in Portuguese.
- Calendar: a reminder is one row under one heading, reminders, in
  time order, with when it is due beside it (20:05, tomorrow 09:00,
  sun 14:00) and the dot on the ones due. Enter completes it;
  snooze 10 minutes and remove are its actions.
- Calendar: new reminder, new timer and stopwatch show their keys,
  F7, F5 and F6, on their rows, and the key row no longer lists new
  timer and stopwatch. Time is the last row, and the page opens on
  the first reminder.
- Calendar in a window: the month's name over its days is gone, as
  the date above says it. Turned, the lit reminder's actions stand
  beside the rows. The actions are previous month and next month.
- Apps: an app is one row, its name and what it is beside it; with
  icons on, its icon stands left of the name, which keeps the
  column every page has. Hidden apps with none hidden says none in
  your language, and the count of apps is said in your language.
- Apps at full screen: home's list at the left, the apps under
  their title and count, and the lit app's actions at the right.
- Apps on a turned screen: the list, then the lit app's actions
  beside it.
- Help: a long part name wraps instead of being cut; at full screen
  the count stands under the title only, and a task in the pane
  takes the full width with its key beside its first line or under
  it, never cut.
- Calendar at full screen: view is said in your language, and new
  is no longer listed beside the row that holds it.
- Calendar in a window: the rows start under the month's last week,
  so a month of five weeks shows one more row.
- Spark's model list: each model's size stands at the row's end, so
  a long model name is no longer cut.
- Apps: the lit app's actions are open, details, hide and move,
  each with its key; category names and hidden apps are said in
  your language and no longer cut.
- Files on a turned screen: the list, then the lit item's name,
  facts and actions beside it, without F9.
- Files: the actions, a file's kind and day, recent and trash are
  said in your language, and a long action name wraps instead of
  being cut. Trash is "move to trash", second pane is "split pane",
  full name is "show full name", changed is "modified", and the
  sheet's preview key says "view".
- Notes open newest first. A folder order you chose still holds.
- A color's contrast, a file's page count and the page shown, a
  picture turned, a sound's time and a palette's name are said in
  your language.
- Home dialog: file types shows its value at the right, and text
  size lists its sizes beside the page at full screen.
- Calendar, files and notes: days and months are lower case, and the
  calendar no longer repeats the lit row at its foot.
- Clock: a synced clock is said as synced in every language.
- Apps: each app row is as tall as other rows, names stand in one
  column, and icons are whole.
- Help: keys sits under help with its count of shortcuts, a task
  is said once with no side panel, the more line counts rows, not
  lines, and a name on two lines has them 24 px apart. With no
  README, its row says "readme: not available" and opens nothing.
- Calendar at full screen: the day lit under the month says each
  reminder's name first and its time muted, as the list does.
- Spark's model list: picking a model on another spark server asks
  in your language, naming that server.
- Spark's page: with the AI off on this account, answers is not a
  switch and says no AI on this account.
- Wi-fi with nothing holding its radio has the step set up wi-fi, on
  Debian for now: one Enter opens a terminal that says what it
  installs and starts, then takes a typed yes and the password. It
  keeps NetworkManager off the wired connections, and undoes itself
  where the wired connection, the route or name lookup is lost. It
  installs wpasupplicant too, and says so when wi-fi is still not
  available. Held by another program, the page names it. A page of
  one step or one fact opens no more: the settings list's row holds
  it. The row install NetworkManager is gone, and --yes never stands
  for the typed yes.
- Printing with no CUPS, and scanners with no scanner tool, have the
  step set up printing: a typed yes and the password install CUPS and
  the scanner tool and start CUPS, which listens on this computer
  alone. On Debian and Void it adds you to the lpadmin group, so add a
  printer works at once. openSUSE has no step: only root adds printers
  there. CUPS still silent after it is a fact. An account CUPS refuses
  reads needs an administrator.
- On Debian and Ubuntu the scanner tools are installed without their
  recommended packages. On a new Debian or Ubuntu install a network
  scanner may not be found.
- `spark-shell check` says whether network discovery is on.
- scanners_find is gone: printers_find finds scanners too.
- Find scanners moves to add a device, the last row of printing, as
  find printers and scanners.
- A model no longer adds printers: printers_add and printers_look are a
  person's steps, and `printers add` asks for a typed yes.
- printers_look: a person's search for printers and scanners on the
  network.
- scanners_remove: removes a scanner kept by address, after a question.
- Network discovery is off on a new install: turn it on from printing
  or network, or add printers and scanners by address without it.
- Settings, users: run downloaded programs, off on every install. An
  administrator turns it on for an account with the password, on that
  account's page after log in, or on their own page after account
  type; a standard account's own page shows it as a fact.
- Files: with run downloaded programs on, an administrator's Enter on
  a .deb on Debian or Ubuntu, or an .rpm on Fedora or openSUSE,
  installs it. Its window lists what it also installs, who signed it
  and what runs as root, then takes a typed yes and the password. It
  installs only what the system's own sources give, removes and
  replaces nothing, and an update says both versions. After, it says
  what is new and how to take it out. Where the system tells what
  else a package needs only after the password, the window lists
  those packages then and asks a second yes.
- Files: Enter on a program file that holds one package of this
  system in a zip at its end installs that package the same way.
  Nothing of the program runs; its window says the package was found
  inside, that the installer's own steps are skipped, and names the
  license files it holds.
- Settings, system / software: downloaded programs keeps the last 50
  installs of this account, each its day, name, folder, sum and how
  it ended.

## v0.242

- Changing the text size keeps the titles of open windows whole.
- Home or any window moved up into the bar's row covers the minimized
  windows' icons there and takes the clicks. The icons come above the
  windows while you move them, use their list or Super+minus.
- The minimized windows' icons are always in their own colors. An icon
  with a window waiting wears the count in the accent, from 1.

## v0.241

- Wi-fi with nothing holding its radio has the step set up wi-fi, on
  Debian alone for now. The row install NetworkManager is gone, and the
  step needs a typed yes that --yes cannot give. Where there is no
  step, the page says one fact: not set up from here.
- Printing with no CUPS has the step set up printing. It adds you to
  lpadmin, so you add and remove printers without a password. Where
  there is no step, as on openSUSE, the page says one fact: not set up
  from here.
- A new account's desktop types in the system's keyboard layout until
  you choose one, and a new login screen types in it too.
- On Arch, the update offers a full system upgrade for the new font,
  and pacman asks first. Answering no leaves the font for later; the
  rest of the update goes on.
- An update never changes what your keys type at a password box: a
  desktop and a login screen set up before keep us. The login card
  names the layout it types.
- No terminal opens at login. Home opens at the first login only.
- The desktop's packages add the Liberation fonts.
- On a computer with one account, the login screen asks for its
  password.
- Home says what a program or package file is and does not run it; a
  file with no app set says so. A script, and text whose type has no
  app, opens in home's own view.
- In files, a program shows the kind "program", a shell script
  "script" and a .deb, .rpm or .xbps file "package".
- Stopping an extract, a compress or the keep of an exhibition always
  stops it, and leaves nothing behind. Before, a stop was now and then
  ignored, and the job went on to its end.
- Home is always at home's size, open or opened again, and a step on
  home's size shows at once. On home's and the bar's size, a step that
  lands on auto's size is auto again, and no step goes past 6 or 40.

## v0.240

- `spark-shell quiet boot on` shows GRUB's two lines for two seconds,
  then black until the login screen, on Debian, Ubuntu, Arch, openSUSE,
  Fedora and Void.
- Esc on the black shows the boot messages; startup updates show their
  progress.
- A start that fails shows why on the first screen.
- Quiet boot now works on Arch, openSUSE and Fedora.
- `spark-shell check` says when the boot screen is not whole or no
  longer fits.
- The login screen comes in one step, with no color or pointer before
  it.
- A login screen that fails five times leaves a text login on tty1.
- A down file in Void's login service gives tty1 its text login back.
- On Void, before you go back to an older release, run
  `spark-shell off login` and restart.

## v0.239.1

- In Portuguese and Spanish, `spark-shell on` and `spark-shell check`
  say their rows' status words and labels in the person's language.
- `spark-shell check` in an account that never chose a quiet login or
  a quiet boot says whether the computer has them on, and never fails
  on them.
- An update or `spark-shell on` from an account that did not set the
  console colors at boot leaves them as they are. `spark-shell theme
  NAME` from that account still sets them.

## v0.239

- Typing a page's whole name on home finds that page first, also by
  its name in the language: wi-fi, energia, almacenamiento.
- Every fact has one form on every page: its name whole and its value
  muted at the value column. A long value keeps the row's size and
  wraps, in the page and in the pane, and an address breaks at its
  slashes. A dimmed pick's chevron is dimmed too.
- Delete removes the selected row as F8 does, and removals stand last
  in a row's actions, after a gap. Enter always says what it does, and
  a row Enter does nothing on shows no Enter.
- Network is one page: the firewall, wired and vpn. The firewall's
  switch stands first, then inbound and outbound, each a pick of
  blocked or allowed, dimmed while it is off. Where reading the
  firewall needs a password, its row says "not read" and Enter reads
  it. Its defaults are refused while it is off or on trial.
- Wired shows the ip address and the link speed in mbit/s. The ip
  address page has a method pick (automatic, manual, off or link-local
  only), then the address, the gateway and the dns. "ip settings" is
  "ip address", and "fixed" is "manual".
- Wi-fi has a switch for its radio first, then the networks, join a
  hidden network and the ip address. The switch works through
  NetworkManager, iwd or rfkill, and a radio off by a hardware switch
  says so. With no radio the page says no adapter.
- Bluetooth has its switch first, opens on the device in use, and
  says paired for a paired device that is not connected. Find new
  devices stands apart from the devices.
- A vpn profile's kind and state stand at a row's size, and a vpn undo
  row says which change it undoes.
- On the bar, wi-fi not connected is its three bands faint, the radio
  off is a hollow outline, and every radio off is the plane.
- Accounts starts with the users, then add a user. A user's page holds
  name, full name, account type, a switch for log in, set password,
  groups and remove. Remove asks first: keep working, remove and keep
  the home folder, or remove and delete it. Keyring is a switch, and
  the saved passwords show while it is on.
- Power has no headings: lock and log out, then suspend, restart and
  shut down, each with its key. The battery is a group at its end:
  charge, maximum capacity, charge cycles, power draw, then switches
  to warn at 15% and shut down at 3%. A low battery notification says
  Battery at 15%, and at 5% plug in or save your work.
- Storage opens on the first plugged-in drive, else the system disk,
  with its free space. A drive is one row and eject is its action, a
  disk with partitions has a row for each, and lock is an action of
  an unlocked encrypted volume. A network drive is named by its share,
  says not connected when it is not, and opens a page with its
  address, its user, connect at login and forget.
- Printing starts with default printer, a pick. A printer's row says
  its state and opens its page: print a test page, a switch for print,
  color and two-sided as switches, print jobs and remove printer. A
  printer found more than one way is one row, and a failed add leaves
  no queue. Look for printers again is find printers.
- Each scanner is one row that opens its page: scan a document or a
  photo. A document being scanned stands under its scanner with add a
  page, save and move to trash. Look for scanners again is find
  scanners.
- Notifications: do not disturb is a switch, then clear all, then the
  history. Enter on one shows it on the screen again.
- System has four rows: check, updates, processes and about. Updates
  says up to date or the release available, and how long ago when the
  last check is more than a day old. Processes says the memory in use
  of the total. About is one page: spark-shell first, then the
  computer.
- Settings names each page's parts in its row: users, passwords, ai
  access, or drives, network drives, free space.
- Moved or gone from the pages: unmount is eject, disk usage is under
  storage, use as default is the default printer pick, the firewall is
  on network with no page of its own, battery is on power, screens
  leave about, and what a user may do leaves accounts. An off or
  link-local only method needs NetworkManager.
- The network and system pages' words are shorter and in Spanish and
  Brazilian Portuguese, counts take each language's plural, and the
  text says computer, not machine.
- Command words: the sections lan and bt are wired and bluetooth
  (panel wired, panel bluetooth), bt remove is bluetooth forget, and
  dialog bat and provide bat are refused. desktop power
  battery-warning and battery-shutdown are new, and desktop
  notifications restore takes a notification's id. The old words are
  gone: a script that uses them must change.
- Tools renamed: lan_address, lan_auto, lan_dns and lan_restore are
  wired_address, wired_auto, wired_dns and wired_restore. bt_connect,
  bt_disconnect, bt_pair, bt_scan and bt_power are bluetooth_connect,
  bluetooth_disconnect, bluetooth_pair, bluetooth_scan and
  bluetooth_power, and bt_remove is bluetooth_forget.
  A program that calls the old names must change.
- Tools new: wifi_power turns the wi-fi radio on or off, wired_method
  and wifi_method set off or link-local only, and firewall_read reads
  the firewall. No tool is removed but by rename. An old clone's lan,
  bt and bat mcp servers are removed on update, and wired and
  bluetooth take their place.
- An undo of a wired or bluetooth change made before the update still
  runs: the update writes it in the new names.

## v0.238.4

- An update or `spark-shell on` from an account that never set up the
  login screen, a quiet login or a quiet boot leaves them on, and the
  login screen keeps the font, text size and screens of the account
  that set it up.
- In settings, display, choosing a time for idle screen or screen
  lock changes it again. Since v0.177 the choice was refused with
  "minutes is a whole number of minutes, 0 to 999" and the value stayed.

## v0.238.3

- The first screen of `spark-shell on` in Portuguese and Spanish: a
  long label no longer runs into its text, and the columns follow the
  longest label. The line that asks for sudo is now whole in the
  person's language.
- When the login screen takes the first console (tty1) but a later
  step of it fails, `spark-shell on` still ends by saying to restart,
  not to log in on tty1.
- README: the install says to install git first, with the command for
  each Linux family and for a Mac.
- `spark-shell update` and `spark-shell on terminal --yes` never
  change the boot: they write no GRUB or kernel command line file and
  rebuild no boot image. Where a quiet boot is not as the new release
  sets it, they say so in one row, and `spark-shell quiet boot on`
  applies it.
- Pairing a Bluetooth device that asks two things one after the other
  shows both questions. The second could be lost, and the pairing then
  waited up to two minutes.

## v0.238.2

- `spark-shell on --yes` with no terminal to answer the package
  manager, such as over ssh, stops at the packages it could not
  install, names them and says to run `spark-shell on` at a terminal,
  and ends with an error. It no longer fetches the large downloads or
  says the desktop and the login screen are set up.
- At its end `spark-shell on` names only the parts that are set up. A
  part with a step left to do is no longer listed under "Set up", and
  "Restart to reach the login screen" shows only once the login screen
  is set up.
- `spark-shell on` ends as finished when the restart it offers is
  refused. It prints the reason, then "Restart to reach the login
  screen."
- `spark-shell check` no longer says the login screen is out of date
  after the first login with one screen, where sudo asks a password.
- On Void, `spark-shell check` no longer says the login screen's
  sudoers file is out of date when sudo asks a password to read it.
  Its login row says the file was not read.

## v0.238.1

- Two changes of the theme or a setting made at the same moment are
  both kept, also when the disk is slow. On a drive that has no hard
  links, such as exFAT, spark-shell now says it cannot save a setting.
- Fedora 45 and openSUSE Tumbleweed: `spark-shell on` no longer stops
  at the login screen. spark-shell reads greetd's PAM file from
  /usr/lib/pam.d where /etc/pam.d has none, writes its lines to a
  copy in /etc, and `spark-shell off login` takes that copy away.
- The login screen starts on a system that booted in text mode. On
  systemd, `spark-shell on login` makes graphical.target the default
  target, `spark-shell off login` puts the old one back, and
  `spark-shell check` says when the default target is another.
- openSUSE: network and firewall settings work. pkexec is installed
  with the desktop's packages.
- `spark-shell check` says na for Bluetooth on a machine with no
  Bluetooth adapter, and no longer offers a fix that changes nothing.
- Where pkexec is missing but polkit is installed, the network and
  firewall rows now say pkexec is missing, not polkit.
- A new install gets voice's rewriting model again: its files now come
  one by one from Hugging Face, each checked by its sha256. The voice
  download is larger, 806 MB instead of 645 MB. A machine that has the
  model keeps it and fetches nothing.

## v0.238

- Sound in settings has three headings: output and microphone, each
  with its device, volume and mute, and media, one row for each app
  that plays, with its name at the end. Enter plays or pauses it, Left
  and Right skip a track where the app can, and stop is an action.
- The sections out and mic are output and microphone: panel output
  and panel microphone, with volume N in place of level N. The old
  words are gone.
- The tools are output_* and microphone_*; out_level and
  mic_level are output_volume and microphone_volume, which take
  volume. media_player also takes next, previous and stop.
- An undo of a sound change made before the update still runs: the
  update writes it in the new names.
- Keyboard, mouse and touchpad are pages of settings. The layout is
  one pick of every xkb layout, named in the language; the on-screen
  keyboard and its header are switches.
- Time & language is one page: the time zone a pick by city, automatic
  time a switch, the date and the time typed while it is off, the time
  format, the first day of the week and the language.
- Minimized windows have a page of their own, opened from their row
  on the bar page.
- Undo says so when its journal cannot be written, and starts no
  recovery.
- An undo kept from v0.237 with a keyboard band, mouse scroll,
  touchpad scroll or touchpad click step takes the new names at update
  and runs again.
- A change asked of spark in words before the update can be undone
  after it: its tool takes the new name, and a step whose tool is gone
  is dropped.
- With no layout saved, choosing or adding the default layout no
  longer saves it twice.
- Four keyboard layouts at most, as xkb switches between four: a
  fifth is refused with a line that says to remove one first. A config
  that holds more still loads. A layout chosen while the desktop is
  down is refused before anything is saved.
- Command words renamed under desktop: keyboard screen is keyboard
  osk, mouse scroll and touchpad scroll are natural-scroll, and
  touchpad click is right-click. keyboard header is new. The old
  words are gone.
- Tools renamed: clock_* are time_*, keyboard_screen is keyboard_osk,
  keyboard_band is keyboard_header, mouse_scroll and touchpad_scroll
  are mouse_natural_scroll and touchpad_natural_scroll, and
  touchpad_click is touchpad_right_click. keyboard_use takes layout.
  keyboard_add and keyboard_next are gone.

## v0.237

- Every setting in home draws one of four controls at one stop:
  a pick (its value and a chevron, Enter opens its list), a look
  (five samples), a gauge or a switch. Names wrap; the controls
  stay put, in every language.
- Settings in Spanish and Portuguese use each language's standard
  terms.
- In Spanish and Portuguese, the home page in settings has home's
  own name.
- Full screen follows files: shaded panes and a large title.
- The bar page lists all five places, everything the bar shows as
  a pick of hidden, shown, number or gauge, and reset bar order last.
  An item moves and has actions only where it can.
- With minimized windows on the bar, their width, height and header
  rows are dim and say why.
- What the theme gives is the first sample of the font and the
  icon set, and each row says what that is.
- Sound's output and input and the language are one row each.
- A search in home ends a setting with its heading, so the two
  place rows read apart.
- A pick takes Enter; Left goes back.
- The bar's module names are volume, microphone, wired, bluetooth,
  brightness, temperature, keyboard, battery, time and reminder,
  in the group vitals. The config is converted once at update.
- New command words: bar module NAME hidden|shown|number|gauge,
  desktop pad header, bar show and home show. The old ones (bar
  pin, unpin, hide, gauge, labels, text, home icons, desktop pad
  band and view, theme glyphs, icons and spacing) are gone.
- The tools are bar_show, pad_show, home_show and pad_header;
  bar_text, theme_glyphs, theme_icons and theme_spacing are gone.
- The volume of the output and the microphone changes from its row in
  home again. Since v0.229 the row refused every new level.
- The width, side width and height of minimized windows change from
  their rows in home; each row refused every new size.

## v0.236.3

- Home at full screen: the icons of the page beside home's list stand
  left of their names, no longer over the first letter.
- Home at the largest text sizes: a place whose words do not fit
  before its arrow shows none, no longer a dot run into the arrow.

## v0.236.2

- A keyboard layout set, added or removed in spark-shell reaches the
  open desktop at once, no reload. Open windows stay as they are.

## v0.236.1

- A theme that does not name a font, an icon set, a transparency or
  what the bar, minimized windows and home show gets spark-shell's
  default (Neon, Stone, 5%, icons), not the last theme's. gruvbox-dark
  after The Sounding Gate is in Neon.
- A font, an icon set or a transparency you pick stays through a
  theme change, as the text size does. `theme face theme`, `theme
  family theme` and `theme transparency theme` give it back to the
  theme.
- A font, an icon set or a transparency picked before this update
  follows your next theme change. Pick it once more to keep it.
- The downloads of home, the bar, minimized windows, the moving
  wallpaper and the memory guard stop after a minute stalled and try
  twice more, as voice and the search model do.
- `spark-shell update` exits with an error when a part the release
  needs is missing, and one line names it and the command that
  fetches it.
- `spark-shell check` says when the bar, minimized windows, the moving
  wallpaper or the memory guard is not installed or is not the build
  the release pins.
- A font change reaches every open window's title, also one whose
  title never changes.
- A font or look change that no running sway takes says sway does
  not answer, not done. With a terminal older than the last login it
  reaches the sway that runs.
- After a font change the receipt says open terminals show it once
  reopened.
- In Spanish and Portuguese, home shows a message that has a
  context, such as an empty list, in your language.
- Catalogs: only the listed plural rules are accepted, and arguments are filled in one pass.
- The Spanish and Portuguese catalogs drop the entries no screen
  shows.
- Older lines say log in and log out.
- The lock setting says the lock counts from the last use.
- Translations can hold no hidden characters.

## v0.236

- spark-shell no longer installs or styles a browser, a mail app or an
  editor. foot and mpv are its apps.
- Home opens files, notes, links and web pages with your system's
  default app. Where no app opens that kind of file, one line says so.
  Home's apps show every app your machine has.
- On a machine that has Firefox or Thunderbird, they stay. An update,
  on and off take back the colors and settings spark-shell gave them,
  where each is as spark-shell left it. Your profiles and your changes
  stay.
- spark-shell no longer sets up micro, and spark's help inside it
  (completion and rewrite) is gone. An update takes back what
  spark-shell set up for micro. micro itself and your own micro
  settings stay.
- Apps you start on the desktop speak the language you chose in
  spark-shell, not only spark-shell's own words. A change reaches the
  next app you start, with no new login.
- mpv wears your theme: its on-screen controls and messages take the
  theme's colors from its next start. Options you set in mpv.conf or
  osc.conf stay yours.
- After a theme change, one card says an open mpv takes the new colors
  at its next start.
- The machine's setting is the login screen alone: none, colors (the
  approved palettes) or theme's own (the theme you wear, in one step).
  Only an administrator can change it.
- Lock and idle wear each person's own theme: its picture where it has
  one, else its colors. Changing your theme changes them at once.
- The login screen refuses a theme whose text would not read on its
  background.
- The login screen drops its separate list of 16 works; theme's own
  covers them.
  A machine set to one of them keeps its look until an administrator
  picks again.
- The clock's time zone opens a list of every zone on the machine, with
  the time there; type to narrow it. Turn off "set automatically" to type
  the date and the time; undo sets it automatically again.
- In Calendar the time is the first row under the months. Settings has
  "date & time", which opens the same page.
- Wi-Fi's page shows each network's signal with the bar's Wi-Fi icon, in
  place of block characters. The panel and spark read it as a percent.
- The key bar shows a shortcut only with its word. On a narrow notes or
  files page, "[Space] [F7]" without words no longer shows: a shortcut
  that does not fit with its word stays in actions (F9). A shortcut
  takes only the width left once Esc, Enter, the arrows and F9 have
  their words.
- About opens at its top, the first group of facts in view. Down goes
  to copy details. A page whose facts are taller than the window opens
  the same way.
- About and updates show spark-shell's release once, as v0.235.1.
  Since v0.182 they printed the number twice, as v0.2350.235.
- After an update, about and updates show the new release. Before, a
  home left running kept the old one until it restarted.
- In about, the version is a plain fact. Before, it held the light and
  Enter opened about again over itself. The version row on system still
  opens about.

## v0.235.2

- The idle clock is back to its full size where the login screen is
  managed, with or without a theme's artwork. v0.235 drew it much smaller.
- The sign-in screen speaks the system's language, and its preview in
  Theme matches it. The sign-in and lock cards translate every word,
  and the date follows the language's order.
- Display calls its lock setting "lock screen". Spanish and Portuguese
  use one word each for sign-in, lock screen and idle.
- After a theme change, a card names an open firefox or thunderbird.
  It takes the new colors on its next start.
- Thunderbird's account setup, add-ons and import pages follow the theme.
  Before, account setup showed a white page with dark fields and buttons.
- Thunderbird's new-account dialog (the account hub) follows the theme.

## v0.235.1

- A choice, a file or an action picked while the last action has not
  answered stays where it was picked. The dialog says to wait, and
  Enter picks it again. Before, the list closed and nothing ran.

## v0.235

- In Home, open Settings > Appearance > Theme. F3 previews the highlighted
  choice. Esc returns to the same place.
- Set sign-in, lock and idle together on a managed device. Choose none,
  colors or a theme's own artwork. Desktop themes stay personal.
- Logout stays pending while the desktop closes. Sign-in paints its
  picture and form together.
- Apps shows Rename and its shortcut in Actions (F9). F2 still renames
  the selected app. Home keeps its shortcuts on one line as you move.
- Where NetworkManager is unavailable, `spark-shell dialog vpn` explains
  why it cannot open VPN and stops.
- Words typed and entered while the last action has not answered stay
  on the line: a timer typed over the calendar, or the words that
  found a row. The dialog says to wait, as before, and no longer
  drops them.
- off login takes its lines out of greetd's PAM file also where that
  file had no newline at its end. One was left behind before.
- A machine that boots quietly already gets the two seconds for Esc also
  where its graphics card has no working driver. It was held back before.
- The words a login screen that did not start leaves on the screen end
  with greetd, also where sh is bash. They waited for Enter before.
- The rows about a missing sound card or graphics driver name what to
  install in plain words.

## v0.234.8

- Tests and CI only; nothing you see changes.

## v0.234.7

- Ten more lines start with a lowercase word: seven of Apps, one of
  notes, and the two Bluetooth adapter entries of the undo list.
- With the desktop in Spanish or Portuguese, Apps says why it refused
  a launch in that language, and an app's technical details too. Both
  were in English.

## v0.234.6

- With the desktop in Spanish or Portuguese, a Wi-Fi, network, VPN,
  firewall or Bluetooth step that is refused says why in that language.
  It said it in English.
- So does the line that says what a step did: a Wi-Fi join, a network,
  VPN, firewall, Bluetooth or drive change, a scan, a file opened.
- The questions of a Bluetooth pairing (the PIN, the passkey, allow)
  are asked in Spanish or Portuguese too.

## v0.234.5

- The memory guard keeps the desktop's own programs after an update
  replaced their files while they run. It could stop the bar, the
  dialog or a terminal you built yourself until the next login.
- on login hands the login screen its folder again when the first try
  failed, so the screen keeps the account that signed in last.
- "restart now?" after on takes YES, Si, SIM and si with its accent, as
  the other questions do.
- On a network with no IPv6 router, an IPv6 DNS change or automatic
  addressing is confirmed; it waited 15 seconds and failed.
- An OpenVPN server can be changed to an IPv6 address; it was refused.
- A Wi-Fi scan no longer makes the VPN list fail with "native VPN
  objects are changing".
- Where the system hides other accounts' processes (hidepid), the
  network page says so; it said the network owner changed.
- A WireGuard VPN that carries all traffic can be reconnected with undo
  after a disconnect; the undo was refused.
- A cancelled or denied dhcpcd change leaves no recovery file behind.
- A firewall change can be confirmed on a machine where Docker, libvirt,
  fail2ban or Tailscale also write firewall rules; it was always undone.
- On wpa_supplicant, joining a network no longer makes the service read
  its file again: a join that fails keeps your connection and the
  networks not yet saved. After the file changed outside, the join is
  kept until the service restarts, and the row says so.
- On wpa_supplicant, one answer the service never gave no longer makes
  every later Wi-Fi change in that window fail.
- On iwd, a 64 digit Wi-Fi key is turned down with the reason: iwd takes
  a passphrase of 8 to 63 characters. It read as a wrong password.

## v0.234.4

- Tests and CI only; nothing you see changes.

## v0.234.3

- In a language that writes 0,60, on Debian and Ubuntu, the bar and the
  sound page show the volume that plays; they showed 0%. A screen's
  scale under 1 is taken, and the transparency is kept in the config as
  a number spark-shell reads again. The sizes you read keep the comma
  of your language.
- On Debian and Ubuntu, a desktop started from the login screen has the
  language of the system also where greetd's PAM file does not read it:
  on login adds one line there, off login takes it away, and check says
  when it is missing.
- A laptop with Intel sound hardware and no sound card: the sound page
  and check name its firmware as the likely cause, with the package to
  install. Nothing is fetched for you.
- The login screen and quiet boot are not turned on over a graphics card
  this machine has no working driver for: the row says what is missing
  and how to get it, and check says it too.
- A desktop or a login screen that does not start leaves its reason and
  the way back to a text console on the screen, not a blank one.
- Quiet boot on GRUB waits two seconds with the menu hidden: Esc opens
  it. It started at once before, and newer machines could not reach it.

## v0.234.2

- Tests and CI only; nothing you see changes.

## v0.234.1

- The memory guard keeps a program only when the file it runs is the
  kept one. A copy named foot or sway is stopped like any other.
- The memory guard never stops the screen hold, so the screen no
  longer locks over a video when memory runs low.
- off no longer asks for sudo once the network and firewall helpers are
  removed; a dry run says "Nothing to do".
- Turning "shut down at low battery" or "low battery warning" off on the
  power page takes effect at once, a countdown that is running included.
  Before, the bar kept the old setting until the next login.
- In Brazilian Portuguese the day's name in home's and the clock's date
  is translated: "sexta-feira, 18 de dezembro", not "Friday, ...".
- theme keep takes a whole exhibition while a work from an older release
  is still kept; it no longer stops after the first work.
- Network: going back to automatic addresses works when the router
  hands out the address the connection already had.
- Network with dhcpcd: undo no longer says the interface changed after
  the machine ran low on memory.
- Wi-Fi on wpa_supplicant with a config folder only root enters: a join
  or forget no longer drops the connection to read the file again, and
  the receipt says the file cannot be looked at.
- VPN: the server of an imported OpenVPN profile can be changed; it was
  refused when the profile kept the server and its port together.
- VPN: a WireGuard peer's allowed networks can be changed when the
  profile holds one like 192.0.2.1/24.
- VPN and network: a list of addresses or DNS servers may have a space
  after each comma.
- An encrypted drive with no partitions unlocks, mounts and locks like
  any other; before, unlock said it could not confirm and lock did
  nothing.
- The "starting NAME" card leaves when the program ends without a
  window, as an app that hands off to its open window does; it used to
  stay ten minutes.
- Turning the desktop off works after Firefox or Thunderbird was
  removed or replaced by its snap or flatpak; it used to stop with an
  error.
- Files refuses a file that only claims to be an archive: named .7z or
  .rar, it could copy a file of this computer into what was extracted.
- The card for an extract that did not finish says why in full, as "it
  needs 5.0 GB and the disk has 1.0 GB free"; it showed "%s" before.
- Folders an archive holds files in but does not list are made like
  any new folder; they were closed to everyone but you.
- An archive with a long name in Chinese, Japanese or another script
  of several bytes a character extracts; it said "File name too long".
- The bar's menu icon keeps even gaps between its three bars at every
  size, and its bars stay sharp.
- A finger that drags a module or the bar now shows the drag: the dimmed
  module, the copy and the landing line.
- A right click or a swipe on "dismiss all" no longer dismisses the front
  notification.
- The screens with their workspaces, a month and a file's preview are
  drawn again where the page's foot cuts them, under their heading.
- An action the column has no space to draw no longer takes a click on
  the empty ground under the last one.
- "3 more" under a cut page counts a note or a fact on several lines
  once, and no longer its lines and the air around it.
- A setting found from home whose value opens a list draws its arrow
  before the page's word at the row's end, not over it.
- A long value before its list's arrow ends before the arrow in a wide
  window too; it ran under and past it.
- In full screen a setting's rows beside the list stand at one value
  column, as on the setting's own page.
- A long topic of help beside its key takes a third line where two do
  not hold it; its second line was cut.
- Delete removes nothing while a folder is picked or a file is attached;
  it says to finish first, as F8 does.
- Ctrl+Z pressed while an action runs waits for it and keeps its undo.
- A setting changed on its own row no longer drops the undo of a file
  sent to the trash: Ctrl+Z walks back to it.
- An undo that gets no answer leaves the undo before it at hand.
- "Delete for good" let go at its question keeps the undo that stood.
- Home's 24-hour clock keeps its leading zero, "09:05", as the lock's does.
- The calculator works a power in full and rounds once: 0.5^-50 is
  1125899906842624, not 1000000000000.
- The calc tool works out 100-25 and 12/4/2; it no longer says they are no
  sum.
- The calculator takes the square root of a number of 15 digits or more.
- The calculator divides a number of 26 digits or more, and adds a long
  number to one of many places, where the answer fits 30 digits.
- In the calculator -2^2 is -4, as it is written by hand; (-2)^2 is 4.
- Home shows no calculator line over an IP address, a version, a dotted
  date or a phone number typed to search.
- In Spanish and Portuguese, a window or workspace key in help opens the
  windows page again.
- Wi-Fi with wpa_supplicant: a network that takes its password
  with SHA-256 alone is joined; before, the join failed with the right
  password.
- In Spanish and Portuguese, help's task chips show their keys again,
  and home counts the saved layouts.
- An icon held on the pad is let go when the pad is hidden or its screen
  goes; before, the next click moved it.

## v0.234

- put the bar on the left or right. winpad and the floating keyboard snap beside it.
- home has a larger touch target on the bar. open more to reach controls that no longer fit.
- drag a dotted grip or use the bar settings to move a control earlier or later.

## v0.233.2

- unlock uses the same touch keyboard as login, including the number pad for a pin.
- drag the floating keyboard by its band, or turn the band off in settings and use the grip.
- float, redock and hide are larger touch keys with their own signs.
- the login keyboard has the desktop keyboard's solid background, including the space between keys.
- the console keeps the login screen's background color while the desktop starts.
- when a new desktop theme needs approval to reach the login screen, settings offers to update it or leave it as it is.

## v0.233.1

- the built-in screen comes back at login and on the desktop if you unplug the last external screen and none are on.

## v0.233

- drag the keyboard by its grip to float or snap it. tap the square to put it back at the foot.
- home fits its search above or below the keyboard and leaves your choice of place alone.
- the keyboard fits in 33% of the screen height and turns with the screen.
- tap fn and then 1 through = for f1 through f12.
- hold a letter, backspace or an arrow to repeat. lifting your finger stops it.
- login draws the same keys and takes your answer in its own window.

## v0.232

- the bundle leaves btop and tmux to you. terminal layouts use foot windows or run one app at a time.
- on a first desktop, web (firefox, thunderbird) and utilities (foot, micro, mpv) lead setup, apps and the pad.
- micro wraps notes and text, hides the ruler and gutters, saves every four seconds and remembers the cursor and undo history.
- micro checks spelling in notes and text with the desktop's english, brazilian portuguese or spanish dictionary.
- if a pick is refused, the old choice keeps its check sign even with a new id.

## v0.231.9

- F9 does nothing where "actions" is dim; it no longer says "no actions
  here" at the foot and pushes the page up.
- The bar names the key that leaves a binding mode: resize, then Esc.
- With no sound device the bar shows no volume gauge and no dash; the
  cells stay, so nothing moves.
- A list never ends on a heading with none of its rows under it, as the
  bar's "network" did over "14 more".
- Every row's value stands in the value column, theme's and workspaces'
  too. About and storage say a name and its value: "version",
  "released", "installed", and "space" with "190.7 GB free of 476.8 GB".
  About says its version once, drops the dialog's own number, and
  Enter on "project" says "open".
- Shorter states: the bar is "at the top", the wired network
  "connected", the clock "CST, synced", and undo says "nothing to undo"
  when nothing can be undone. Apps, notifications and layouts lose
  their extra words.
- Touchpad's switches are "while typing" and "with a mouse", and show
  whether the touchpad works then. Your setting stays as it was.
- Input lists the layouts right under "keyboard"; workspaces shows one
  note when no layout is saved; the language list says "English".
- The network page has one name in Spanish and Portuguese, the spark
  and model pages name themselves in the search box, and an app's
  panel ends on "details".
- The firewall says its defaults as "blocked" and "allowed", a rule as
  its protocol and port, then "inbound" or "outbound", "allowed" or
  "blocked" and its interface, all in Spanish and Portuguese too.
  About lists version, released and installed first, your themes says
  "none" before one is saved, and an app's panel leaves "technical
  details" to the app's page.
- At larger text sizes the gaps grow with the text: the path line's
  slash, a group's note, a key's chip and a row's chevron keep their
  air, and a key row word that does not fit beside its key is left out. A
  theme's "includes" rows put each value in the value column.
- The stopwatch on the timer page counts every second instead of
  jumping a few at a time. Fixes #406.
- A pick such as the bar's place shows at the key, as a switch does:
  its underline and the page summary move at once, and come back with
  the reason if the change fails.

## v0.231.8

- With no theme, settings, the theme page and the gallery's row say
  "no theme" instead of "none".
- Super+equal gives the bar the keys about 60 ms sooner, so a key typed
  right after it reaches the bar, not the window behind.
- F9 offers "move" only on a row that moves, so the bar's place no
  longer opens a panel of one key, and a panel of choices is titled by
  the row's name, not the choice in use.
- Home's "ask spark" row speaks Spanish and Portuguese, and a message
  too long for the window ends at a whole word.
- A new terminal's title says "terminal" once, until the prompt names
  its folder.

## v0.231.7

- A running timer sits in the bar's center and its count rolls as the
  volume's number does; the icons no longer move when it starts or ends.
  Fixes #407.
- A new home's folders are named in your language: Portuguese and
  Spanish get their own lowercase names, such as imagens and
  descargas. Folders you already have keep their names.
- The check page opens at once and says it is checking this machine;
  its rows come when the check ends. The page stood blank about 20
  seconds.
- A reminder lists done once: on Enter, not again among its actions.
- Enter is named on every row it opens, settings' pages and spark's rows
  too, and says what it does: "add" a layout or a reminder, "start" a
  timer, "choose" a language, "open" the project's site. "use" is gone.
- The actions column says the same word for Enter as the key row, so the
  gallery no longer says "explore" beside "open".
- On a turned screen a settings page opens where it stood beside the
  settings list; only the light moves.
- A list never draws half a row at its foot, in any language.
- A printer's actions no longer offer a preview with nothing in it, and
  on a turned screen a file shows its picture only with "show previews"
  on, as full screen does.

## v0.231.6

- A page typed by name right after home opens stays lit while the
  settings rows load, so Enter opens that page, not the first setting.
- Full screen lights one row: the row that holds the keys. The parent
  list's row keeps a quiet ground, with no accent edge and no bold name.

## v0.231.5

- Tests and CI only; nothing you see changes.

## v0.231.4

- A model can no longer turn the memory guard off: its switch in System
  is yours alone. The guard keeps spark-shell's own scripts only while
  their own files run, not by name.
- The calculator answers a small product of two long decimals, such as
  two numbers with 30 places, where it said the answer had more than 30
  digits.
- The Spanish and Portuguese catalogs hold each message once, and the
  catalog check refuses a message written twice: before, three messages
  had two copies each, and a later edit could change one and not the
  other.
- The test suite passes on macOS with a temporary folder of your own
  set: a video played over full screen never gave full screen back
  there, as the way back refused the folder macOS gave the files page.
- The key row lights "change" on every switch and choice the arrows
  change, and names Enter on a switch ("turn on", "turn off"). A
  switch's arrows match its cells: Right turns it on, Left turns it off.
- In a narrow window Esc says "back" when "back to settings" does not
  fit, instead of drawing it over the Enter key.

## v0.231.3

- Enter on a picture that opens in home's own view shows it again;
  it said the result did not match its schema.

## v0.231.2

- An app's "hidden" switch works as every setting's: click a side, or
  use Left, Right or Space.
- The keyboard layout in use is ticked when it is the default one.

## v0.231.1

- An encrypted USB drive that holds LVM volumes unlocks and says to use
  the native tools for them, instead of a vague error.
- A new account starts with spark-shell at the release the
  administrator's install holds, not a copy of the administrator's
  working folder.

## v0.231

- Settings has 16 pages in four groups: look, connect, devices and you.
  Sound holds the microphone and media; input holds keyboard, mouse and
  touchpad; printing holds scanners; accounts holds passwords; network
  holds VPN and opens the firewall, which shows its last known state.
  spark holds the connections and home's model and talk rows. A section's
  own name still finds it, and the foot names the pages that do not fit.
- Full screen shows columns: from 1200 px the page and the lit row's
  next level, from 1600 px the page above first. A row with nothing
  below says what it does in one sentence, and F9's actions stand in the
  next column. The bar's page ends on "reset the bar".
- The gallery is one list of works under their collections' headings.

## v0.230

- Files and notes have the four places of keys too; F2 to F8 still
  work there, and the actions panel lists them.
- F9, a right click or a long press opens a row's actions in a panel on
  the right, over the list: its name, one line of facts, then each
  action with its key. The list does not move. Esc closes it. A page's
  other keys (view, wallpaper, new) are in the panel too, so the key row
  never grows a second line.
- A preview waits for Space in the panel and hides on Space again. "show
  previews" on the home window page brings back previews that show by
  themselves; it is off by default.
- In a window an app opens as its own page, "apps / foot": hidden is a
  switch, category and launch are lists where Enter chooses.
- A search from home lists settings first as live rows (the arrows
  change them there, the page they live on at the row's end), then
  pages, then things to do with their keys, and "ask spark" last. Words
  nothing answers give one note and the ask, lit. Category mappings, a
  theme's parts, an app's technical details, clock sync and the
  clipboard are found by name.
- A plan from spark shows each step as the row it changes, with what it
  was. Enter applies all, Space skips one, Esc cancels, and the path
  line says nothing changed yet. After it the rows stay live and one
  undo puts them all back. An answer is spark's sentence, then the best
  three things you can do.

## v0.229.3

- Force on System's running page no longer says "end it first" about
  a program still running after end, while home reads its rows.

## v0.229.2

- Tests and CI only; nothing you see changes.

## v0.229.1

- Tests and CI only; nothing you see changes.

## v0.229

- Home's pages share one form. The path line names the page above and
  the page you are on; its back chevron, the page above and the whole
  line go up a level. A page opened from the bar or by name goes to its
  place in the tree, and after a jump Esc says where it goes back to.
- Every on and off setting is a switch: two cells and a word, off then
  on. A click anywhere on its row turns it over.
- A choice shows up to four words side by side; more is the value in use
  with a list behind it, the same in the window and in full screen. A
  value changes on its own control: the stepper's arrows are gone.
- A row that opens a page ends in a drawn chevron, the same in every
  glyph family. The lit row has a bar in the accent at its edge, and no
  name is underlined.
- Ticks, live dots and a row's drawing stand in the margin; every name
  starts at one edge, and values stand at one column a page, set by the
  longest name in your language. What does not fit drops under its name.
  A cut list ends with how many rows follow: "16 more".
- The key row holds four places on every page: Esc, Enter, the arrows
  and actions. A key the lit row does not take stays, dimmed. Enter says
  what the lit row does. Files and notes keep their F keys until the
  actions panel comes in the next release.
- Sound and the microphone lead with the volume and mute. The low
  battery switches are on the battery page, which power opens. The
  firewall, the clock, network and battery show their facts as a name
  and a value.
- A page still loading, a network with no wire and an empty list say so
  in one line, never a blank page. A saved network out of reach says so
  in its summary.
- The terminal draws home the same way: switches, values with no arrows
  beside them, and the four places of keys. A help topic too long beside
  its key takes two lines, and a playing title shows whole.
- Some long names in Spanish and Brazilian Portuguese are shorter, so
  they fit one line.
- Seven themes are easier to read: everforest-light, meadowlark,
  nightswim, selenized-dark and -light, solarized-light and tokyonight-day
  lift a few tones so text and the accent stand out.

## v0.228.6

- Tests and CI only; nothing you see changes.

## v0.228.5

- A timer rings at its end even when the bar is reading the timers at
  that moment; it sometimes rang a second late.

## v0.228.4

- Tests and CI only; nothing you see changes.

## v0.228.3

- Tests and CI only; nothing you see changes.

## v0.228.2

- Home's sections can be read from a test recording, for home's coming
  redesign; nothing you see changes.

## v0.228.1

- Each row now names its kind, for home's coming redesign; nothing you
  see changes.

## v0.228

- A timer rings at its own moment, not up to a fifth of a second after it.
- Low battery steps are kept in `~/.local/state/spark-shell/battery.log`:
  each warning, the countdown, a cancel and the shut down, with the time
  and the level.

## v0.227.2

- Tests and CI only; nothing you see changes.

## v0.227.1

- Tests and CI only; nothing you see changes.

## v0.227

- The Gallery's exhibitions, in Home: the gallery page opens with
  exhibitions online. The first time, Home says it reads the Gallery from
  github.com and waits for you to open it; the theme settings turn that off
  again. Each work shows a small picture, its colors and its size. Keep an
  exhibition or one work while you do something else: its row says how far
  it is and stops it. What you keep is in your collection, and with no
  network the page shows the last ones seen.
- The line of keys names what Enter does on a row that keeps, lets go or
  stops something. It said "use".

## v0.226.1

- Tests and CI only; nothing you see changes.

## v0.226

- A theme you made has "publish to the Gallery". Its page says what
  publishing means: it becomes public, your GitHub name is shown as its
  author, you state it is your own work, you give it to the public
  domain (CC0 1.0), and it appears in the Gallery after a check and a
  review. One step then writes the theme file to Downloads and
  opens the Gallery's page in your browser, where you add it yourself.
  `spark-shell theme publish NAME` does the same in a terminal, after a
  typed yes. Moving pictures of your own stay on your machine, and the
  receipt says so.
- A theme's page says where it came from: yours, a theme file or the
  Gallery.

## v0.225.4

- A timer rings at its end. It could ring a second late while the bar
  was busy drawing its line.

## v0.225.3

- Tests and CI only; nothing you see changes.

## v0.225.2

- A theme you saved under the name of one that comes with spark-shell is
  listed in your themes, as "harbor (yours)". It was missing there.

## v0.225.1

- On a Mac, a run whose HOME is not the account's own no longer changes
  Terminal's profile, and says so.

## v0.225

- The Gallery's exhibitions, online, from the terminal. `spark-shell theme
  exhibition` shows the one that is open, its works and their size.
  `spark-shell theme keep NAME` keeps it, or one of its works: it then
  works with no network, and your look does not change. `spark-shell theme
  let go NAME` takes it off your computer; a work in use stays.
- `spark-shell theme gallery` takes no release of the Gallery older than
  the newest one today, on a new computer too.

## v0.224.7

- Tests and CI only; nothing you see changes.

## v0.224.6

- A sound's preview that is stopped while its picture is being drawn ends
  at once. On Fedora its shell could stay behind and use a whole core.
- The firewall, a model answering and talk are switches like every other
  on and off setting. The clock's 12 or 24 hours and the week's first
  day each show both choices on one row.

## v0.224.5

- Tests and CI only; nothing you see changes.

## v0.224.4

- A shared theme holds still pictures. `spark-shell theme export NAME
  spark-theme` leaves your own animated wallpapers and dialog animation on
  your machine, sends their stills, and says so. A theme file that holds a
  moving picture is refused, unless the picture is one spark-shell ships.

## v0.224.3

- `spark-shell theme install NAME` saves a theme or a wallpaper from the
  Gallery and leaves your look as it was; `spark-shell theme NAME` or
  `spark-shell theme wallpaper PATH` uses it. A newer version of the
  theme in use is worn at once.
- The Permanent Collection opens with a pair of sections: Chromatic
  Nocturnes, eight dark themes, and Light & Color Studies, eight light
  ones. Phosphor Trace hangs in Electronic Modernism and Ink Atlas in Far
  Horizons. Earth & Pigment is no longer a section. Every theme keeps its
  name.

## v0.224.2

- Tests and CI only; nothing you see changes.

## v0.224.1

- The key row offers F9 only where the lit row has actions; elsewhere
  its key is dimmed and keeps its place.
- Esc is called back or close on every page and list. Cancel stays for
  a step under way, and a question has its own word.
- Home's own settings are called home window in settings.
- Touchpad and accounts: the names fit one line, in English, Spanish
  and Portuguese, and what the AI may do is said whole.
- An empty page says so one way: one muted note, in the same size and
  place. VPN and firewall say what is missing in one sentence. What
  should work and does not stays in full ink over its reason: no audio
  system and no keyring too.

## v0.224

- A browser and a mail app with the desktop: Firefox and Thunderbird,
  from your system's packages, in your theme's colors and font with
  their telemetry off. `spark-shell on` has a row for each, kept on a new
  machine; a machine set up before gets neither until you ask.
- Settings > theme > apps turns the theme on or off in Firefox and in
  Thunderbird. A profile you had before is never written until you turn
  its row on, with the app closed, and turning it off puts back what
  was there.
- Web and mail links open in them only where no other app here does.
- A link clicked in the terminal opens only a web or a mail address; a
  file, data or script address opens nothing.

## v0.223.1

- After you cancel the shut down at a low battery, the machine stays on.
  Two countdowns started in the same instant could both run, and the
  second shut it down.

## v0.223

- A timer: type timer 10m, timer 1h30m or timer 90s tea over the
  calendar. While one runs, the bar and the calendar count its time
  left down. At its end it rings with the reminder's chime and a
  notification, within a second, and after a restart says how late.
  Enter pauses a timer and goes on, F8 stops it, undo brings it back,
  and its actions add a minute or five. Up to five run at once, 24
  hours at most. On the Mac, tmux's line rings it, up to 15 seconds
  late.
- A stopwatch in the calendar: Enter starts and stops it, F7 takes a
  new lap, F8 clears it. It lists its laps and runs with the dialog
  shut.

## v0.222.12

- Do not disturb, mute, Bluetooth, the on-screen keyboard, the memory
  guard and the battery's warning and shut down are switches, as every
  other on and off setting is.
- A question says in plain words what will happen and what it costs.
- A row's actions open beside its list on every page, with their keys in
  boxes; the apps' list says F9 for them too.
- The choice in use has a check in every list, and a click on an option
  beside the settings list sets it.
- A keyboard layout shows its name beside its code.
- What each setting is set to stands in one column.

## v0.222.11

- Tests and CI only; nothing you see changes.

## v0.222.10

- VPN opens its page where NetworkManager does not run the network,
  and the page says why it is empty.
- Network shows no empty address, mouse says its speed in a word, and
  clipboard offers copy and remove only when it has something.
- F9 on system's check and the pages beside it lists open and view, as
  full screen does.
- `spark-shell dialog undo` opens the last change to take back, and
  `spark-shell dialog spark` the conversation.

## v0.222.9

- Files and notes: click or tap left of a name to select it; the
  click never opens the file. A selected file has a filled square, and
  while one is selected the others show an empty square.
- Files and notes: Ctrl+A selects every file the list shows, and
  Ctrl+Shift+A lets the selection go. Both are in F9 with their keys.

## v0.222.8

- One click lights a file, a folder, a note, a reminder or an app
  found from home, and a second acts; files' places and jobs, "new
  note" and "N more" act on one click. A double click or tap acts
  once, and a long press of a finger opens a row's actions.

## v0.222.7

- Every row and button in home is at least 44 pixels tall, so a finger
  can hit it; found results and questions use the same rows as the
  other pages.
- A file found by a search lists "view" once in its actions.

## v0.222.6

- Tests and CI only; nothing you see changes.

## v0.222.5

- F8 and Delete remove the selected item on every page that can:
  layouts, reminders, themes, network drives, apps categories, Wi-Fi
  networks, Bluetooth devices, printers and the rest, as in files.
  Delete still edits the words while you type.
- What can be undone is removed at once, and Ctrl+Z brings back each
  one in turn. What cannot be undone asks first. A saved theme and a
  network drive no longer do both.
- A theme that comes back brings its wallpaper. A recent layout you
  forget can come back too.

## v0.222.4

- In home, a row that opens a page ends in the theme's arrow, so you
  can tell it from a row that selects.
- F9 lists a row's own action too, where it said "no actions here".

## v0.222.3

- Tests and CI only; nothing you see changes.

## v0.222.2

- Files: after Enter on "..", Up and Down move the light at once, as
  after Esc; the folder you came from is lit.
- Files' key row says F9 for actions, as every other page does; Tab
  still opens them.
- An app opened with Enter from home takes the screen: home stepped
  aside only when the focus left it before the app said it was open.

## v0.222.1

- A theme's picture preview fills its frame on a machine without
  gdk-pixbuf-thumbnailer; it was drawn in a square with empty bands.

## v0.222

- Notes is files at the notes folder: the same rows, keys, actions,
  receipts and undo as files, with folders at any depth and the full
  file name; F7 makes a new note named by the date and time, and
  categories, tags and colors are gone.

## v0.221.7

- After an update, the notifications switch to the new code as soon as
  no notice is on the screen. A notice showing at the update kept the
  old code until the next login.

## v0.221.6

- Settings' accounts page lists the accounts on a system with no
  /etc/login.defs; before, it stayed empty there.

## v0.221.5

- Tests and CI only; nothing you see changes.

## v0.221.4

- Tests and CI only; nothing you see changes.

## v0.221.3

- `spark-shell on --yes` sets up what the install screen starts with.
  On a new machine with a screen connected that is the desktop, voice
  input, the login screen, which takes the console login on tty1, and
  quiet boot, which changes the boot settings. A machine set up
  before keeps what its config holds. With no screen connected, as on
  a server over ssh, none of the three is set up, and each says the
  command that does.
- `spark-shell on terminal --yes` does what `on --yes` did: the
  terminal, and no part the config does not already hold. Scripts
  that want the old behavior use it. `spark-shell update` keeps the
  parts you have.

## v0.221.2

- System, running: the terminal's row no longer offers end, which
  closed every terminal window at once; end by its name says to close
  the window instead.
- System's end now ends a program with everything it started. If
  something of it still runs after five seconds, its row offers force,
  which asks again before it ends what is left. The receipt says how
  many processes ended.
- A window that does not close can be ended from the window list:
  after a close that left it, its row offers to end the program, then
  to force it. A second Super+q on a window that did not close opens
  home at the windows. No key ends a program by itself.

## v0.221.1

- Three warnings show over a full-screen window: the battery's
  shutdown countdown, a shutdown that failed at the battery's last
  level, and "Memory is running out". They take no keys, and a click
  beside the card reaches the window. They never show over the lock.
- Other apps' critical notifications no longer show over a
  full-screen window. They wait in the notifications list.

## v0.221

- Notes can be kept in categories: a category is a folder in the
  notes folder, and the notes page lists each under its heading, the
  notes in no category first. F6 moves a note to a category, a new one
  or none; F8 puts it in the trash, and Ctrl+Z brings it back. Enter
  edits a note, and on a category's row steps its color; F2 renames
  either. A #word in a note's text is a tag: it shows after the title,
  and typing #word lists the notes that have it.

## v0.220.1

- spark-shell off removes the file of screen stills it wrote, and says
  which settings it keeps: your config, and your screens as you
  arranged them.
- When the firewall check stops a package install, the packages row
  says so; it said the package manager could not install them.
- On Arch, Fedora and openSUSE Tumbleweed, spark-shell on desktop
  installs polkit: the firewall and network pages need it, and a
  minimal install may lack it.
- On Arch, spark-shell on desktop names pipewire-jack, so pacman no
  longer asks which provider of jack to take. Where jack2 is already
  installed it stays, and a row says how to replace it.

## v0.220

- On Void and openSUSE Tumbleweed, when the package manager says the
  system must be upgraded before a package can go in, spark-shell on
  asks, then runs the system's own upgrade, which asks its own
  question. It is not offered under --yes, with no terminal, or after
  spark-shell update: the row says how to get the offer.
- A package install that fails names the packages and the package
  manager's own reason, then the next step. On Fedora the row no longer
  suggests an upgrade: dnf gives no sign that one is needed.

## v0.219.28

- The on-screen keyboard shows capitals under Shift or Caps, and a
  key's shifted sign under Shift.
- Notifications: "dismiss all" under two or more open cards clears
  them at once, by click, tap or the keys.
- `spark-shell desktop home PAGE` with home open waits for home to go
  there, and says so and fails when it does not.

## v0.219.27

- In home's window, Up on a question lights its verb, as the keys
  promise; Enter alone still keeps working.

## v0.219.26

- spark-shell starts every Python program of its own isolated
  (python3 -I): Python's path variables and your own site-packages
  no longer reach its code.

## v0.219.25

- `spark-shell on` shows what it can set up as numbered rows, each
  kept or dropped: the terminal, the desktop, the login screen, quiet
  boot and voice input; the local AI, its voice, the browser and mail
  are rows that cannot be had yet. A number and Enter changes a row,
  Enter alone goes to the question. Under the rows: the download, one
  password (sudo) and the way back.
- On a new machine, a plain `spark-shell on` answered Enter and y now
  sets up the desktop, the login screen and quiet boot. On a machine
  set up before, the rows start from its config, and Enter and y
  change nothing. `spark-shell on --yes` is as it was.
- Before the rows, a clean clone moves to the newest release signed
  by a key in its `allowed-signers` and names that key's fingerprint.
  A clone with changes or commits of its own, or no network, stays as
  it is, in one line.
- The run says each step ("step 2 of 5: the terminal"), ends with one
  line of what was set up and the one next step, and offers to
  restart when the login screen was set up and nobody else is logged
  in.
- `spark-shell off` also puts `VOICE` back to its default.
- `spark-shell off` also takes the desktop and the quiet login out of
  the config (`DESKTOP=none`, `QUIET_LOGIN=no`), as it did the login
  screen and quiet boot. A later `spark-shell on` sets up the terminal
  alone until you ask for more. `spark-shell off --dry-run` shows each
  as a row.
- `spark-shell on desktop` does every step that needs sudo, the login
  screen and quiet boot last of them, before it downloads the search
  model and the voice models. A slow or failed download no longer
  delays or touches how the machine starts.

## v0.219.24

- A tap or click on home's three bars goes to home's first page from
  any page; there it clears the search.
- Settings' last group is headed general, not spark.
- Apps a package pulls in that no one opens, such as qv4l2, start
  hidden in home's apps.
- The memory guard's log now keeps a line each time it stops a
  program: the time, the program and the memory available then.

## v0.219.23

- `spark-shell on desktop` does every step that needs sudo, the login
  screen and quiet boot last of them, before it downloads the search
  model and the voice models. A slow or failed download no longer
  delays or touches how the machine starts.
- After a compositor that crashed, the bar, the window buttons and the
  clipboard's keeper stop at once; they tried to start again five
  times with nothing to draw on.

## v0.219.22

- At the battery's last level, 3 percent or above where upower acts,
  a card counts down one minute and the machine then shuts down
  cleanly. Plugging in or cancel on the card keeps it on. The power
  page turns the warning and the shut down on or off.

## v0.219.21

- A program that plays a video can now hold the idle screen and the
  lock for as long as it plays (it asks the session's screen saver
  name, as Firefox does). spark-shell desktop hold and check say who
  holds. Locking by key or from power always works.

## v0.219.20

- spark-shell's own notifications take the place of the one before
  of the same kind, as they were meant to: the memory guard's cards
  no longer pile up on the screen. Another app's cards are left alone.
- `spark-shell off` also takes the desktop and the quiet login out of
  the config (`DESKTOP=none`, `QUIET_LOGIN=no`), as it did the login
  screen and quiet boot. A later `spark-shell on` sets up the terminal
  alone until you ask for more. `spark-shell off --dry-run` shows each
  as a row.

## v0.219.19

- A low battery warning: one notification when the battery falls to
  15 percent, with the time left, and one more at 5 percent that
  stays until dismissed and shows under do not disturb. Never while
  it charges or for a mouse. BATTERY_WARNING=no in the config turns
  it off.

## v0.219.18

- Touch in home: a finger on a field that is not a password brings
  the docked on-screen keyboard, and home moves and shrinks to stay
  above it; the keyboard goes with home, and home gets its size back
  unless you moved it. A password field keeps its keypad. Below home,
  the path line starts with a way back, and its taps and the key chips
  are a thumb's size.
- The on-screen keyboard shows at once: Super+k and the bar's button
  could show nothing until something else moved.
- The on-screen keyboard's word keys (esc, tab, shift, space) are
  drawn in the text's ink, as letters are: under a dark theme they
  could not be read.
- A page slow to start at login is waited for once more, and a page
  that stops says so on its own page, not on another.
- The calculator rounds a product of two long numbers instead of
  saying it has more than 30 digits.
- The on-screen keyboard starts on Ubuntu 24.04, where it could stay
  hidden.
- The system page says the machine's memory and what the firmware
  sets aside for its GPU: "128 GB memory, 32 GB of it set aside for
  the GPU", where it said 94 GB.
- A change of theme, wallpaper, text size or face made from home says
  when the login screen keeps its old look, and what to run; before,
  it kept the old look and said nothing.

## v0.219.17

- A finger on a window's title works its buttons, close, minimize,
  fill and float, as a click does.
- The pad calls home's window home, and says its words in Spanish and
  Portuguese.
- On macOS the software page waits on Homebrew 20 seconds at most,
  then says it did not answer, where it waited with no limit.
- micro, spark-shell's editor, wears the theme: on gives it a color
  scheme of the terminal's own colors, where you have none of your
  own, and off takes it back.

## v0.219.16

- A program opened from home that shows no window at once gets a
  quiet card until its first window, says so if it fails first, and
  says it is still starting after two minutes.
- The desktop's first terminal is a terminal like any other. Closing
  it, or typing exit in it, closes it and no longer logs you out.
  Super+Shift+e and the power page log out, and both ask first. It
  takes effect at your next login.
- An extract or a compress now always starts. Before, when the files
  page read the job's row at the very moment the job began, the job
  gave up without a word, and ten seconds later its row said it had
  ended without finishing.

## v0.219.15

- Tests and CI only; nothing you see changes.

## v0.219.14

- In Spanish and Portuguese, the bar's arrange steps (pin, hide, show,
  move, gauge), the pad's and the window's refusals and the bar's
  workspace names say their words in your language.

## v0.219.13

- Before spark-shell on desktop asks to continue, it names every
  download besides the packages with its size (the fonts, the search
  model, the speech models, its own programs) and what they come to.
- Each download prints a row as it starts, so no step is silent for
  minutes.
- spark-shell on desktop ends with the next step in words: open a
  new shell, then log out and log in on the first console to start
  the desktop.

## v0.219.12

- A reminder of yours stays in the list until you say it is done,
  however late it is seen, and shows its day. One seen more than a day
  late rings once and says when it was due. Reminders from before this
  release that were never done come back in the list, with no sound.
- After a change of time zone the reminders show their new times at
  once, not the next day.

## v0.219.11

- When the lock cannot come up before the machine sleeps, the screens
  go dark and the lock comes first on waking. If it still cannot lock,
  a notification says so.

## v0.219.10

- An update now restarts an older notifications server when nothing is
  on the screen; with notices showing, or a server from before this
  change, the update says the next login restarts it.

## v0.219.9

- A fresh machine can write a note: micro joins the terminal tools on
  every family (micro-editor on openSUSE), and a note opens in micro,
  then nano, then vi when EDITOR names none. With no editor at all, a
  new note makes no empty file and says that spark-shell on installs
  micro. A machine with EDITOR set opens notes as before.

## v0.219.8

- Wi-Fi no longer shows "wifi stopped: it did not answer" at a cold
  login: each page answers home's first question before its slow
  work, and Wi-Fi and the VPN start watching the network at their first
  read. The bar's Wi-Fi level reads NetworkManager's own number where
  iw and the kernel's list say none (a minimal Arch showed 0 bars). A
  network the page cannot join says why: no name, not an access point,
  enterprise, unsupported security, or not ready to join.

## v0.219.7

- The notifications' own steps reach a server started before an
  update, until the next login restarts it; a step that reaches no
  server says so.

## v0.219.6

- The first prompt of a new shell no longer shows a failure when you
  have no ~/.config/spark-shell/rc of your own.

## v0.219.5

- The README says how to go back to an earlier release: check out its
  tag and run spark-shell on from it. Your settings stay as they are.

## v0.219.4

- spark-shell off takes the login screen and the quiet boot out of
  your config too, so a later spark-shell on does not bring them
  back.
- spark-shell off desktop takes the login screen off with the
  desktop: it no longer leaves a login screen for a desktop that is
  off.
- spark-shell on names a login screen or a quiet boot your config
  holds before it asks to continue.

## v0.219.3

- spark-shell off stops dictation that is listening, as off desktop
  does.
- off --dry-run and off desktop --dry-run list every step the real run
  takes.
- A part of the desktop that setup fetched and could not put in place
  is said, with the step to take; it was said installed.
- A layout is saved whole or not at all: a save that fails midway
  leaves the layout as it was.

## v0.219.2

- The notifications' own interface answers under its own name,
  ai.forgewright.SparkShell.Notifications, and checks its callers.

## v0.219.1

- The memory guard is started again when it ends by itself. When it
  cannot be kept running, a notification says so.

## v0.219

- `spark-shell theme check FILE` judges a theme file the way an install
  does and changes nothing: no theme is saved and the look stays.
- A theme file or a gallery picture is refused when its PNG does not
  hold the pixels its header says, before anything draws it.

## v0.218.2

- The battery shown is the machine's own: a mouse's or a keyboard's
  battery no longer stands in for it.
- spark-shell update --dry-run refuses a clone with changes of its own,
  as update does.
- spark-shell off hands back the spark-shell link in ~/.local/bin.

## v0.218.1

- When another part of the screen takes the keyboard while the bar has
  the keys, and does not give it back within a second, the bar lets the
  keys go as Escape does. Before, the line under the item stayed with
  no keyboard behind it.

## v0.218

- Home has a text size of its own. Settings > home > size, or
  spark-shell home size, sets it from 6 to 40; auto, the default,
  follows the text size. Home takes it the next time it opens.

## v0.217.4

- The lock before sleep is faster and tested. It comes up at once and
  no longer waits for a wallpaper to be converted; the first lock
  after a new JPEG wallpaper may show a plain background.

## v0.217.3

- After Ctrl+Z undoes a step, home says what it put back, such as
  "NAME is back", and holds no undo: a second Ctrl+Z does nothing.
  Before, a second Ctrl+Z put a restored file back in the trash, under
  a bare "undo" with no words.

## v0.217.2

- The bar shows the keys on its first item only once the keyboard has
  reached it. Before, the line under the menu could appear a moment
  early, and a key pressed in that moment was lost.

## v0.217.1

- Installing a theme file saves the theme in your themes and leaves
  the look as it is; choose the theme to use it. Only a person installs
  a theme file.

## v0.217

- The bar, home and the window pad each have a "show" row with the same
  two words: icons or names. A theme sets all three, and a row you
  change stays yours, with "the theme's" to follow the theme again.
  spark-shell bar show, home show and desktop pad show set them; bar
  labels, home icons and pad view still work in this release. Your
  earlier choices carry over. Run back on an older release, these three
  go back to their defaults.

## v0.216

- A sum typed on Home shows its answer as the first row before Enter:
  12*7, 15% of 80, (3 + 4) * 2, 2^10, sqrt 2. Enter copies it. The
  answer is exact for money (0.1 + 0.2 is 0.3), takes your language's
  decimal comma or point, and needs no model or network; a sum written
  wrong says why. The model's calc tool uses the same calculator.

## v0.215.1

- A provider now ends within a second of being told to stop while a
  call is running. Under bash a stop that arrived as the provider began
  waiting for its clock was acted on only at the clock's next tick, and
  a clock that had been suspended never ticked. A call also times out
  when its clock is suspended.

## v0.215

- A theme leaves the settings you made yourself: text labels, app icons,
  app spacing, the dialog's animation and the text size stay as you set
  them when you change themes. Their row in settings offers "the
  theme's" to follow the theme again, and Ctrl+Z puts yours back. The
  first theme change after this update keeps each of these that
  differs from what your theme gave, and names them.

## v0.214

- A moving wallpaper whose frame fails to reach one screen draws it
  again, where it used to freeze on that screen. After three failed
  frames in a row, that screen shows the theme's still picture, and the
  other screens play on.

## v0.213

- On the bar's settings page, a module's row has the action "its
  settings": F4, the actions or a right click open the page of that
  module's own settings, and Esc comes back to the row. The pad, the
  vitals and the on-screen keyboard have no settings of their own, so
  their rows have no such action.

## v0.212.1

- At the largest text sizes, home draws its page in a full-screen window
  instead of asking for a larger one: where the window cannot hold the
  size chosen, it draws at the largest size that fits.

## v0.212

- The bar and the pad take a finger on a touchscreen as they take the
  mouse, on every sway: a tap does what a click does, and a finger
  drags an icon on the pad or a module on the bar. A second finger, a
  touch the screen takes back, or a finger lifted on another icon acts
  on nothing.

- Super and the bar's key light the bar only once sway has given it
  the keyboard, so the bar never shows keys it does not have. When the
  keyboard does not come within five seconds, the bar gives the keys
  back and lights nothing.

- A mouse that leaves the bar while a finger is on it leaves nothing
  lit, and one that comes back is followed where it is.

## v0.211

- The pad's icons can be arranged: drag an icon, or press Shift and an
  arrow, and the others move aside. A drag from the pad's empty ground
  or its grip still moves or sizes the pad. An app can be pinned with p
  or a right click on its icon: pinned apps come first, stay on the pad
  with no window, drawn faded, and start with a click or Enter, as Home
  starts them. Pins are kept in WINPAD_PINS across a logout; an app
  that does not start says so on a card.

## v0.210

- Help opens on things to do: 36 common tasks in eight
  groups, each opening its page and showing its key where it is one
  key; then the checks, voice, the mouse and touch, and every key by
  subject last. Opened from a page with keys of its own, Help shows
  six of them first with a row to all of them. A key row opens the
  page its keys belong to; the general keys are shown as reference.

## v0.209

- In the trash, Space selects a file as in any folder. A selection
  there can be restored with one receipt and one undo, or deleted for
  good after one question that names the files and says it cannot be
  undone; F8 does the same. A file whose place is taken stays in the
  trash and is named; one gone meanwhile is counted as skipped. A row
  that cannot be selected now says so.

- An archive job's row shows only while it runs, in its own folder.
  When it ends, its receipt shows once on the status line, with undo
  for an extract or a compress; a stopped job says so. Records nobody
  saw are cleared after a day.

- Files home shows recent as one row, first among its folders, with
  how many files it holds; Enter opens them newest first, each with its
  folder, to select and act on as in any folder, and the trash stays in
  view. Recent and find no longer list a git repository's own data.

## v0.208

- Undo stands right after a receipt on the status line, where the eye
  is, in the terminal and in the window, with its key: "undo Ctrl+Z".
  A long receipt is cut so both stay in sight. Ctrl+Z runs the undo at
  hand anywhere in Home, never under an open question, and the key bar
  shows it too where it fits. Ctrl+Z can be rebound like any key.

## v0.207.1

- Signing in no longer flashes black between two wallpapers on a turned
  or second screen: each screen's own picture is drawn in the first
  frame.
- The console is cleared and its cursor hidden as the desktop starts, so
  its old text no longer shows at log out.

## v0.207

- The files page shows how to select: a Select chip with its key
  stands after Open in the key bar. A click or a tap on it selects the
  row lit. On the way up it stays in its place, dimmed. The terminal's
  key bar no longer lists the arrows, so every action still fits at 60
  cells.

## v0.206.3

- An archive job whose start time cannot be read for a moment is no
  longer taken for dead: its row keeps saying it runs, nothing it
  wrote is removed, and a stop then says to try again.

## v0.206.2

- On the Mac, stopping an archive job works from a shell of any time
  zone or language. Before, a stop from another zone found the job
  "ended" and left it running.

## v0.206.1

- Help says what Super+Ctrl+arrow does, in the README's words: it
  places the window at a half, a quarter, then on the pad. The key
  toward the pad's edge leads to it, the pad on top included.

## v0.206

- Extract and compress run in the background. The files page answers
  at once. The job's row shows how far it is, and Enter on it stops
  it. A stopped or failed job leaves nothing half written. Its finished
  row keeps the undo until you send it away. If home is closed, a
  notification says how it ended. One job runs at a time, and the next
  waits its turn. Logging out stops a job and removes what it wrote.

## v0.205.7

- A sound's picture stopped the moment it starts no longer leaves its
  folder in the temp folder, or its drawing running with nothing to
  end it.

## v0.205.6

- A page of home no longer comes back empty now and then on macOS: a
  signal while the page opened its input stopped it with no answer.

## v0.205.5

- Extracting an archive whose size is not known first, such as a .gz
  or a .tar.xz, stops before the disk is full and removes what it
  wrote. An extract or a zip that was killed no longer leaves a hidden
  part file behind for good: the next one in that folder clears it a
  day later.

## v0.205.4

- A screensaver name in your config that no saver takes no longer
  stops theme's verbs: they use the clock, say so once, and theme saver
  sets it again. Other verbs still name the bad line and stop.

## v0.205.3

- The text size and the bar size show their sample sizes in every
  language, not only in English. Elsewhere they drew a gauge.

## v0.205.2

- A sound's picture being drawn, and the wait that puts full screen
  back after a video, keep none of the open files of the page that
  started them. They kept two for as long as they ran.

## v0.205.1

- A bar size you set no longer changes the windows' titles and their
  buttons. They keep the text size. The pad follows the bar while it
  sits on the bar, and takes the titles' size at an edge of its own.

## v0.205

- Help (F1) is one page: the keys of the page you came from first, then
  every key as you have bound it, voice, the mouse and touch, eight
  common tasks and six checks that each open their page, and the
  README. Typing filters all of it, and nothing leaves the machine.
  Esc goes back to exactly where you were.

## v0.204

- The bar shows the processor's heat as measured: 105 stays 105, in
  red, and below zero keeps its minus. Only the gauge stops at full. A
  sensor that says something unreadable shows no heat at all.

## v0.203.2

- Your themes in home has a row back to no theme, the terminal's
  default colors, checked when it is the one in use.
- Going back to no theme takes the theme's picture with it, for the
  plain background. A picture or a color you chose stays.

## v0.203.1

- A sound's picture still being drawn when its file's page closes stops
  at once; it ran on unseen for up to five minutes. A program that reads
  a file for its preview keeps none of the open files of what started
  it.

## v0.203

- The on-screen keyboard is laid out like a real one: a 65% on a
  landscape screen at a real key's size, and a 60% on a portrait
  screen, as large as fits. The size comes from the screen's own
  measurements, so a key is the same size on any screen.
- Shift and caps work as on a real keyboard, and each key shows its
  shifted symbol. Fn gives the keys a small keyboard lacks: the arrows,
  home, end, page up and down, delete and the backtick.
- When its screen goes, the keyboard moves to the next one and is laid
  out for it.

## v0.202.2

- A notification brought back from the list shows without its buttons,
  and its app is told it closed only once. An app can no longer replace
  or close another app's notification.

## v0.202.1

- What a page or a key leaves running, such as the bar or a browser,
  starts apart from the call that started it and keeps none of its
  open files.

## v0.202

- An on-screen keyboard docks at the screen's foot and types into the
  app in focus, with A2's keys and a row of Esc, Tab, Ctrl, Alt and the
  arrows. Windows shrink above it; nothing is covered.
- Super+k shows and hides it, in place of focus up, which Super+Up
  still does. Where a touchscreen is, the bar has its button; the
  keyboard page has a row, and `keyboard_screen` shows or hides it.
- It keeps nothing typed and runs only while it shows. The lock, the
  login screen and the dialog keep their own keypad for passwords.

## v0.201.1

- The memory guard keeps its own code in memory on machines with a
  small lock limit, so it is ready to act when memory runs short.

## v0.201

- Memory guard: when memory is about to run out, spark-shell stops one
  of your programs, never the desktop, and a notification says which.
  It is on by default; the last row of system > running turns it off.

## v0.200.3

- On Debian 13, terminals no longer print "bash: PROMPT_COMMAND:
  syntax error" at every prompt.

## v0.200.2

- After you sign in, the login screen no longer sometimes shows "a
  session is already scheduled". The dialog and the login screen no
  longer crash now and then as they close.

## v0.200.1

- Dictation types nothing more once its window loses the focus or
  closes: no word, correction or suffix lands in another window.

## v0.200

- Clipboard history: Super+Shift+V opens the last 50 texts you copied.
  Type to filter, Enter copies one back, Delete removes one, and
  clear history empties it; undo puts them back. It is off until you
  turn it on in settings > home.
- A password manager's copy is never kept, nor one over 64 KB, and no
  model sees the history. Turning it off, and `spark-shell off desktop`,
  delete it.

## v0.199

- An encrypted USB drive unlocks on the storage page with its
  passphrase, then mounts. A person types it; it goes only to UDisks,
  never to the model, a file or a log. Lock and eject lock it again.
- Storage shows the disks inside and their partitions, to look at only.
- The first eject after a boot no longer fails when UDisks has not
  started yet.

## v0.198

- The lock shows the wallpaper with every theme. A JPEG picture left it
  black but for its sign: Atlas Awakening, The Sounding Gate, Mars
  Conquest, The Pilgrim's Vow, The Late Edition and themes of your own.
- A new account made in Accounts signs in to the desktop. It starts
  from your install at the same release. Before, it signed in to a
  plain shell.
- The idle clock over the art takes a new theme's colors when the theme
  changes while it shows.
- A lock or idle screen that closes mid-check no longer prints "No such
  file" into a receipt (#93).

## v0.197

- The keyboard layout chosen with Super+Ctrl+space, the bar or the
  keyboard page is kept: it is back after a restart, and a keyboard
  plugged in later starts on it.
- A compose key works: choosing one beside a Caps Lock setting was
  refused, and the login lost it.
- The touchpad's right click set back to standard takes effect at once,
  not at the next login.
- An open keyboard, mouse, touchpad or display page shows a device
  plugged in or out within a second.

## v0.196

- A document takes every sheet in the scanner's feeder, else the page
  on the glass, and one press still makes a whole PDF.
- Add a page, under the scanner, puts the next pages in the same PDF.
  Save ends it; throw the pages away moves it to the trash.
- A photo can be a PNG: the photo row's step, scan as PNG. Enter still
  scans a JPEG.
- A cancelled scan leaves the document as it was before that press.
  A feeder run that meets the step's time limit keeps its whole pages
  and says where it stopped.
- Every file is read back before its receipt: a PDF's pages are counted,
  a JPEG and a PNG are checked from start to end.

## v0.195.1

- The bar, the pad and the dialog take serde_json 1.0.157, for two
  advisories on reading JSON: `RUSTSEC-2026-0649` and `RUSTSEC-2026-0650`.

## v0.195

- Brazilian Portuguese: choose it in settings > language & region, or
  start with a pt_BR locale. Every page, the bar and the login
  screen speak it, with its dates, decimal comma and plurals.
- A locale's region comes first: pt_BR.UTF-8 reads Brazilian Portuguese,
  and es_MX.UTF-8 still reads Spanish.
- A typed yes can be "sim", and a Bluetooth pairing takes the Portuguese
  no as a no.

## v0.194

- Files shows what an archive holds, as a folder's page does: its files
  by kind, the newest and the largest, and its size unpacked. Zip, tar,
  gz, bz2 and xz always; zst with Python 3.14 or bsdtar; 7z and rar with
  bsdtar.
- Enter extracts an archive beside it, into a folder named after it. One
  folder or file at the top lands as it is. A name taken gets " 2". The
  receipt says where, and undo moves what was made to the trash. F4
  still opens it in an app.
- Compress (Alt+F5) is the last step of a file, a folder or a selection.
  One item makes NAME.zip; several make the folder's name .zip.
- With two panes, extract and compress land in the other pane, and the
  receipt names that folder.
- An archive is refused whole, nothing made, when a name leaves its
  folder, a link points outside it, it has a password, or it unpacks past
  100 times its size and 1 GB. Nothing is overwritten.

## v0.193

- Each setting has one page. Theme keeps the look: wallpaper,
  screensaver, fonts and icons, interface, colors and your themes.
  Display keeps the screens, brightness, idle and lock. Bar keeps the
  bar and the pad. Home is a new page for home's apps, search and the
  composer.
- The screensaver moved from display to theme, on its own page, with
  the clock over the art beside it.
- Bar: size, workspaces, text labels, system tray and motion under one
  heading, then the modules. The pad's place, width, height, view and
  band are rows of its own group.
- Home: app icons, app spacing, search by meaning, attach, file types,
  model and talk. A change shows in an open dialog at once. Where spark
  is missing, its rows are muted and a line says why.
- Talk is a row of home now, not of Settings, and its page is named
  talk. Settings has no wallpaper entry; theme's page holds it.
- New verbs: spark-shell theme saver, bar size, bar labels, bar motion
  and home. The old ones (theme glyphs, theme icons, theme spacing, bar
  text, desktop display saver) still work for one update and name the
  new verb. Config keys are unchanged.

## v0.192.5

- Screen readers and the MCP read each screen's brightness by its own
  level. Before, every screen's said the focused screen's.

## v0.192.4

- A language chosen in home takes effect at once: home, the bar and every
  open page switch to it without a reopen.
- Home's lines for files, power, the screens and the last check say the
  new language too, and the files line counts a new file without a reopen.

## v0.192.3

- A printer's paper size, paper type and color show the one in use and
  open their choices as a list again. They stood blank and took no key
  when one choice was longer than 12 letters, such as "photo, glossy"
  or "grayscale, 16 bit". The row shows a name past 16 letters with an
  ellipsis; its list shows it whole.

## v0.192.2

- A list or a file view that is slow to load is asked for once more before
  the dialog gives up. The system page no longer stays empty after one slow
  read.

## v0.192.1

- Connecting a saved Wi-Fi network while another one is in use waits for
  NetworkManager to finish the switch. Under NetworkManager it could say
  "native readback was unavailable" at once while the switch went on.

## v0.192

- The bar has a grip, the pad's thin line, before every group. Drag it
  to move the whole group; the clock's group stays at the end.
- Tighter spacing: two cells between the modules of a group, three
  between groups.
- A number takes three cells, read from the left; at 100 the percent
  sign gives way. A pinned level with no device shows an empty gauge
  and a dash.
- On a narrow bar, what plays hides its title first and keeps play and
  pause; the title takes 16 cells. Gauges leave before numbers.
- New default order: what plays, network, brightness, sound, vitals,
  then the keyboard and the battery beside the clock and the
  notifications. A saved order keeps its arrangement; the keyboard and
  the battery move beside the clock.
- Each screen's bar shows and sets that screen's own brightness.

## v0.191.2

- Pictures open in home's view, with zoom and drag, wherever you
  open one: xdg-open in a terminal, another app, or Enter in Files.
  Before, a picture opened in the browser or in nothing. A picture app
  you chose in ~/.config/mimeapps.list still wins. SVG, video and other
  files keep their apps.
- A picture outside your home and drives opens home, which says why
  it cannot show it.

## v0.191.1

- Home no longer says "scanners stopped: it did not answer" after five
  minutes. Listing scanners can take 8 seconds and the dialog waits 5
  for a place to start, so scanners now start at once and their count
  comes with the rows.

## v0.191

- Spark-shell speaks Spanish, the first language. Choose English, Spanish
  or the system's in settings > language & region.
- The language follows `SPARK_LANG`, then `LANG_UI` in the config, then
  `LC_ALL`, `LC_MESSAGES`, `LANGUAGE` and `LANG`. No system locale is needed.
- Every on-screen word goes through the catalog: home, settings, the dialog,
  the bar, the lock card, files, system, help and about.
- Numbers use the decimal comma, and dates and clocks use the language's
  month and weekday names.
- In Spanish, a yes question also takes "si", with or without the accent.
- A language is one gettext file, `lang/es.po`, with English as the key. CI
  runs `test/lang_test.py`, which checks every message and placeholder;
  `test/lang_leaks.py` lists any English left on a page in Spanish.

## v0.190

- Title bars are neutral: every band is the panel's gray, and the
  window with the focus is a step lighter with a brighter title. Its
  close, minimize and maximize buttons keep their colors; the others
  gray out, as macOS and GNOME do. No accent around windows.
- Every place opens with its first row lit, as home does: Enter opens
  it at once. Typing still searches, Up still recalls, Down hands the
  keys to the list.
- A page in full screen wraps its lines to the window, at most 90
  characters, instead of cutting them at 640 pixels.
- Settings show an amount as the glyph family's gauge, filled to the
  value, with the value after it: speed, scroll speed, repeat delay and
  rate, brightness, idle and lock, scale, transparency, workspaces. A
  tap anywhere on the gauge sets it, and a drag follows the finger.
- A setting of names that does not fit its row shows the one in use
  and an arrow. Enter or a tap opens the names as a list, the one in
  use with the family's dot, as sound's outputs; a pick comes back and
  sets it. Gone: back, next, slower, faster.
- A setting's row is 44 pixels tall at least, whatever the text size.
- Screens go by maker and model, as macOS and GNOME name them; two
  alike are numbered (Lenovo T24i-30 (1), (2)).
- Plainer words: "wi-fi is not available: no service is running" and
  the same for bluetooth; a fresh keyboard says "us (default)"; the
  workspace you are on says "current"; the firewall row says "set up"
  or "not set up"; full-screen files call ~ the home folder.

## v0.189

- The printers page adds a printer: one CUPS finds on the network,
  listed once however many ways it answers, or one typed by its name or
  address. A printer that speaks IPP Everywhere needs no driver; any
  other takes an installed driver that names its model. No printer is
  shared.
- Each printer opens a page of its own: the default, a test page, pause
  and resume, paper size, source and type, two-sided, color, quality,
  its jobs to cancel, and remove. The settings are yours alone, kept by
  CUPS for your account, and undo puts the last one back.
- A printer's line says what it reports, such as out of paper, ink low
  or a jam, and one stopped by a fault is no longer called ready.
- Adding a printer, removing one and a test page ask your approval.
  Where CUPS lets only its administrators add or remove printers, the
  page says so: the lpadmin group on most systems.
- `spark-shell panel printers add ADDRESS`, `option`, `test`, `remove`
  and `find` do the same in a terminal.

## v0.188.1

- The progress indicator shows for every slow wait. System > space stood
  blank with none, and System > software showed it late: the dialog drew
  it only when something else changed on screen. A place's rows and a
  running step had the same gap.

## v0.188

- Settings has a scanners page: scan a document or a photo on any
  scanner SANE finds, a network one through sane-airscan. A document is
  gray at 300 dpi to a PDF in documents/scans, a photo color at 300 dpi
  to a JPEG in pictures/scans, each named by the time as a screenshot
  is.
- A scan cut short leaves no file. A model can ask for a scan, and a
  person allows each one, since it reads whatever page is on the glass.
- The PDF is written around the gray JPEG SANE gives: scanimage's own
  PDF calls a gray page color, and viewers draw it three times.
- Settings lists printers too, beside scanners under devices.
- `spark-shell panel scanners` lists them, and `document SCANNER` or
  `photo SCANNER` after it scans from a terminal.
- spark-shell on desktop installs SANE's scanimage and sane-airscan;
  `spark-shell update` on a desktop adds them.

## v0.187.1

- The bar's menu icon is the size of its other icons: three 2 px bars
  in a 16 px square, not 24 by 28. A minimized home's badge moves with
  it to the smaller icon's top right.
- Home puts help and power in a group of their own, with the same gap
  above them as the one between calendar and settings.

## v0.187

- The bar's left end is a menu icon, three bars, where spark's sign
  stood: no brand on screen. A click opens home, as before. Sway's own
  bar shows the same three bars.
- A minimized home goes to the menu icon and wears the pad's count
  badge. That badge, here and on the pad, sits on a disc of the bar's
  ground so its digit reads.
- A bar dragged to another edge shows the pad's thin 1 px edge.
- The bar keeps 5 workspace places by default, empty or not. Bar
  settings sets 1 to 10, and so does `spark-shell bar workspaces COUNT`
  or BAR_WORKSPACES in the config. A workspace past the count has a
  place while it is there.
- Home's places, settings, system, power and files show an icon before
  each row's name: muted at rest, in the accent on the lit row. Where a
  theme's accent is too faint on the lit row, as on Rose Pine Dawn, the
  icon takes a darker accent that reads.
- Files pick their icon by kind: folders, archives, links, pictures,
  sound, video, documents, slides, spreadsheets, PDF, Markdown, JSON
  and code. Network drives show a share; other drives a disk.
- Home's line starts with the menu's three bars, not spark's sign.

## v0.186

- A finger's tap on any line of the dialog brings its keypad: a request,
  an address, a name, a pairing code, not only a password. A mouse's
  click brings it for a password, as before, and now for a pairing's PIN
  or passkey, which opens on the digits.
- A tap anywhere off the line and the keypad puts it away, and each
  question starts without it. A press between two keys no longer reaches
  the row hidden under the keypad.

## v0.185

- The dialog shows every wait in one place: the action's name and the
  moving bar at the top right, over the line, once the wait passes a
  third of a second. That covers opening an app, copying, moving or
  trashing files with the count, a page or a waveform on its way, a
  step running, a place or folder loading, and spark thinking or
  loading its model. Only spark showed the bar there before; the rest
  wrote in the status row, or showed nothing.
- The status row says results alone: receipts, notes and the selected
  row's line.
- A long name is cut in its middle, so a file's type and a batch's
  count stay.

## v0.184

- Wi-Fi works again where wpa_supplicant runs the radio, as on a stock
  Void machine: the networks in reach, join, a hidden network,
  disconnect and forget. From v0.179 to v0.183 the page said "the native
  Wi-Fi service is unavailable" there.
- The Wi-Fi page has one row a network, as other desktops do: the one
  in use, the saved ones in reach, then the others by signal. A network
  with several access points is one row. A saved network out of reach
  comes last and keeps connect and forget.
- The Wi-Fi page asks for a scan when it opens, says "looking for
  networks" until the first results are in, and lists them within about
  a second of the scan's end.
- Two networks of one name and different security are two rows: a saved
  network with a key no longer stands for an open one of its name. An
  access point that hides its name is not listed; "join a hidden
  network" takes the name.
- A connect or a join that is cancelled, or runs out of time, puts back
  what it changed: the other saved networks are enabled again and a
  network half joined is removed.
- A wrong Wi-Fi password is told for what it is, on every Wi-Fi
  service: "the network did not accept the connection (check its
  password)". Under NetworkManager the join waited 25 seconds, said
  "not confirmed" and left a profile with the wrong key, since v0.179.
  It now ends when NetworkManager gives the network up, about 5
  seconds on most networks, and takes its profile back. A saved network
  that no longer connects, as after a router's password changed, is
  told the same way under NetworkManager and iwd. A join the service
  does not allow this account says that. A failed join says "the
  previous connection was restored" only where one was in use; it said
  so after a first join too.
- A join's password prompt names its network: "the password for NAME,
  not shown". It said "the password, not shown" over a list whose lit
  row could be another network's.
- Disconnect works again under NetworkManager. From v0.179 to v0.183
  the Wi-Fi page answered "the native Wi-Fi service did not confirm the
  request" and the network stayed in use.
- Connecting to a network or a Bluetooth device, disconnecting,
  Bluetooth power and a drive's mount, open and eject run when you pick
  them, as before v0.179. Since then each opened a question first, and
  a join opened it after its password. A network drive's connect,
  disconnect and connect at login run the same way. A step spark plans
  for them still asks, also when another line of its plan is edited
  first.
- Where wpa_supplicant runs the radio, a network you join is saved with
  its key closed to other accounts. wpa_supplicant writes its file again
  under its own umask, so a save can leave the file of Wi-Fi keys
  readable by every account, as a save by wpa_cli or by v0.178 does.
  `spark-shell on` now gives /etc/wpa_supplicant a default ACL that
  keeps a new file there to root. Until it has, a joined or forgotten
  network lasts until wpa_supplicant restarts, and the page says so.
  `spark-shell check` has a wifi row that says which holds. It names a
  file every account can already read and one left beside it that a
  save would open, and says where wpa_supplicant's file takes no
  changes or its process is hidden from this account.
- Under NetworkManager, a network joined from the page reconnects by
  itself and roams between its access points. Since v0.179 it was saved
  with autoconnect off and tied to one access point.
- Where no Wi-Fi service answers, the page says so and names the three
  it works with. Where wpa_supplicant keeps Wi-Fi to a group the account
  is not in, the page says that and names the group. It said "no tool
  answers for wi-fi (nmcli, iwctl or wpa_cli)".
- The firewall page reads on a machine without logind, such as Void
  with seatd, and on Debian. It showed one line there. It says on or
  off, the default traffic, a row a rule and add a rule. What is not set
  up is said, with a row that opens System's check to set it up.
- A wired or Wi-Fi connection's settings show what the interface holds
  now, for IPv4 and IPv6: the address, the gateway and DNS, whoever runs
  the network. A fixed address, automatic and DNS are offered only where
  the change can be made. Elsewhere the page ends with one line that
  says why, as where dhcpcd 10.5 runs the network on Void; v0.181 showed
  three rows that refused. Under NetworkManager with nothing connected
  the line is "no connection is in use".
- VPN is listed only where NetworkManager runs the network, since its
  profiles are NetworkManager's. Elsewhere it was one line, "native VPN
  manager unavailable"; `spark-shell dialog vpn` now says why in one
  line. Its page says connected or not connected, and a profile's row
  shows its name and kind without its long id.
- Where polkit's rules folder is closed to other accounts, as on Void
  and Arch, `spark-shell on` no longer writes the drives' rule again at
  every run or over one its admin changed, and `spark-shell off` removes
  the rule it wrote. Off used to drop its record and leave the rule; a
  rule left that way is taken as spark-shell's own again at the next on.
- Debian: Wi-Fi and the firewall find their tools in /usr/sbin.

## v0.183

- Storage connects network drives: an SMB share or an NFS export, by an
  address such as smb://server/share, \\server\share or
  nfs://server/path. A server alone names its shares. The password goes
  to the keyring through gvfs, as in GNOME Files, and never to a file.
- A connected share opens in files and is listed among its drives. A
  saved share connects again with one click, or at each login when asked;
  at login it tries again for a minute while the network comes up. Each
  step's undo puts the share back as it was: saved or not, connected or
  not.
- A drive whose label has a comma, a quote or a semicolon opens in files.
  It was only said where it is.
- `spark-shell desktop storage connect`, `disconnect`, `forget` and
  `login` do the same in a terminal, asking for the password there.
- spark-shell on desktop installs gvfs with its SMB and NFS backends.

## v0.182

- System's pages (check, updates, space, running, software, details)
  use home's rows in a window, and full screen the three panes of the
  menu: the list from the left edge, the lit row's page, its actions.
  They were a tight table, in a column of its own full screen. A label
  is small and its value full size, a heading is in the accent, and the
  lit row spans the list.
- Updates shows the versions first, then update spark-shell and update
  system.
- Running shows each program's memory and process count, whatever the
  window's size; a long name ends in an ellipsis.
- A copy with no release tag says "no release named" for its version,
  not a bare "v".
- Key chips have an edge at 3:1 contrast or more against what they sit
  on, in every theme, dark and light, as the web's accessibility
  guidelines ask of a control's edge.
- Power groups its rows as session (lock, log out) and system (suspend,
  restart, shut down), as KDE Plasma does. Log out, restart and shut
  down name the windows they close.
- In power, F11 restarts and F12 shuts down, each asking first. Log out
  shows Super+Shift+e, and that key now logs out through spark-shell,
  falling back to sway's exit.
- A window's "capture this window" shows its key, Super+Print.
- About says "a minimal desktop for Linux".
- The login card's switch key shows both arrows, left and right.

## v0.181

- A touchscreen or a pen tablet can be put on one screen, from the
  display page or `spark-shell desktop touch`, and it turns with that
  screen. The choice stays for the next login and the login screen, and
  undo puts it back. Automatic, the default, is sway's own choice: a
  built-in one on the built-in screen, any other across all the screens.
- A screen named wrong in `spark-shell desktop screen` is said, not a
  silent exit.
- Home lists wired networking beside Wi-Fi. It opened only from the bar.
- A wired or Wi-Fi connection offers its settings only where
  NetworkManager or dhcpcd can show them. Without either, as on a Void
  machine running dhcpcd without its control socket, the section keeps its
  address, speed, gateway and name server and no longer opens onto two
  errors.
- System > Software lists the packages on Void again. Reading 733
  packages took 22 s, past the dialog's wait; it takes half a second.

## v0.180

- The sound page lists every output and input a sound card offers, not
  only those of the profile in use: each screen's speakers over HDMI or
  DisplayPort, headphones, a laptop's mic. Picking one switches the
  card's profile or port, as GNOME's sound settings do. Undo puts the
  card's profile back, and so does a pick whose port never comes up.
  Bluetooth headsets stay with WirePlumber, which takes the call profile
  while a program records.
- Outputs and inputs are named by their device and their port, such as
  a screen's model and its HDMI or DisplayPort port, so two screens of
  one model are told apart. The device's name alone picks a port where
  only one has it.
- A volume step up never lowers a level another mixer set above 100.
- Dummy Output, PipeWire's stand-in when no device is there, shows as no
  output found, in any language.
- The sound and microphone pages have louder and quieter, the steps of
  the volume keys, for a keyboard without them.
- Fedora and openSUSE install PipeWire's tools: the microphone's
  recording sign and a card's other ports need them.

## v0.179

- Screens sit edge to edge on every change and every plug: one turned
  off, unplugged, turned or resized leaves no gap, and one that comes
  back takes its place again. A watcher keeps them so while the desktop
  runs. Each set of screens keeps its own layout, so a change made while
  one is unplugged leaves its place for when it is back.
- A screen alone in its rows keeps its place along them: a laptop
  centered below a larger screen stays centered. Above and below put a
  screen right above or below the one named.
- Each screen has its own brightness: a laptop's through its backlight,
  the others through DDC/CI, each found by its port. The brightness keys
  and the bar set the screen in focus, or one that has brightness when
  it has none; the dialog has a row a screen.
- A screen can show another's picture, through wl-mirror (now installed
  with the desktop). It stops when either screen goes and starts again
  when both are back.
- The screen page sets the resolution and the refresh rate apart, and
  has switches for variable refresh rate and HDR where the screen has
  them.
- One writer for screens.conf; the older beside lines, the Python
  fallback for reading screens and the trial's own records are gone.
- pin-project-lite is 0.2.19 in the dialog, the bar, the pad and the
  wallpaper: crates.io yanked 0.2.17.
- Connectivity: an address, DNS, IPv6 and a LAN's settings through
  NetworkManager; Wi-Fi joins, hidden networks and saved profiles under
  NetworkManager, iwd and wpa_supplicant (its joins last for the session);
  Bluetooth connections; WireGuard and OpenVPN profiles, made or imported;
  and firewall rules on nftables. Each change is read back before it is
  reported, writes a receipt, and undo puts back only what spark-shell
  changed, keeping a later change made elsewhere.
- A change that needs the administrator asks through polkit for that
  change alone, and a model's call needs the person's consent at the
  terminal or in the dialog. The consent prompt names the row it comes
  from. Passwords and keys are typed by the person, never by the model.
- A firewall, VPN or address change made in the dialog asks for the
  administrator password at the terminal the dialog runs in, through
  polkit's own prompt. The dialog reads no keys while the prompt is up.
- Under dhcpcd 10.5.x an address change refuses (an upstream double
  free); older dhcpcd takes it. New network features need NetworkManager.
- On runit with elogind, the drives' polkit rule asks for the local,
  active session; with no logind it stays the desktop user's, as before.

## v0.178

- The login screen and the lock share one card: a band with the time,
  the account's name, the machine, the question and its field, and the
  keys. The login card is for the account that signed in last, and Tab
  types another. The account's PAM stack leads: the card asks what it
  asks (a password, a PIN, a verification code) and waits where it
  waits (a finger, a security key, a smart card), each with its sign.
  Esc cancels without starting a session. A paste never lands in a
  password or a hidden answer.
- The lock is spark-shell's own, on the compositor's session lock. At
  rest it shows the wallpaper and the lock's sign; a key or a touch
  brings the card. It says locked only once the compositor confirms,
  covers every screen and a screen plugged in later, and a lock that
  crashes leaves the session locked; Super+Escape brings a new one. PAM
  runs in a worker of its own, so a wait for a device ends with Esc.
  Unlocked by a finger or a key, the card asks once for the password
  that opens your passwords. The dialog's power step reports locked
  only when the lock is up. Under logind the desktop locks before the
  machine sleeps from its own watcher; under runit zzz's hook does.
  swaylock stays the fallback where the lock's PAM service is missing.
- spark-shell's own idle timers replace swayidle on the desktop and the
  login screen, and an app that inhibits idle holds them.
- Passwords: the standard keyring (gnome-keyring), opened by the login
  password and closed with the lock. Save, generate, copy, rename,
  change and remove saved passwords in the dialog; a copy clears after
  30 seconds, a clipboard history keeps none of it, and copied is said
  only once the clipboard holds it, on sway before 1.11 too. Every lock
  closes the passwords, swaylock's too. A model sees
  only whether the keyring is locked.
- Accounts: administrators add, promote, demote, disable, enable, reset
  and remove accounts, make and remove their own groups and put people
  in them or take them out, through one root helper with fixed
  operations and the administrator's password where sudo asks one. Only
  groups made there change. A new account or group never takes a name
  that rules of sudo, doas, polkit, udev or pam know, and a membership
  that changes what sudo allows is undone. The last administrator, the caller, signed-in accounts
  and system accounts stay, an account that may run every command as
  root is changed only by an administrator who may too, and a home
  folder kept after its account is removed becomes root's alone. Each
  account sets how far the AI acts for it: off, read only, or act with
  approval; an open dialog follows a change at once.
- A secure keyboard types passwords with a finger. On the login screen
  and the lock it comes on a touch, in its own panel at the screen's
  foot, and the card never moves for it; a PIN gets a number pad. The
  dialog takes a touchscreen as a pointer.
- cargo-deny-action is 2.1.5 and codeql-action 4.39.5.

## v0.177

- CLI plans retain typed arguments, validate the whole request and stop
  on the first execution failure. Optional desktop context no longer
  crowds out the user's request. Notes keep spaces and line breaks.
  Exact note filenames are checked without scanning unrelated notes.
- Protected MCP calls require one native authorization grant for their
  exact arguments. A client name cannot authorize a call. Credentials
  stay outside model discovery, command arguments and receipts.
  Undo journals cannot grant authority, and client file roots cannot
  expose hidden folders, internal state or the host programs.
- MCP providers negotiate their lifecycle, validate schemas, bound input
  and calls, report progress, cancel workers and release subscriptions.
  Subscriptions keep changes made just after acknowledgement and after
  later deliveries of the same state, including the running programs page.
  Queued input cannot delay cancellation, and native preflight shares the
  operation deadline. Display confirmations bind the exact trial; another
  mutation cannot implicitly approve it. Recursive file operations preserve
  the same private boundaries as direct reads. Later requests read fresh
  configuration, and CLI execution avoids presentation-only probes.
  Warm resource-read budgets measure initialized, successful requests;
  apps share one catalog snapshot per read and font probes avoid repeated
  name-conversion processes.
  Operation monitoring uses one transient ticker instead of starting a
  sleep process at every poll; Linux also reads its monotonic clock without
  a subshell, so waiting adds no process churn under load. Clock cleanup
  cannot wait indefinitely for a catchable shutdown signal.
- Audio, brightness, display and IPv4 settings verify native state and
  keep guarded recovery receipts. Undo preserves later changes; a failed
  undo stays available. Display trials retain retry controls after a failed
  answer, and timer expiry no longer claims unverified recovery. Keys, CLI
  and native controls share these paths.
- Concurrent mutations, interrupted writes and stale locks have
  regression coverage. Manual provider, planner and native audio proofs
  use isolated environments.

## v0.176.3

- Before the pad starts, a title shows close, minimize and fill. It no
  longer shows tile-or-float after fill, so the title does not move when
  the pad starts and draws that button at the right end.
- Home floats when it opens with the focus in a floating group, such as a
  floating window split with Super+v. It opened tiled inside the group.
- In the dialog, every row's options start at one column. A setting with a
  long name, such as app icons (the tray), puts it on two lines.
- A row with no value, such as new reminder, no longer pushes the values
  of the rows beside it to the right.
- A list moved to its selected row starts on a whole row, and keeps a gap
  above the message line under it.
- About and the clock settings are lists of rows like the other pages, and
  a wide window shows a page for the selected row.
- Settings shows idle and lock in minutes, as the display page does.
- A wide window shows the first app when none is selected. A note's page
  no longer shows text written for the model.
- Fewer cut words: shorter help rows, two lines for the gallery's
  description, a page's subtitle and the notes under power, and "no tool
  answers" on the wi-fi page. The screen map cuts a long screen name in
  its middle, so its number stays.
- The dialog is 0.176.3.
- CI runs the Arch suite on two runners, and the theme tests are two
  parts. Each part prints its time.

## v0.176.2

- Tile-or-float stands at the right end of every title, as far from the
  right border as close is from the left. The voice bars sit before it.
- The pad measures a title's character as sway draws it: in parts of a
  pixel on sway 1.10 and later, in whole pixels before. Measured rounded
  on a newer sway, a wide window's title ran past its band and sway cut
  its last button.
- The pad is 0.176.2.

## v0.176.1

- Home's bar page shows hidden, shown, pinned and gauge on every module with
  a level: brightness, microphone, volume, Wi-Fi signal, CPU, memory,
  temperature and disk. Since v0.171 those rows showed no options, as one
  of them, "pinned with gauge", was longer than a value may be.
- wi-fi and bluetooth start lowercase, like every other label.
- The bar page says wired network, now playing, and time and notifications
  for its group of the time.
- The dialog is 0.176.1.

## v0.176

- The bar can show CPU, memory, temperature and disk under power and
  health. They stay hidden until you show them in home's bar section.
  Pinned, each shows its number (temperature in Celsius), with a gauge or
  none, and a click opens home's system page.
- What started playing last takes the bar and the media keys. What played
  before keeps playing. Home's media page lists everything that plays or
  waits paused, each with its own play or pause.
- The bar's status loop and its helpers end within 2 seconds of the bar,
  whatever the bar is called.
- A mode's name, such as resize, no longer takes the space the pad needs on
  the bar.
- Every title has a tile-or-float button after fill. Its sign shows whether
  the window tiles or floats, and a click switches it.
- A floated window takes its own size, or the size it last floated at, as
  large as its screen allows, centered. A window tiled again goes back to
  the spot it left.
- Super+Ctrl+arrow on a tile leaves the other tiles where they stand, free,
  instead of under it.
- A pad on the bar no longer shows at the bottom middle at the first
  minimized window.
- The window keys answer in about half the time.
- Super+Shift+f fills the screen below the bar, or puts the window back, as
  the title's fill button does.
- A key you set in desktop-keys.json wins over a default on the same key,
  such as the new Super+Shift+f. That default is left unbound.
- Help lists the keys sway binds now, from your sway config and the files
  it includes. A key you rebind shows as rebound, and an action you unbind
  leaves Help. Its window keys match v0.175.
- Every menu, title, row, group and action in home starts lowercase. Names
  keep their case: Wi-Fi, Bluetooth, key names, apps, themes, files and the
  gallery's collections.
- Home and help use common terms: background, portrait screen, icon set,
  font, text labels, reset to default, voice input, screensaver,
  illustrations, animated wallpapers, includes and wallpaper per screen.
  The theme's type and glyphs page is fonts and icons, and the system place
  reads health check, disk usage, processes.
- Every settings row has an id of its own, so its words can change without
  breaking what finds it.
- The session no longer sets Firefox's title bar switch.
- The dialog, the bar and the pad are 0.176.0.

## v0.175

- Super+Ctrl+arrow follows one table for every place, read from the edge
  the pad stands at on that screen. Toward the pad, the half at that edge
  or either of its quarters goes to the pad in one press. A tile reads its
  own half: Up on a left tile gives its top left quarter.
- After a key minimizes a window, its entry on the pad has the keyboard.
  Enter, or Super+Ctrl+arrow away from the pad, brings it back with the
  keyboard. Arrows along the pad pick another entry.
- Esc on the pad gives the keyboard to the last window in sight. With every
  window on the pad, the pad keeps it. A click on any window takes the
  keyboard back, the window in focus included.
- Super+Ctrl+arrow twice quickly sends the window to the screen that way,
  at its place on the near side. A tiled window stays tiled, and one over
  the whole screen stays so. From the pad, the picked window comes back on
  that screen. Where a screen is that way, a single tap acts after 0.3 s.
- A held Super+Ctrl+arrow takes one step.
- Super+arrow moves the focus to the nearest window in sight that way,
  tiled or floating: from a floating half to the tile behind it, and back.
  A window covered whole, or on the pad, is passed over.
- In resize mode (Super+r), Left and Right move the divider between two
  tiles, whichever tile has the focus.
- A window placed from the tiling comes back from the pad at its place.
  With the pad set free, it tiles again, as before.
- The pad is 0.175.0.

## v0.174.3

- The home's read bar moves while its places come. It stood on its first
  cell.
- main runs no job twice: a commit that passed every job on its branch is
  green on main at once, so a fix reaches a release in one run.
- The bar's drive test waits a minute for the bar's first line, as a busy
  runner took more than the 30 seconds it had.
- The dialog is 0.174.3.

## v0.174.2

- Back on home from a place, the wheel up moves from the row you left. It
  did nothing until a turn down.
- What an empty line asks for stops before attach and talk, cut where it
  is longer. A note's text to append ran under them.
- The push gate's pty test keeps to a runtime folder of its own. It took
  the session's, and each push from the desktop gave the open home nord's
  colors and its tide animation.
- The dialog is 0.174.2.

## v0.174.1

- Wallpaper and screens has a Plain color row under the wallpaper: Enter
  opens the color picker on the color in use, else the theme's ground. It
  was only at the foot of the wallpaper list.
- Wallpaper and screens has a Picture or video row under Plain color: Enter
  opens your files on a picture or an MP4 video. A video's first frame is
  the still (the lock, the login screen, previews), and with Moving
  wallpaper on the video plays on every screen. A theme saved from it keeps
  the frame as its picture and the video as its loop.
- Full screen, a file pick keeps the frame: the list at the left, the file
  about to be picked in the page, and pick (or open, for a folder) at the
  right. It was a lone list. A row that picks a file says what it does and
  shows the picture in use.
- Moving or still is yours: a theme no longer turns the moving wallpaper
  on or off (The Pilgrim's Vow turned it on), and a saved theme no longer
  keeps it.
- Switching between moving and still no longer blinks: each screen keeps
  the still it shows. Drawn again, a turned or second screen showed a black
  frame.
- A loop is made at the lowest priority on half the cores: made with all
  of them, a theme's page and its picture did not come in time while a
  scene's loops were made.
- The dialog is 0.174.1.

## v0.174

- Every theme is three pictures, all different: one for a turned screen
  and two landscapes. A turned screen beside two others shows all three.
  Each of the 18 drawings has its own portrait and second landscape, each
  scene a second view of its world with its own moment, and Nightswim two
  new pictures in its style. `theme screens`, Wallpaper and screens and a
  theme's compositions say which one a screen shows.
- Amber Drizzle's helicopter flies nose first and climbs into the cloud.
  Signal Crossing has no vending machine, and its arm crosses the middle
  of the road. Every machine of Last Credit has its glow on the floor.
- Duckpond's duck and Last Ember's raccoon have their heads on their
  bodies. Coral Current's snail keeps off the starfish. Pigeon Post's
  pigeons are rock doves: a grey-blue body, a green and purple neck, barred
  wings.
- The gallery opens with its exhibitions. Phosphor Trace joins Chromatic
  Nocturnes and Yuzu Snow Surreal Imaginings; Landscape & Atmosphere is
  Far Horizons.
- In full screen every place shows its list, the lit row's page and its
  actions, as files does, the list and the actions each on a ground of
  their own. Notes shows the note, the calendar a month with its
  reminders, system a page for each row, power what a step closes,
  workspaces a map of the screens and their windows, help the key and its
  group, and a folder what it holds by kind, its newest and its largest
  files.
- A picture beside a list shows the dialog's bar while it comes, not the
  words Loading wallpaper.
- The dialog is 0.174.0.

## v0.173.1

- With a turned screen beside two landscape ones, the landscape screens
  show a work's first and second pictures. Atlas Awakening, Mars Conquest
  and The Sounding Gate showed the first on both, and a turned screen on
  the left took the first panel's place. The panels go to the landscape
  screens from the left, and a turned screen shows its portrait. `theme
  panel 2` is the second landscape screen.
- A turned screen and the lock show Nightswim whole, fitted. They showed
  the picture cropped, the moon cut at its edge.
- A drawing on a turned screen goes on above and below it. The lines of
  Ink Atlas, Phosphor Trace, Selenized and Rose Pine stopped at the edges
  of a band.
- The Late Edition's second picture moves on its screen when the moving
  wallpaper is on. A work whose first picture had no loop played none.
- `theme screens` names the theme's own picture a landscape screen shows.

## v0.173

- A plan waits as a whole: a rejected step leaves no other step ready
  to run. A new refusal clears an older staged proposal. A clarification
  from spark stays an answer instead of becoming an action to fill in.
- Output, microphone, app and window targets come from the current
  rows. A unique label can resolve to its native value; a missing or
  ambiguous one offers the current choices, even when the model guessed
  a valid name for words shared by several targets. Window labels and
  titles travel with their container IDs in the terminal planner's facts.
- A longer request naming an app goes through the tools planner when
  available, so other requested changes are not lost to the layout path.

- The dialog is 0.173.0.

## v0.172

- A color is picked. Enter on one of a theme's 20 colors, or on the
  wallpaper's plain color, opens a strip of swatches each for its hue,
  its shade and its strength, and the theme's other colors under them.
  The arrows or a click move, a sample shows the color where a terminal
  uses it, and its contrast with the ground is said. A value typed in the
  prompt is taken too: `#rrggbb`, `#rgb` or a color's name.
- A step that asks for a value says what it takes in the prompt, which
  holds the cursor, and Enter does it. The page behind stays as it is. A
  theme's name or a color left the prompt blank, and the first letter
  typed emptied the page as a search does.
- On a theme's page Enter applies it with no row lit, as the keys' line
  says. The page draws every row it lists: a click on Export duplicated
  the theme, since Duplicate took the keys and was not drawn.
- Settings, theme, has six places. Screens and art is gone. Wallpaper and
  screens lists each connected screen with what it shows now, and Enter
  gives a turned or a second screen a picture of its own, under a bundled
  work, a palette's drawing or a picture of yours. The dialog's motion
  and a theme's own opening and closing are under Interface, and its
  other variant under Colors.
- A picture is picked from your pictures folder, a loop from the videos
  and a theme file from the downloads, where home has one. The pick
  opened on the home folder.
- The wallpaper list shows the wallpaper of the row lit over the list.
- The display section's map shows the wallpaper in use after a theme
  change. It kept the pictures of the theme before.
- Home open during a theme change takes it, wherever it was made (the
  prompt, a key, another home): its colors, typeface, text size and glyph
  family, and each place reads its rows again. It took the title band's
  color alone until it was closed and opened.
- A work goes by its title (Mars Conquest), and words typed still find it
  by the name its command takes (mars-conquest).
- A theme changed and not saved says so, keeps its picture, and Your
  themes offers to save it or to put the theme back.
- A theme's page says what it brings in a few lines (wallpaper, type,
  glyphs, dialog motion, windows), then Duplicate and Export.
- A row's steps (rename, duplicate) are a page as the theme's lists are.
- A file being picked, or a value being asked for, is let go when home is
  sent to another place from the bar or by a key. It went along, and
  every list after was cut to the files the pick takes.
- A value typed for a step is never searched for. At home, a password a
  step asked for went to the files' search and the notes' as it was
  typed.
- A value that is refused says why in the reply. A color's name that is
  none answered that the provider could not report the result.
- The dialog is 0.172.0.

## v0.171.1

- Super+Shift+arrow takes the keyboard to the next screen with the
  window. The keyboard stayed behind: the next key moved another
  window, or none.
- A window at a half or a quarter moves to the place beside it, then
  to the next screen, where it takes the near side. It slid a tenth of
  the screen and lost its place, and a maximized window hung off the
  edge.
- A free window stops at the edge of the screen. Nothing stopped it:
  the key held for a second sent it out of sight.
- A free window sent to a smaller screen is made to fit it. Its title
  landed above the top of the screen.
- The fill button brings back a window maximized twice. It did
  nothing.
- A theme change starts again a pad that cannot take the new look in
  place. Now and then it ended it instead.

## v0.171

- The bar's status is yours to arrange. Drag a module by its sign to
  another place in its group; drag it past its group and the whole
  group goes. A copy follows the pointer and a line shows where it
  would land. With the keys on the bar, Ctrl and Left or Right move
  it a step.
- `spark-shell bar move NAME` with `first`, `last`, `left`, `right`,
  `before NAME` or `after NAME` does it at the prompt, for a module
  or a group (now, network, sound, screen, power). `spark-shell bar
  move default` puts the shipped order back.
- The modules stand in groups: what happens now (the windows that wait
  on the pad, a reminder that is due, what plays), the network, sound,
  the screen and the keys, power. What plays moved from beside the
  volume to the status's left side.
- A pinned level shows its number, and its gauge is a setting of its
  own: `spark-shell bar gauge NAME off` leaves the number alone, and
  `on` draws the gauge again. A config from before changes nothing.
- Home's bar section lists the modules, a group's together. Left and
  Right change how much of one the bar shows (hidden, shown, pinned,
  pinned with gauge), and Ctrl+Up and Ctrl+Down move it.
- Undo puts the bar back as it was, after a drag or a verb at the
  prompt too.
- A right click on a module, or F9 with the keys on the bar, opens
  home's bar section. The middle button mutes the volume and the
  microphone, as before; the right one no longer does.
- What plays keeps a window of 24 cells whatever the title's length,
  so nothing beside it moves at a new track. A longer title rolls
  through the window, and stands cut while it is paused or the bar's
  motion is off.
- A click on a module's sign, number or text acts when the button is
  let go. A gauge and the wheel act at once, as before.
- For voice and the AI: the tools `bar_module` and `bar_move`.
- A theme change no longer restarts the pad or the bar: they take the new
  colors, transparency and typeface in place, so they do not blink out.
- The pad is 0.171.0.

## v0.170.4

- A theme change could stop halfway with status 2 ("arithmetic
  expression") when sway replaced its wallpaper drawer at that moment.

## v0.170.3

- A theme change shows the old loop, the new theme's stills, then its
  loop, and is settled in about a second and a half. The loop started,
  hid under the new stills and came back three seconds later, and a
  turned screen could flash the landscape or a black frame between.
- Cinematic Worlds has The Late Edition:
  `spark-shell theme the-late-edition`, a night newsroom in black and
  white, in Monaspace Xenon, its print laid down as the dialog opens.
- Atlas Awakening's portrait for a turned screen is the corrected one,
  with its loop, the second landscape's loop and the closing.
- After a theme that asks for no dialog motion, the next theme brings
  its own. Every theme after it opened and closed with none.
- With the login screen on, `spark-shell theme install` of a gallery
  wallpaper ends with its receipt. It ended in status 2 and the login
  screen kept the old picture.

## v0.170.2

- Cinematic Worlds has two new works. Mars Conquest:
  `spark-shell theme mars-conquest`, set in Monaspace Krypton, its
  ship launching and caught as the dialog opens and closes. The
  Pilgrim's Vow: `spark-shell theme the-pilgrims-vow`, in Monaspace
  Xenon with the Banner glyphs, its chapel doors opening and closing.
  Each moves with the moving wallpaper on, gets its own portrait on a
  turned screen, and a panel on each of two screens.
- With the login screen on, `spark-shell theme wallpaper` and
  `theme text` end with their receipt and the login screen takes the
  change. They ended in status 2 and the login screen kept the old look.
- After an update that brought a new bar, the pad left the bar and
  could not be dropped back on it until the next login. The update
  starts the pad again once the new bar runs.

## v0.170.1

- The pad can be dropped on the bar while something plays. On a
  narrow screen the title of what plays took the space the pad needs.
  It takes only what the pad's windows leave now: it is cut first,
  then left out, then its sign too.
- Bluetooth: disconnect said it could not when it did. Connect,
  disconnect, pair, remove and power are judged by what bluez lists,
  never by bluetoothctl's sentence, and a speaker gets twelve seconds.
- The sound section says when a Bluetooth speaker is connected and
  gives no sound, and what to do.
- Two Bluetooth devices of one name are told apart by the end of
  their address. A name outside ASCII, or with a backslash, matches
  its own row.
- A device's name with an escape in it reaches no terminal whole.
- With bluetoothd stopped the bar says bluetooth off at once. It
  waited three seconds at every line.
- A title in Chinese, Japanese or Korean, or an emoji, is drawn
  inside its cell on the bar.

## v0.170

- The bar says what plays: the artist and the title beside a play
  sign, hollow while paused. A click plays or pauses, and the wheel
  goes to the next track or the one before. Nothing playing, no item.
- The media keys work: play, pause, next, previous and stop. They, the
  sound keys and the brightness keys work on the lock screen too.
- spark-shell desktop media plays, pauses, skips and stops from a
  terminal. Settings has a media place, and spark has six tools for it.
- Notifications are spark-shell's own: cards in the bar's corner, the
  newest in front and three in sight. The pointer over them, or
  Super+n, opens the list. mako is no longer installed or used.
- A click on a card does what its sender offers. A swipe or the right
  button dismisses it, and the middle button dismisses all. After
  Super+n the arrows move, Enter acts and Delete dismisses.
- A card's time runs only while you can see it, and waits while the
  list is open. A critical one stays until you dismiss it.
- Do not disturb keeps all but the critical ones out of sight, in the
  list. The idle screen holds them too, and they show when you are
  back.
- A click on a reminder's notification opens reminders, and on a
  plugged-in drive's, storage.
- spark-shell desktop notifications restore brings back the last one
  dismissed; ten are kept.
- The desktop's packages gain playerctl and mpv-mpris. Where a family's
  package leaves mpv's plugin unlinked (Void, openSUSE), on desktop
  links it into your mpv scripts folder, and off removes that link.

## v0.169.1

- Your themes counts the themes its page lists. A theme of yours under a
  bundled work's name is that work in the gallery, and the row counted
  it too: 3 themes over a page of two.
- Deleting such a copy keeps the name among the last looks, where the
  bundled work answers to it now. `spark-shell theme back` skipped it.

## v0.169

- The places of home are drawn as home is: each row one line, its name
  and what it holds now side by side, and a group named small in the
  accent. Files, notes, system, help and power drew two lines a row or
  large group names.
- What a place holds now stands at the end of the line under the
  prompt: 5 notes, up 2 hours, 44 shortcuts. It stood in the path as a
  level of its own.
- F9 is actions everywhere; files and apps called it details. The keys
  at the bottom come in their order: view, new, actions.
- The prompt says what it searches: search notes, search files.
- F1 opens help with the keys of the page you are on first.
- Home says what each place holds: the count of your home folder, the
  time since the machine started, the count of notes and the day of the
  last. It showed the newest note's title, lowercased.
- Files: a row is one line, its size or count beside its name and its
  day at the end. Your home folder's name no longer stands large over
  its list, and the trash comes last.
- Files sort by name, kind, date or size with Ctrl+F3 to Ctrl+F6, or a
  click on the order at the end of the line under the prompt. The same
  order again reverses it, and each folder keeps its own. Your
  downloads start with the newest first.
- Notes: F7 makes a note, each note's day stands at the end of its row,
  and a note with nothing written says so in place of its file's name.
- The calendar starts with today's date; the bar keeps the time. Under
  the months come the reminders, then a new reminder (F7), then the
  time with its zone. Words typed there are the new reminder: fri 9 call
  the vet, then Enter.
- System: check, updates and space come first, running says the memory
  in use, and about holds the details of the machine with the license
  and the credits.
- Power: lock and suspend keep your windows; logout, restart and
  shutdown stand under the windows they close. The uptime is said once.
- Apps: Ctrl+Up and Ctrl+Down move the category of the app lit, and a
  category's name dragged onto another's takes its place, each with
  undo.
- Settings has a mouse and a touchpad of their own. The mouse takes a
  speed, acceleration, natural scroll, a scroll speed and its primary
  button; the touchpad a speed, tap to click, natural scroll, a scroll
  speed, a right click by two fingers or the corner, off while typing
  and off with a mouse in. Each changes in place, and the pointer
  settings of a config carry over to both.
- Keyboard: add and remove a layout, and a compose key for accents on
  any layout. Its settings change in place too.

## v0.168.5

- Cinematic Worlds has its second work, The Sounding Gate:
  `spark-shell theme the-sounding-gate`. A turned screen gets its own
  portrait, and with two screens each gets a panel. The dialog opens and
  closes with its bridge.

## v0.168.4

- An update or a theme change from a terminal older than the login keeps
  the pad and the bar: each ends only where one sway of yours answers,
  which starts the next. The pad stopped, or took its buttons' size from
  no screen.
- A bar that ends five times in a minute leaves sway's own bar in its
  place until the next login. There was none.
- A reload starts the bar a config asks for, where the config was written
  from outside the session. There was none until the next login.
- The bar at a text size of your own takes a new typeface. It kept the
  old one until the next login.
- Two requests for the tray close together leave one, never two.
- Super+equal over a full-screen window says the bar takes no keys there.
- Super+minus does nothing over a full-screen window.
- A floating window with no title takes the clicks over the buttons
  under it.
- `spark-shell desktop pad band` and `pad view` say they are kept for a
  place off the bar, which shows neither.
- Home's opening no longer starts again on a screen of another scale.
- A click on a row of the other files pane, or of an app's details, acts
  on the row that was pressed.
- A dialog that is refused, and one that opens a window of its own, leave
  the terminal its cursor.
- A list found by a search is drawn in a small home window. It said to
  make the window larger in one that fits.
- A launch of home that never shows leaves no window behind.
- The release of a held Super+Space fails no more when its session ends
  at that moment.
- On a machine with no logind, the desktop locks before a lid or a sleep
  key suspends it. `spark-shell on desktop` writes zzz's hook.
- A terminal's program, or a host it is on, that takes home's or the idle
  screen's app id is not taken for it.
- Another account that makes the runtime folder under /tmp first no
  longer keeps your desktop from starting.
- A push no longer reaches this machine's root: a test's theme step wrote
  a test's folder into /etc/rc.local.
- cargo-deny-action is 2.1.3 and codeql-action 4.39.4.
- The dialog, the bar and the pad are 0.168.4.

## v0.168.3

- A list that moves while the button is down, or between two clicks,
  opens no other row, and a lost release opens none later.
- An app's details open while other details are read.
- With a control focused beside the list of apps or files, the arrows
  move no row behind it, and a click on a row takes the keys there.
- A click on a section's own name, or the workspaces', stays there.
- A picture dragged in the window keeps up with a slow drawing.
- Super+equal does nothing over a full-screen window. The keyboard went
  to a bar that could not be seen.
- Two workspaces past the tenth that share a number, as 11:web and
  11:mail, are told apart: a click shows the one clicked, and the arrows
  reach both.
- The name of a binding mode is cut before the pad's space is. On a tight
  bar the pad left the bar.
- The dialog and the bar are 0.168.3.

## v0.168.2

- Apps: a click in an app's details while they are read lights no row of
  the list, and a double click opens no other app. After a read that
  failed, a click acted on the row beside it.
- On a screen at scale 1.25 and up, words at the right edge and the keys'
  labels stay in their place. The small text was drawn wider than it was
  measured.
- At a fractional scale a video plays in its frame. It was too large and
  beside it.
- Space types a space at home's empty line again.
- A heading or a value cut by the list's edge takes no click outside the
  list, and the cursor covers the whole of a wide character.
- A document's view shows its page key at once.
- The dialog is 0.168.2.

## v0.168.1

- On one screen a moving wallpaper moves again after a reload and after a
  theme change. It stopped.
- A click on the tab in front no longer closes a window hidden in the tab
  behind it.
- In a tab or a stack, the buttons of two windows beside each other take
  their clicks where they are drawn. They took them a title lower.
- A window with a Hebrew or an Arabic title has its buttons at the left,
  where they take the click. They were drawn at the right.
- The buttons of a narrow title end with it, and a floating window over a
  title on another screen takes its own clicks.
- An update run from a terminal older than the login no longer leaves the
  windows without their buttons.
- When the idle screen ends, the pad comes back on the bar. It went to the
  bottom of the screen first. Where the bar ended and did not come back,
  the pad was off the screen; it stands at the bottom.
- Where no pad runs, a screen that comes, goes or turns sends the windows
  the keys placed to their places.
- `spark-shell bar` names the modules on the bar. It named the hidden
  ones too.
- Home keeps its height when it is brought back into sight. It lost the
  height of its title band each time.
- End, in system, refuses the bar, the pad and the wallpaper as it does
  the desktop's other parts.
- A broken link in eza's listing is red on no ground of its own. On a
  light palette it stood on a dark block.
- The status of sway's own bar ends within a second of a bar that crashed,
  as spark's does. It ran on for up to 15 seconds.
- A lock that ends while it is looked at is no lock: another takes its
  place. It could pass for one.
- The pad is 0.168.1.

## v0.168

- A release whose checks were red before they were green says so in its
  notes, with the cause, and a patch a machine tags needs the cause.
  Two releases went out on a second try with a bug the first had caught.
- The bar's status ends within a second of a bar that crashed. It ran on
  for up to 15 seconds.
- A run of the tests no longer reaches your tmux server, and asks for no
  password. It reloaded the server with a configuration of its own.

## v0.167

- Display is under appearance, between the theme and the bar. Its page
  starts with the screens, drawn to scale with the picture each shows:
  drag one to move it, or use Ctrl and an arrow, and Enter opens it.
  Brightness, the idle screen, the saver and the lock are a row each.
- A resolution, a scale or a turn set there goes back by itself in 15
  seconds unless it is kept. Enter keeps it, Esc puts it back at once,
  and a logout leaves the screens as they were saved.
- Type and glyphs shows what it offers: each typeface in its own
  letters, each glyph family by its signs, each text size by an A.
- The login screen shows on each screen the picture that screen has on
  the desktop. It showed one picture on all of them.
- The login form is a window of its own, drawn once at its screen's size
  and down to its last pixel. It was drawn at a terminal's first size
  and again at the screen's, and the last part of a row stayed bare.
- Hiding or showing the bar, moving it and switching the tray no longer
  reload sway: the pictures, the pad and the open windows stay as they
  are. `spark-shell on`, an update and Super+Shift+c still reload.
- The minimize sign points up.
- Home comes back to the middle of a screen that was turned or made
  smaller and left a part of it outside.
- The tray's icons no longer take a strip of their own after the idle
  screen or a full screen video.
- A full disk, a power cut or two commands at once no longer lose a
  theme, a look or the config: each is written whole beside the old one
  and then takes its place, and a verb says it is done only when it is.
- Rename and delete follow everything that names the theme: the
  wallpaper, the pairs, the looks before. A value in the config that is
  no longer good does not stop the verb that mends it.
- A file or a role that is refused leaves a bundled theme as it is. It
  switched to a changed copy before the file was looked at.
- A photo is cleaned of its metadata as it is taken, not refused for it.
  An export drops what a loop or a reel says of where and when it was
  made.
- With 300 themes of your own the gallery opens in a fifth of a second.
  It took 16.
- A loop is an MP4 of one H.264 video. A shared theme file whose loop
  has sound is refused: take the loop again and export it.
- An update moves forward only, to a signed release that holds the
  commit this clone is at. A patch is checked on every machine, not only
  where it is made: it changes nothing that only a release may.
- A fresh install checks out the newest release (README).
- What spark lays out opens apps with pages and files, and a window it
  may not open is left out of what is kept. Network settings and the
  time zone ask for a yes when spark proposes them.
- The name a Wi-Fi network, a screen or a window gives itself reaches no
  command, and one that is no text ends neither the bar nor the pad.
- A theme made by someone else is read whole before it is used: its
  pictures, loops and reels, and every byte of its text.
- A preview and the moving wallpaper read one local file and open
  nothing it names.
- A lock whose pictures take more than 3 seconds shows a plain color. A
  desktop that crashes ends its login, and no shell is left open.
- A program in a terminal may copy, and no longer reads what is on the
  clipboard (foot 1.20 and later).
- What root writes is read as you, and checked where root alone can
  change it.
- The dialog, the bar, the pad and the moving wallpaper are 0.167.0.

## v0.166.5

- Your themes and Screens and art pick a file again. From a theme file,
  from a picture, and each picture, loop and reel on Screens and art
  opened the files to browse, and Enter on a file opened it instead of
  taking it. Now the file is taken, and its page comes back.
- The dialog is 0.166.5.

## v0.166.4

- While sway reloads, at a bar hidden or shown or the tray switched, a
  turned screen keeps its own picture. It showed the landscape picture
  for a moment.

## v0.166.3

- Atlas Awakening has new paintings for its second landscape and its
  portrait, and new loops for all three pictures. Each loop starts from
  its painting, so nothing jumps when the motion begins, and it moves
  more gently.
- A theme changed from Atlas Awakening keeps its own copies of the
  pictures: `spark-shell theme atlas-awakening` brings the new ones.
- Screens and art takes a picture up to 16 MiB, as a theme file does,
  so a 4K picture fits. It refused one over 4 MiB, such as Atlas
  Awakening's new portrait.

## v0.166.2

- Home stays in sight when the bar is hidden or shown, or the tray
  switched, while it is open. Each of these reloads sway, and sway then
  ran the dialog's window rule again at the next change of home's title:
  home went unseen, still focused, until Esc closed it. The rule now
  takes a window only as it opens, and the preview's too.

## v0.166.1

- With a theme's own picture on the screen, such as Atlas Awakening's,
  the gallery shows each palette's own drawing again. 16 of its works
  said "Wallpaper preview unavailable", and choosing one kept the other
  theme's picture under its colors.
- Colors, Screens and art, Your themes, and the wallpaper, motion and
  pointer lists look like the rest of the theme settings. Colors has
  the terminal palette's two columns and its sample prompt.
- The theme's lists and the gallery name their groups in small type, so
  the rows and the titles lead. Screens and art fits on one page.
- A theme's own picture is named by its role, Landscape 1, where its
  file name was cut short.
- In the gallery, the picture keeps its size as you move through the
  list. A section's description and a work's kind show once, under its
  name.
- In a list with a check, the names line up.
- The dialog is 0.166.1.

## v0.166

- Settings starts with appearance: the theme, the wallpaper and the bar
  come first.
- The bar's text size lists auto first, with the size it gives, then
  each size from 6 to 40. Left and Right step one size; from auto they
  step from auto's size, and Left from 6 is auto. Before, auto stood
  among the sizes at the size in use, so a step could land on auto,
  send the same size twice or skip one, and auto showed the wrong size.
- A text size's A's stand still, one each at 10, 12, 14 and 16, with
  the size in use after them. Before, they moved with each change.
- While windows wait on the pad and its place is the bar, the bar keeps
  the pad's space: its numbers, gauges and modules leave first. Before,
  the tray or a larger text could leave no space, and the pad moved to
  the bottom of the screen and took a strip of its own.
- A change to the bar's text size changes the windows' titles in the
  same step. Before, sway kept the old size until its next reload while
  the pad placed the title buttons at the new one, so a click on a
  title could land on minimize or close.
- The dialog is 0.166.0 and the bar 0.154.0.

## v0.165

- The dialog plays a theme's opening when it opens and its closing when
  it closes, with nothing between. While something takes time, the glyph
  family's bars show it.
- Each theme keeps its files in one folder. Atlas Awakening's are named
  by role: landscape-1, landscape-2 and portrait, each a still and a
  loop, and dialog-open and dialog-close. Its stills and loops are 4K.
  `spark-shell theme wallpaper landscape-2` shows its second picture.
- Your themes takes the place of Manage themes. It lists each theme of
  yours with rename, duplicate and delete, and the ways to make one:
  from the look in use, a picture, a theme file, or a copy of the theme
  in use. A delete from the dialog can be undone.
- Colors and Screens and art, in the theme settings, change what the
  dialog could not: the 20 colors, another theme's colors, the pointer,
  the clock on the idle screen, the other variant, the pictures for a
  turned, second and third screen, a loop for each picture, and the
  dialog's own opening and closing. A color hard to read on the ground
  says so. A bundled theme changes as a look of its own until you save
  it.
- `spark-shell theme export NAME spark-theme` writes NAME.spark-theme to
  the downloads folder, with the theme's colors, look, pictures, loops and
  dialog animation. Pictures lose their metadata; the pointer and the
  text size stay yours. `spark-shell theme install FILE` reads one as
  data and checks it as the gallery's themes are. A theme's page has
  Export.
- The dialog is 0.165.0.

## v0.164.4

- The dialog's atlas animation opens and closes clean. The open ends
  with the control raised, and the close starts there, with no pass
  through the waiting pose.

## v0.164.3

- A theme's own landscape pictures are in the wallpaper list, by name.
  `spark-shell theme wallpaper bridge-viewpoint` shows Atlas Awakening's
  bridge. The picture chosen is always on a screen: beside a turned
  screen, the landscape screen shows it.
- A theme's own loops move after an update or a reload too. They wait
  until the stills are drawn, then play over them.

## v0.164.2

- Atlas Awakening's loops move. A screen's still, or a reload of the
  desktop, drew over a loop already playing, and the loop paused.
- The dialog's atlas animation is the painted one, in its own colors,
  twice the size of the drawn pieces. The open plays when the dialog
  opens and the close when it closes.
- Atlas Awakening's colors come from its paintings.
- The dialog is 0.164.2.

## v0.164.1

- Cinematic Worlds opens in the gallery with Atlas Awakening, its first
  work: `spark-shell theme atlas-awakening`. A turned screen gets its own
  portrait, and with two screens each gets a panel. With moving
  wallpaper on, each screen plays the loop drawn for its picture.
- The dialog's atlas animation is drawn by hand, in the colors of the
  theme in use. `DIALOG_ANIMATION=atlas` picks it.
- The dialog is 0.164.1.

## v0.164

- The gallery leads each of its six sections with one work. Supporting
  works follow, still listed.
- A theme's page names its medium, its family and its other variant,
  opens its compositions, and says how it rests. Looking never applies.
- Six themes come in dark and light pairs: catppuccin, everforest,
  gruvbox, rose-pine, selenized and tokyonight, each with its own
  drawing. `spark-shell theme variant dark|light` switches.
- With two or three screens, each shows its own picture. A turned screen
  gets the theme's portrait picture, the scene drawn for it, or the
  drawing fitted, never cropped. A family's panels go to the screens from
  the left. `spark-shell theme screens` says what each one shows.
- The lock shows each screen's own picture.
- `DISPLAY_SAVER=art` shows the art on the idle screen with the clock
  over it. Loops stop and notifications wait until you are back. On
  battery any idle screen is still.
- A family file in gallery/family/, or in families/ beside your config,
  names a theme's variants and pictures. `spark-shell check` names one it
  refuses.
- The dialog is 0.164.0.

## v0.163

- Theme settings are redesigned. Browse themes opens a gallery of the
  34 themes that come with spark-shell, each with its wallpaper,
  motion, typeface and glyphs, and it works offline. Moving through
  the list shows each wallpaper; F3 or a click shows it larger, and
  apply theme on a theme's page uses it.
- A theme's page names its source palette. F4 shows its terminal
  palette: select a color to copy its hex value, or export the
  palette to the downloads folder.
- `spark-shell theme export NAME [FORMAT]` prints a palette for a
  terminal: env (all 20 colors), foot, kitty, ghostty or alacritty.
- Wallpaper and motion, type and glyphs, and the interface settings
  can each be changed on their own.
- A personal theme in ~/.config/spark-shell/themes is used over a
  bundled one of the same name, and a list in galleries/ names a
  collection.
- The dialog is 0.163.0.

## v0.162.1

- A workspace's heading fits its window. Its name stays at 28
  pixels; what follows it (its label, this one, its screen) stands
  after it in the smaller text, cut where the window ends. On two
  screens the heading ran past the window's edge.
- A workspace's screen is named by its model, as the display place
  names it, and a laptop's own screen is the built-in screen. The
  port (HDMI-A-1) stays where two screens share a model or one has
  none.
- The dialog is 0.162.1.

## v0.162

- Workspaces, notes, the Calendar, system, help and power read as
  apps, files and settings do: their groups named at 28 pixels, a
  row of words two lines, its name over its words, and a key in the
  smaller text at the row's end, with no box.
- The Calendar shows the time at 72 pixels and the day under it,
  then as many months side by side as the window holds: one at
  home's start size, five at full screen. Each month is named large;
  today is in the accent and underlined, and a day with a reminder
  is in the accent. Left and Right still move the months.
- Help in a wide window is a sheet of its keys in columns.
- A workspace's heading says its number once.
- The dialog is 0.162.0.

## v0.161

- Settings reads as apps and files do: its groups named at 28
  pixels, a setting two lines, its name over what it is set to now.
  The group look is named appearance, and notifications is a group
  of its own.
- A setting is one row on its page: its options side by side, the
  one in use in the accent, and Left and Right change it in place.
  A switch is on and off; a value of a few choices shows them all;
  a longer one stands between its two words (less 35% more). Every
  option is a target a finger hits, 44 pixels at least.
- A text size is auto and an A at each size around the one in use,
  the size after them.
- The bar's place is one row: top, bottom, hidden.
- A wide window shows the lit setting's page beside settings, as
  it does an app's and a file's.
- The dialog, the bar and the pad share one theme library,
  spark-theme: one rule for colors, light and dark, and the glyphs.
  Nothing changes on screen; the bar and the pad are new builds.
- CI checks the crates with cargo-deny-action 2.1.2: its five steps
  are pinned at the sha the upstream v2.1.2 tag names (#34).
- The dialog is 0.161.0.

## v0.160

- A wide window shows the lit app or file beside the list at once,
  in large type: its name at 72 pixels, one line of what it is, its
  facts side by side, and what you do with it. No line and no box
  stand between the list and it. A window is wide from 1280 pixels;
  there Esc goes back and Tab moves the keys into the page.
- A file's page shows what the file holds in the form that suits
  it: a folder's newest names, a text's first lines, a picture at
  its own size, a PDF's first page, a sound's waveform, a video's
  frame. A sound that says its title is named by it. Two panes keep
  the page as a third column from 1900 pixels.
- The groups of apps are named at 28 pixels, and no count stands
  beside a group: the total stays on the line that says where you
  are.
- A file's row is two lines, as an app's: its name, and under it
  what it is, its size and its date. A folder's own folders and
  files stand under those two names. A long name keeps more of its
  letters, in a pane most of all, and two panes have no line
  between them.
- A sound's bars stay a cell wide at full screen, where 28 of them
  stretched to five cells each: there are as many as the window
  holds.
- The trash is used only when it is yours (#27). A trash that came
  with a drive, its files a link to a folder elsewhere, sent
  `delete for good` to that folder. A link at the trash's top, its
  files or its info, a trash of another user, or one the others can
  write is refused, and a path changed after the check leads
  nowhere else.
- Home no longer freezes when a provider stops reading (#28). What
  it sends a provider waits in a queue of 2 MiB at most, a step's
  time limit covers the wait, and a provider that never reads is
  said to have stopped.
- A wired network step keeps a change another editor made right
  after its own write (#29): it was taken for the step's own, and
  undo erased it.
- On a dhcpcd system a failed network step puts the settings file
  back even when dhcpcd is gone or was restarted (#30), and says
  whether the connection was confirmed too.
- On a dhcpcd system every wired network step failed since v0.137:
  the helper was asked for by a name its file no longer has.
- Two settings changed at once both stay (#31). A change read the
  config, then wrote all of it, so the later of two dropped the
  other's line and both said ok. A change now holds a lock from its
  read to its write; one that waits 3 seconds for it says so and
  writes nothing.
- The dialog is 0.160.0.

## v0.159

- A receipt leaves the line over the keys after eight seconds: `out
  at 10%` with its undo stayed there until the next key. The undo
  itself stays: type `undo`. A refusal and a note stay until the
  next key, as before.
- The bar shows at once a sound level set from home. The steps for
  the output and the microphone never asked the bar for a new line,
  so it showed the change at its next one, up to 15 seconds later.

## v0.158.2

- The dialog builds on a Mac again, so the checks before a push pass
  there. Its window is Linux's alone, and since v0.153 the dialog asked
  that window when its frame was drawn, a question the Mac's stand-in
  could not answer; the painter's test used cairo, which only Linux
  builds. Only the build changed: the dialog runs as before. The
  dialog is 0.158.2.

## v0.158.1

- After an update home opens the new dialog. Home stays running while
  it is put away, and Super+Space brings that window back, so a home
  put away before `spark-shell update` kept the dialog it started with
  until a logout: on the owner's box v0.158's fixes did not show. on
  now closes a home that is put away and runs the build the update
  replaced; a home on screen is left as it is.

## v0.158

- A video plays again with home full screen. It started and stopped
  at once, and the screen flickered: to show the video the window
  left full screen with its band on, so its size changed, and a video
  stops when the window changes size. The window now leaves full
  screen with no band and no border, at the size of the screen, and
  takes them back after.
- A photo stays in view when it is zoomed in. Past the zoom where the
  first picture of it runs out of pixels, home asks for a larger one.
  Of a photo that file is 25 MB and more, and home read no picture
  over 8 MB, so the view went empty. It reads up to 64 MB now, what
  4096 by 4096 pixels can take.
- A zoomed picture follows the pointer by the pixel while it is
  dragged, and no longer jumps at the first motion.
- The view names its file: `home / view / ~/pictures / photo.jpg` on
  the line that says where you are. The name was nowhere on screen.
- While the view waits for a large file, the line over the keys says
  `loading NAME` beside the moving bar, as an app that opens has it.
  The animation of the theme no longer plays in the view. A long
  sound says `drawing the waveform` the same way.
- The wheel moves the lit row again, a row a notch, in every list.
  Since v0.155 it scrolled the list in home's own window and left the
  lit row where it was. A drag still scrolls the list.

## v0.157

- Files in its own window is laid out by the pixel, as home and apps
  are. A file is a row of 44 pixels: its name leads, its size and its
  date stand beside it in the smaller text, and the name of a folder
  ends in a slash. In a wide window the size and the date stay beside
  the names. A name too long for its column is cut in its middle.
- The line that says where you are names each folder from your home
  down: `home / files / documents / research`. A click on a folder
  goes there. What the folder holds stands at the end of that line:
  the row that said it is gone, and so is the line of the lit file
  over the keys.
- Four keys stand under a list of files: back, open, view, details.
  Every other key works as before; the details of a file list them.
- The details of a file (F9, or Right on the file) open beside the
  list where the window is 600 pixels wide or more: what the file
  shows (a picture, a page of a PDF, the first lines of a text, the
  picture of a sound), its name, its kind, its size, when it changed,
  and what you do with it, each row with its key. Tab goes to the list
  and back, and the details follow the lit file. Esc closes them. A
  narrower window shows them as a page.
- Two panes stand side by side in the new rows, each under the name
  of its folder. A click on the other pane takes the keys there.
  `second pane` in the details of a file opens the second pane, as
  Ctrl+Tab does.
- In files Right opens the lit folder, Left goes back a level and Tab
  changes the pane. Until now the two arrows changed the pane there.
- Beside a list, Tab goes to what stands beside it and back: the
  details of an app, the details of a file, the other pane. The
  controls at the end of the input (attach, talk) are Shift+Tab from
  the list.
- In a wide window what ends a row (a value, a switch, a key) stays
  within 640 pixels of the start of the row.
- The view of a sound or a video shows again with mpv 0.42: it came
  empty there, with no waveform and no frame. mpv 0.42 prints a
  control character as `?`, and the files provider parted what it
  asked of mpv with one. It asks for a line each now.

## v0.156

- In files the second pane opens again at the size home starts at.
  v0.155 refused it there and said two panes need a window 60 cells
  wide: inside the new frame the rows of a place had 59 columns.
- The lit row of the left pane starts at the edge of the window, as
  every other lit row does.
- Right goes in a level where the lit row opens one: a place of home,
  the details of an app, a list or a page a row opens. Left goes back
  a level, as before. A row that acts stays for Enter: Right opens no
  app and runs no step. Typed words keep both arrows, and in files
  they still change the pane.
- While a list is dragged the pointer is the holding hand.

## v0.155

- Home in its own window is laid out by the pixel: two sizes of text,
  rows a finger can hit, and the keys of the part that holds them. The
  terminal and the login screen draw as before.
- A row of home is 44 pixels high: the place, and what it holds now,
  on one line. A row stays lit while the line is empty: Enter opens it,
  and Down hands the list the keys. What you type finds as before, in
  the same rows.
- An app is a row of two lines: its icon at 32 pixels, its name, and
  under it what the app is, never cut by a column. A category says how
  many apps it has. The app spacing setting sets the row: 40, 46 or 52
  pixels.
- A line under the input says where you are: `home / apps`. A click on
  a name before the last goes there. In apps the count of the list
  stands at its end. The band of the window names the place alone.
- The details of an app (F9) open beside the list where the window is
  600 pixels wide or more: the list becomes a column of names with the
  app lit. Tab goes to the list and back, and the details follow the
  app lit. Esc closes them. A narrower window shows them as a page.
- A list longer than the window shows is cut at its edge, a part of
  the next row in view: no scrollbar says it. Drag the list to scroll
  it; a press let go where it began is the click. Over a list the
  wheel scrolls it, and the lit row stays where it is.
- In a wide window home and apps take the width of the window.
- A draft longer than the line shows the row you are typing, with a
  sign where more of it stands above or under.
- Every other place keeps its rows as they were, inside the new frame.

## v0.154

- A second kind of key may sign a release: a patch key, kept on a
  machine that tags fixes. An install takes what it signed for a patch
  (vX.Y.Z) and for no other tag: a vX.Y stays the release key's alone.
  Whoever holds that machine can sign a patch: a known exposure, taken
  by choice.
- `sh test/tag.sh` is that machine's rule. It tags main under a
  three-part heading when nothing guarded differs from the release it
  patches, the keys of `config.example` are as they were, at most 400
  lines changed, CI passed in main's own run and the fix has rested
  six hours on main. The entry, with the help, is guarded.
- A release needs main's own CI run of its commit: a branch's run may
  be the fast lane's.

## v0.153.1

- A write as root that fails ends `spark-shell on` or `off` there, with
  a row that says what could not be written and why, in the system's
  own words. It was said to have worked: where a file was being put
  back, the copy kept of it was then removed, and the file as it was
  before spark-shell was lost.
- on's last lines then say the two ways on: `spark-shell on` again goes
  on from there once that is fixed, and `spark-shell off` puts back
  what spark-shell changed. off's last lines say that off again goes
  on from there. Nothing is undone for you, and no question is asked.
- The same last lines follow when on or off ends any other way: a step
  with no row of its own, or Ctrl+C.
- The rule that lets you restart and shut down from the dialog, and
  the rule that lets you mount drives, each say their own row when
  they cannot be written, and on goes on. They were said to be in
  place. The console's colors are no longer said to be back when
  their line at boot could not be removed.
- `spark-shell off` removes nothing of yours. A render you changed
  since, or a file of your own where a render stood, is kept beside it
  by its time before the file from before spark-shell comes back.
  `off --dry-run` has a keep row for it.
- `off desktop` keeps its record of the groups it added for the
  brightness while one of them could not be removed, so off desktop
  again finds it.
- The package lists are read from the release that runs. A desktop
  kept the lists of the release it started under, and they outranked
  the file: after an update, a package the new release added was not
  asked for until the next login.
- A key added to a config whose last line had no new line was glued
  onto that line. It stands on a line of its own, and the config is
  replaced in one step when a key is added, as when one is changed.
- The palette's files, `theme.env` among them, are replaced in one
  step. A shell that started while the theme changed could read an
  emptied file.
- On a system with runit, `on` started the bluetooth services again on
  every run, with a root command each time, and a refusal ended `on`
  with no row. A service already enabled is left as it is.
- A window's name with wide characters (ideographs, most emoji) is cut
  by the cells it takes on its band. Counted as one cell each, such a
  name pushed the voice meter off the band's end. The pad counts with
  the unicode-width crate, which the dialog has already.
- A click on the bar shows a workspace whose name holds a quote or a
  backslash. The bar sent the name without them, and sway showed a
  new, empty workspace of that other name.
- The bar's state names the clock and the notifications as dropped on
  a screen too narrow for them.
- On the pad, the windows of the last cell, where several apps fold
  together on the bar, are listed oldest first.
- The pad is laid out again when the bar comes, goes or moves, and no
  longer each time the pointer crosses the bar.
- In the dialog, a section whose first answer came late is asked
  again. It stayed empty until the dialog was opened again.
- With some 240 notes or more, every action there said "private
  details withheld" in place of its receipt and lost its undo. The
  check reads the whole result.
- A plan whose step is refused after an earlier step opened a window
  keeps the dialog open, with the refusal. It closed.
- A password typed for a step spark proposed is not written back into
  the prompt: the step names it and keeps its value back.
- A switch, a quiet row or a preview's key runs no tool that needs its
  question.
- A question from a part of the desktop keeps what was being typed,
  and ends with its call.
- A part of the desktop that stops while it sets a value no longer
  holds every other switch for two minutes.

## v0.153

- Home lists nine places in two groups: apps, files, workspaces, notes
  and calendar; then settings, system, help and power.
- workspace is named workspaces: it lists them all.
- tools is named system, the name this place has on other desktops.
  Its rows are check, space, running, details, updates and software.
  details is the row that was named system.
- about is the last row of system and no longer a place of home.
- In settings, the group that was named system is two: power (power,
  battery) and spark (talk, connections).
- The section's name is system everywhere: `spark-shell panel system`
  and `spark-shell provide system`. `spark-shell on` takes the line
  named tools off spark's MCP list and puts system on it. What the
  section keeps moves to its new folder by itself.
- The bar's status no longer depends on how bash treats a signal it
  catches. The process that takes the redraw signal draws nothing, and
  the lines are drawn by one that catches none. Two faults of bash
  ended the status at a click or a turn of the wheel: the one of
  v0.152, and one in bash 5.2, which is the sh of no system
  spark-shell is proven on.
- Home is shown when its frame is drawn. With no opening animation, a
  first frame slow to paint left home open and not shown: it was shown
  before its window was there. The window now says when its frame is
  with the compositor.
- In a tabbed container every tab's buttons act. Only the last tab's
  did; a click on another tab's button focused the tab.
- The redraw signal goes to the bar's status alone. The pid kept in
  the bar's file outlives a crash and a restart of the machine, and a
  change that redraws the bar sent the signal to whatever program had
  that pid by then, which ended it. The pad sent it the same way.
- With Caps Lock on, the keys with Ctrl work in home.
- On two screens of different scale, home is painted at the scale of
  the screen it is on.
- After a click that opens an app, the pointer's moves over home are
  moves again, not a drag.
- A name with an emoji sign in it no longer puts the rest of its row
  one cell off.
- A paste waits five seconds for the program that holds the text, and
  a held Ctrl+V starts one read.
- A sound's picture takes the new look's tones when the look changes
  while it is open.
- One slow answer from sway no longer leaves the pad and the bar
  reading each later answer one request late.
- A percent sign in a window's name is shown as written: sway read
  %title and its like inside the name.
- The pad takes its key signals from its first moment, and gives the
  keys back when their screen goes.
- The bar draws its dragged copy once the compositor has answered for
  it, and a second button pressed while the bar is dragged does not
  drop it.
- The dialog builds with libloading 0.9.1, and dialog.env pins that
  build.
- The pad builds with libloading 0.9.1, and winpad.env pins that build.
- The bar builds with libloading 0.9.1, and bar.env pins that build.
- The ear and the wallpaper build with libloading 0.9.1, and ear.env
  and wallpaper.env pin those builds.
- CI takes a change by what it touches. A fix of up to 400 lines in a
  module that neither acts as root nor fetches, in the tests or in the
  docs runs lint and the suite on Debian and Fedora. Anything else
  runs every job, and main runs every job at each landing.
  `sh test/lane.sh` names the lane.
- A component whose pin is not written ends a CI run after the builds,
  about three minutes in.
- `sh test/prove.sh` proves a change before a push: the gate, the suite
  as a user and as root the way CI's containers run it, and the
  desktop's proofs, each in a home of its own with sudo refused.
- Dependabot opens one pull request for a crate across the five
  components.

## v0.152.1

- `spark-shell update` moves a Linux install on v0.151 or before again.
  Before it moves, update asks whether the new release's dialog can be
  fetched, by the name of the build it knows, and v0.152 named its
  build spark-dialog-x86_64-linux-gnu: every such install said "not
  published yet" for good. The release now also carries a note under
  the old name, spark-dialog-x86_64-linux-musl, so those installs move
  to this one, whose own code fetches the new build.
- update now asks for the release's SBOM, spark-dialog.cdx.json, the
  last file a release uploads and a name no release changes, so a
  renamed build cannot hold an install back again.

## v0.152

- Home is a window of its own. spark-dialog opens it and draws it with
  cairo and pango, as the bar and the pad draw theirs; foot no longer
  holds it. It wears the band every window wears: its buttons, its
  name, a drag by it.
- Home's top is one line: the prompt, with attach and talk at its end.
  The dialog's own band row is gone, and home names no model: the
  model and its choice are in settings.
- Pictures are painted as they are: a file's view, the apps' icons and
  the opening keep all their tones and their soft edges. In foot they
  were cut to 255.
- Ctrl+V or Ctrl+Shift+V pastes the clipboard. Shift+Insert and the
  middle button paste what the pointer last selected.
- The text cursor is steady, a block while home has the keys and its
  outline while it has not.
- A click on a reminder's or a drive's notification opens home through
  the same opener as Super+Space, so it never opens a second home.
- Where the dialog cannot open a window of its own, home opens in foot
  as before. The login screen stays in the terminal.
- The dialog's release build is spark-dialog-x86_64-linux-gnu: it links
  glibc, as the bar's does, to open Wayland, cairo and pango when it
  runs.
- Where sh is bash (Arch, Fedora, openSUSE) the bar's status no longer
  starts again by itself. A click or the wheel on the bar that came
  while the status looked at the drives could end it; it came back a
  second later, and a sound change that had just failed lost its sign.
  bash ends a shell there, so the look runs apart from the status.
- A setting is written in one step. The config was emptied and then
  written, and a program that started in that instant ran on the
  defaults: after a drag the bar could come back in the default text
  size.

## v0.151

- A dragged bar comes with the pointer: a copy of the bar follows it
  up or down the screen, as a dragged pad does, and the line at the
  other edge still says where it will land. Before, a drag showed the
  pointer alone, and the line once the pointer was past the middle.

## v0.150.2

- After `spark-shell update` the bar runs the new code even when only
  the modules in src/ changed. on started the bar again only when the
  top spark-shell file was newer than the bar, and since v0.136 the
  code is in src/, so an update such as v0.150.1 left the bar on the
  code it read at login until a logout.

## v0.150.1

- The sound and the mic lists come back when ALSA's default never
  answers, as a sound server's plugin does where no server runs. Each
  ask is given three seconds, then the first card stands. Before, the
  list never came, and the program that asked stayed behind it for
  good.

## v0.150

- The bar's status is narrower. The icons of a group stand two cells
  apart and the groups four, where they were three and five, and the
  right edge keeps one cell, as the left does. On a screen 1200 pixels
  wide the status is 90 pixels shorter, and the pad's windows get those
  pixels.
- A click or a tap beside an icon is on it: an icon's target reaches a
  cell past each of its sides, so the icons of a group leave no dead
  space between them, 40 pixels each on a touch screen. A gauge keeps
  its own cells: a click sets its level by where it falls.
- A dragged bar shows where it will land: an accent line across the
  screen's other edge once the pointer is in that half.
- Through a drag the pointer is the holding hand, on the bar and on the
  pad as on a window. Before, a dragged pad showed the four arrows.
- A pad dragged onto the bar shows on the bar, where it will stand,
  with the line at the screen's edge over it.
- A bar that moves takes the pad with it in one step. Before, the pad
  showed for a moment, went and came back, and the bar flashed its
  count meanwhile.
- After the bar moves, the windows the keys placed stand at their places
  on the new area, whole. Before, they were left 44 pixels short.
- The focused window's frame is the accent on every side. Before, a
  tiled window alone on its workspace had a pale line at its right,
  which read as a thicker border than the left one. The drop area of a
  dragged window is tinted in the accent at half its strength.

## v0.149.1

- A window minimized from inside a floating group is on the pad. A
  split or tabs key on a placed window puts it in a group, and the
  group goes to the pad whole: each window in it has its icon there,
  and one of them brings the group back where it was. Before, the
  window was on no pad and could not be brought back. One already lost
  this way is on the pad after the update.
- A wallpaper or theme change leaves no process behind. Since v0.139
  each change on a running desktop left one wallpaper process, about
  9 MB, until logout.

## v0.149

- The bar's signs are icons: the wire, bluetooth, wifi, sound, the
  microphone, brightness, the keyboard, the battery, a reminder,
  notifications and do not disturb. The bar draws each one at the
  text's size and colors it by its state; a muted or silent one is
  hollow. The gauges and the workspaces keep the glyph family's signs.
- Wifi's icon lights its bands by the signal. The battery has an icon:
  full, half, low, and a bolt while it charges.
- The icons need no font: a machine without Monaspace Neon draws the
  same ones.
- The pad stands on the bar, after the workspaces: home, workspaces,
  apps. A minimized window is an icon there, and the windows get back
  the strip the pad kept at an edge. A config that names a place for
  the pad keeps it.
- The pad is still its own. Drag it by its grip, the line before its
  icons, and it floats or docks at an edge as before. Near the bar's
  edge it docks in a strip of its own; it lands on the bar only with
  the pointer on the bar.
- Off the bar the pad is a piece of the bar: the bar's ground and
  height, its grip and a fine edge. The handle across its top is gone.
- The bar moves by the pointer: drag its empty ground to the other half
  of the screen and it stands at that edge. The pointer is a hand on
  what a click acts on.
- sway's mode name stands before the status, so the apps do not move
  when a mode starts.
- The tray's icons are 24 px, as the pad's are.

## v0.148.2

- The idle screen is the clock alone again: the bar and the pad leave a
  screen while it rests, and are back with your workspace.
- On an urgent window's band the close button can be seen: its controls
  wear the title's color, as on the band with the focus.
- What is written on the accent reads at 4.5 to 1 in every palette: the
  plate's digits, the title of the band with the focus, an urgent
  band's title, and the color of a workspace that asks for you. Where a
  palette's own colors already read, nothing changes.

## v0.148.1

- The workspaces stay still: every place is as wide as the plate, so
  nothing moves when you go to another workspace.
- Under the pointer a thing keeps its color and the ground behind it
  lifts one step, on the bar, on the logo and on a window's controls
  alike. Close alone turns red.
- The mic on a window's band wears the title's color, as the other
  controls do.
- A muted level dims its sign with its gauge.
- With the keyboard on the bar, Left and Right always move, and Up and
  Down set a level. A click, or the pointer leaving the bar, gives the
  keys back, as Escape does.
- Where Monaspace Neon is not installed, the bar's keyboard, reminder
  and do not disturb signs are ones DejaVu Sans Mono has, not a box.
  Fedora installs DejaVu Sans and Serif for the signs the mono face
  lacks.
- A terminal fills its window: the wallpaper no longer shows between
  its band, its border and its text.
- Firefox draws no title bar and no round corners of its own under the
  band.

## v0.148

The bar gets a look of its own, and spark-shell its new logo.

- The workspaces are ten places, always, in the glyph family's own
  pair: full where a workspace is, light where none is. Where you are
  is a plate with the number in two digits. A window that asks for you
  turns its place the attention color.
- Color means something: all that is well is the text color, the
  accent is only where you are, red is for what is wrong or records.
- The time stands alone, in bold, after a hairline; the date is in the
  time section. The notifications sign is always beside the time: the
  flag, or the moon in do not disturb, with the count while something
  waits.
- A level shows its gauge only when it is pinned: spark-shell bar pin
  and unpin take out, mic, light and wifi. The speaker is pinned from
  the start: its sign, its gauge, its percent. A change shows at once
  and its digits flow; BAR_MOTION=no stops the flow.
- spark-shell bar hide and show take a module off the bar and put it
  back (BAR_HIDE). BAR_PINS now names the pinned levels; a line from
  v0.147 is still read, and what it left out stays hidden.
- Under the pointer a thing becomes a chip in its own color, as the
  window controls do. With the keyboard on the bar, a line in the
  accent says where the keys are.
- A state is said by a sign's form and tone, never by a second sign
  beside it: muted is hollow in the text color, off and missing are
  dim, wrong is red. A reminder that is due is its sign alone, and the
  battery its number.
- The shell tells spark-bar facts, and spark-bar decides the look.
- The logo is the diamond in the chevron, on the bar and on the pad.

## v0.147

The bar is spark's own: spark-bar, a new component.

- spark-bar draws the bar on every screen, at the top or the bottom: the
  logo, the workspaces, then the modules, each in cells kept for it, so
  nothing moves when a value changes. At the default size it is 36 px
  tall with 16 px text and a 24 px logo.
- A workspace's number wears the glyph family's key frame: angle
  brackets in stone, {2} in star, [2] in banner. Star's triangles and
  banner's Roman numbers are gone.
- Sound is the first module you act on from the bar: the sign mutes, the
  gauge takes a click and the wheel, the percent opens the section. A
  device that is missing, or a change that fails, is said in the same
  cells.
- spark-shell bar pin and unpin choose what the bar shows (BAR_PINS). A
  bar short of width drops modules in BAR_OVERFLOW's order.
- Super+equal puts the keyboard on the bar: the arrows move, Enter acts,
  Esc leaves.
- spark-shell on desktop fetches spark-bar, pinned by sha256, and it is
  started again if it ends. Where it cannot run, sway's bar draws the
  line as before. With the tray on, sway's bar hosts the apps' icons
  alone, at the bar's end.

## v0.146.1

- A window that floats keeps the desktop's frame, so its buttons stay
  where they are. An app that draws its own, like Firefox, gives them up
  and shows the band every other window has.
- A terminal rounds its size down to whole characters; those leftover
  pixels are now split between the two sides, so a placed window sits
  with even gaps instead of a wider one at the right and the bottom.

## v0.146

Punctuation while you speak, and a better line when you stop.

- The words are typed with their punctuation and capitals as they are
  said. The word still being spoken is left plain, so the line never
  takes punctuation back.
- When the key is released a larger model writes the line again, for the
  words and the punctuation a streaming model cannot get right.
- Super+period held listens too, with VOICE_PREFIX and VOICE_SUFFIX
  around the words. Super+Space stays plain.
- Every title band ends in the voice meter: eight cells kept for it,
  empty at rest, the levels while it listens. A window name longer than
  its band is cut short, so nothing on the band moves.

## v0.145

The voice is a window's, like its buttons.

- Super+Space runs once a press, not again on every key repeat. Held, it
  listens; tapped, it opens home. That is the shared key working.
- Every title band carries the mic, and the words go to the window that
  has the focus, whatever it is. What they mean is the window's own
  affair.
- VOICE_PREFIX and VOICE_SUFFIX are typed before the first words and
  after the last, so a line can open a prompt of your own.

## v0.144

Voice: hold Super+Space and talk; the words land in the terminal's line.

- Hold Super+Space, or click the mic on a terminal's band: the words go in
  the line as you speak, settled words only, never sent. Release, or
  click again, and they stay.
- The ear, a new component (spark-ear), hears the microphone through
  ALSA and runs sherpa-onnx with a streaming FastConformer model for
  English; spark-shell on desktop fetches both, pinned by sha256.
- Measured on a desktop machine: a word is typed about a second after it
  is spoken, 5% of words come out wrong, the ear takes a sixth of one
  core while it listens and nothing when it does not, and the engine and
  its model are 170 MB on disk.
- VOICE=no leaves the voice out; VOICE_ENGINE names your own engine, a
  command that speaks the ear's contract.
- The mic is red in every palette; while listening it is a dot, with
  five bars that follow your voice. It closes by itself after a minute.
- The words come out in lower case, without punctuation: that is what
  this model gives.
- wtype joins the desktop's packages.

## v0.143

One name through winpad, and no button that does not click.

- The pad's six settings are WINPAD_PLACE, WINPAD_WIDTH,
  WINPAD_SIDE_WIDTH, WINPAD_HEIGHT, WINPAD_VIEW and WINPAD_BAND. A config
  that names them PAD_ is still read, and spark-shell on writes the new
  names once.
- On a machine with no winpad the titles are plain: no close, minimize
  or fill is drawn there.
- A winpad that ends by itself is started again. One stopped on purpose
  stays stopped.
- The update removes the three files spark-pad left in the runtime
  folder.

## v0.142

One window component, winpad, and buttons that move with their window.

- Close, minimize and fill sit at the band's left end, in that order,
  drawn by sway as the start of every title. A dragged window carries
  them.
- On the focused window the buttons wear the title's color, on the
  others each its own: red, yellow and green from the palette. The one
  under the pointer lights as a chip in its color.
- The pad component is winpad now, under one name: the crate, the shell
  module and the files it keeps while it runs. Its three jobs have a
  file each: the pad for the minimized windows, the buttons, and the
  focus order. The pad keeps its name as the place where minimized
  windows wait.
- winpad lays the placed windows out again when a screen changes; the
  bar no longer does.

## v0.141

The focused window wears the accent, and the glyphs follow the window.

- The focused title band and its frame are the palette's accent, with
  the ground's color as text, as the bar's workspace block; the other
  bands stay four percent above the ground.
- The pad reads sway's tree the moment a window command has moved a
  window, told by a tick, and every tenth of a second for two seconds
  after any window event; its backstop is half a second. The glyphs no
  longer trail a placed window.

## v0.140.1

- An update to v0.140 in a running desktop left the pad off until the
  next login, so the title bands had no minimize, fill and close glyphs.
  sway starts the pad when it starts, and a reload does not start it
  again. `spark-shell on` now has sway start the pad, as login does,
  when the desktop is running and no pad is, so `spark-shell update`
  brings it up at once.

## v0.140

The window model: every window has a title band, the keys follow one
rule, and the pad draws the glyphs.

- Each window wears a title band with the app's name and what it shows,
  and a one-pixel frame in the band's own shade: the surface shade on
  the focused window, four percent above the ground on the others. The
  windows sit 8 pixels apart. The terminal's band says terminal and the
  folder the prompt is in.
- The keys: Super+arrow moves the focus, Super+Ctrl+arrow places the
  window (a half, a quarter, the whole screen past the top, the pad past
  the bottom), Super+Shift+arrow moves it in the tiling or to the next
  screen, Super+PageUp/PageDown the workspace before or after. Super+Tab
  goes back to the window before, and again to the one before that.
  Super+m minimizes, Super+q closes. A free window fills the screen or
  goes to the pad in one press.
- The pad runs for the session: it draws the minimize, fill and close
  glyphs at the right end of every title band and takes their clicks,
  and it keeps the order the windows were focused in.
- window place takes min; desktop window takes toggle, move and back.
- ALPHA defaults to 0.95: the windows are nearly solid.

## v0.139

The compositor and the terminal are spoken to through one module each,
and the desktop stays on.

- src/compositor.sh and src/terminal.sh are the only modules that name
  sway, its tools and foot, and lib/compositor.py the only helper; the
  module check refuses any other that does. Each implements a stated
  contract, so another compositor or terminal is one module behind the
  same calls.
- check has two new rows: the compositor and the terminal in use.
- Always on: the lock timer locks and no longer turns the display off;
  the idle screen is the resting state.
- CI times each family's package install and writes the seconds to the
  job summary.

## v0.138

The long functions are short ones with names, and the layout's state
files carry the layout's name. No change in behavior.

- The eight functions over 100 lines are each under 60 now: a
  dispatcher and named helpers. panel_rows and panel_act have one
  helper a section, tool_spec one a domain, provide_one and
  provide_call one a phase of a call, cmd_on and cmd_check_lines one a
  row, provide_files_call one a kind of step. The longest function in
  the shell is 96 lines.
- The layout's state files are layout.last and layout.pending; a file
  under the old name is moved to the new one once, on the next run.
- The credits name the five Monaspace faces the setup installs.
- The brand animation's frames and the script that drew them leave the
  tree: nothing in spark-shell used them.

## v0.137

Names say what things are, and every path written in the tree exists.
No change in behavior.

- test/paths_check.py scans the tracked files for references into the
  tree's folders and fails on any that names nothing; CI and the
  pre-push gate run it.
- The wallpaper crate's folder is component/wallpaper (the binary stays
  spark-wallpaper); the override SPARK_SHELL_WALLPAPER replaces
  SPARK_SHELL_PLAYER, which is still read for one release; the variable
  that says where a layout opens is LAYOUT_ON, with the values desktop
  and terminal.
- The shell modules are named by their domain: config, setup, undo, ask,
  rows, devices and facts replace read, verbs, step, want, provide,
  probes and machine; system.sh is notifications, storage and power; the
  layout code says layout_ where it said desk_.
- The python helpers are wifi, reminders, launch, running, terminal,
  dhcp, bluetooth and layout, with lib/shim/ for the terminal shim; the
  tests follow.
- The dialog crate keeps its login screen in login/ (mod, ui, run) and
  its animation module under that name.
- The three crates carry the release's version, a description without
  the brand and the repository.

## v0.136

The shell script is split into modules with declared interfaces. No
change in behavior apart from a few words in the help text and rows.

- Each module in src/ declares the globals it reads from other modules
  and the ones it sets at source time; test/modules_check.py verifies
  the declarations, flags functions that are never called and flags
  top-level references to modules sourced later. CI and the pre-push
  gate run it.
- core.sh is sourced first and holds the paths, the row printers, the
  CLI flags and the signal traps. font_quiet.sh and session.sh are
  merged into their domains; sources.sh is renamed sections.sh;
  tools.sh and files.sh are split into tools.sh, mcp.sh, files.sh,
  preview.sh and files_provider.sh. Six unused functions are removed.
- The help text and user-facing rows refer to the desktop, the terminal
  and the login screen instead of the underlying programs; rows that
  name a package to install keep the package name.
- The animation scripts move to lib/ and write to gallery/animation and
  the brand frames' folder by default.
- Comments in the ten largest modules are cut by half.

## v0.135

The record starts here.
