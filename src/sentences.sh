# shellcheck extended-analysis=false
# --- a row's sentence (#a6-home-redesign, lines 131 and 157): what a setting does, written for a person in home's
# lowercase voice, never its tool's description. The dialog says it on the line above the keys and in full screen's
# third column. A row whose provider says a line of its own keeps it.
# sets: ROW_SAID ROW_SENTENCES ROW_SENTENCE_STARTS
# By the row's id. No sentence holds an apostrophe: the table is one quoted word of sh.
ROW_SENTENCES='{
  "bar:bottom": "the bar along the bottom of the screen.",
  "bar:move default": "the bar as it came: its order, its hidden modules, its pins and its gauges.",
  "bar:off": "no bar: the whole screen is for your windows. Super still opens home.",
  "bar:row:size": "how large the words and signs on the bar are; auto follows the text.",
  "bar:row:workspaces": "how many workspaces the bar shows a number for.",
  "bar:row:show": "the places on the bar as icons, as names, or as the theme draws them.",
  "bar:row:tray": "the icons other apps put on the bar, such as a chat app.",
  "bar:row:motion": "the bar moves as things change: a gauge fills, a sign fades.",
  "bar:row:pad-place": "where the pad of minimized windows stands.",
  "bar:row:pad-width": "how wide the pad is along its edge.",
  "bar:row:pad-side": "how wide the pad is when it stands at a side.",
  "bar:row:pad-height": "how tall the pad is.",
  "bar:row:pad-show": "the windows on the pad as icons, as names, or as the theme draws them.",
  "bar:row:pad-band": "a band of the theme color behind the pad.",
  "display:idle": "how long the screen stays on when nobody uses it.",
  "display:lock": "how long after the screen goes dark the session locks.",
  "home:row:size": "how large the words in home are.",
  "home:row:show": "apps as icons, as names, or both.",
  "home:row:app-spacing": "how much air stands between the apps.",
  "home:row:semantic": "search finds what words mean, not only the words.",
  "home:row:clipboard": "home keeps what you copy, to paste it again later.",
  "home:row:attach": "a file can go with a question to spark.",
  "home:row:types": "the kinds of file that can go with a question.",
  "home:row:model": "spark answers questions here; off, home only finds.",
  "home:row:talk": "how you talk to spark: a click on the mic, or off.",
  "out:switch:mute": "no sound from this output until it is on again.",
  "out:adjust 5": "the sound a step louder.",
  "out:adjust -5": "the sound a step quieter.",
  "mic:switch:mute": "the microphone hears nothing until it is on again.",
  "mic:adjust 5": "the microphone a step more sensitive.",
  "mic:adjust -5": "the microphone a step less sensitive.",
  "bt:scan": "look for devices nearby that can be paired.",
  "keyboard:add": "another layout, to switch to while you type.",
  "keyboard:row:repeat-delay": "how long a key is held before it repeats.",
  "keyboard:row:repeat-rate": "how fast a held key repeats.",
  "keyboard:row:caps-lock": "what the Caps Lock key does.",
  "keyboard:row:compose-key": "the key that starts an accent or a symbol.",
  "keyboard:switch:screen": "a keyboard on the screen, for a touch screen.",
  "mouse:row:speed": "how fast the pointer moves.",
  "mouse:row:acceleration": "whether a quick move takes the pointer further.",
  "mouse:row:natural-scroll": "the page follows your finger, as on a phone.",
  "mouse:row:scroll-speed": "how far one turn of the wheel scrolls.",
  "mouse:row:primary-button": "the button that clicks: left, or right for the left hand.",
  "touchpad:row:speed": "how fast the pointer moves.",
  "touchpad:row:tap-to-click": "a tap on the touchpad clicks.",
  "touchpad:row:natural-scroll": "the page follows your fingers, as on a phone.",
  "touchpad:row:scroll-speed": "how far one stroke of two fingers scrolls.",
  "touchpad:row:right-click": "how a right click is made: two fingers, or the corner.",
  "touchpad:row:off-while-typing": "the touchpad rests while you type.",
  "touchpad:row:off-with-mouse": "the touchpad rests while a mouse is plugged in.",
  "scanners:find": "look again for scanners on this computer and the network.",
  "power:switch:battery_warning": "a notice at 15% and at 5%.",
  "power:switch:battery_shutdown": "the computer shuts down at 3%, before the battery is empty.",
  "theme:save": "keep this look as a theme of yours, by a name.",
  "theme:row:wallpaper-motion": "the wallpaper moves where the theme has a moving one.",
  "theme:row:transparency": "how much of the wallpaper shows through windows.",
  "theme:row:text-size": "how large the words are in terminals and home.",
  "theme:row:icon-set": "the signs the bar and home draw: Stone, Star or Banner."
}'
# By the start of the row's id, for rows that carry a device or a network in it.
ROW_SENTENCE_STARTS='[
  ["bt:switch:power:", "bluetooth on this computer; off, no device connects."],
  ["bt:disconnect ", "disconnect this device. it stays paired."],
  ["bt:pair ", "pair this device, then it connects."],
  ["wifi:hidden", "join a network that hides its name. you type the name and the password."],
  ["out:use ", "play the sound here."],
  ["language:use ", "home and the desktop in this language."]
]'
# ROW_SAID: a jq definition, sentenced($t), that gives each row with no line of its own its sentence in the language
# whose words $t holds (lang_json's catalog). A section's read runs it in the jq that writes its answer, after kinded.
ROW_SAID="def sentenced(\$t): $ROW_SENTENCES as \$s | $ROW_SENTENCE_STARTS as \$starts
    | def said: . as \$id | (\$s[\$id] // ([\$starts[] | select(.[0] as \$p | \$id | startswith(\$p)) | .[1]] | first));
    if (.rows | type) == \"array\" then .rows |= map((.id // \"\" | said) as \$w
        | if (.line // \"\") == \"\" and \$w != null then .line = (\$t[\$w] // \$w) else . end) else . end;"
