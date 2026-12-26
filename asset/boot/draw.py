# draw.py: the boot screen's pictures for plymouth's two-step style, a folder a language. Needs rsvg-convert and
# Monaspace Neon. A changed word is one line of WORDS; the GRUB lines are LANG/grub.txt. Another renderer draws
# other edges: redraw every picture together, then pin the new sums in src/quiet.sh (screen_sums).
# Plymouth draws nothing but the disk's question: GRUB writes the loading line. The question sits at the top left with
# GRUB's margin (one empty line on top, two spaces): all four alignments of the theme are 0 and the margin is in the
# pictures, as black. Letters: 13 px, one every 8 pixels, #aaaaaa, the first at x 26, baseline 39.
# throbber-0001.png: one black pixel, the only frame. lock.png: "disk password:"; lock-unlock.png: "unlock disk:",
# installed as lock.png for anything but one disk with a typed password. entry.png: black. bullet.png: the star.
import os, subprocess
here = os.path.dirname(os.path.abspath(__file__))
CELL, LEFT, BASE = 8, 10 + 2 * 8, 23 + 16   # GRUB's cell width; its first column and first line's baseline, past two spaces and an empty line
WORDS = {   # one disk with a typed password, anything else
    'en': ('disk password:', 'unlock disk:'),
    'pt_BR': ('senha do disco:', 'desbloquear o disco:'),
    'es': ('contrase\u00f1a del disco:', 'desbloquear el disco:'),
}
def draw(path, w, h, s='', x=0, y=0):   # each letter at its own place, so no font moves the line
    xs = ' '.join(str(x + i * CELL) for i in range(len(s))) or '0'
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#000"/>'
           f'<text font-family="Monaspace Neon, monospace" font-size="13" fill="#aaaaaa" x="{xs}" y="{y}">{s}</text></svg>')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(['rsvg-convert', '-o', path], input=svg.encode(), check=True)
for lang, (password, unlock) in WORDS.items():
    for name, s in (('lock', password), ('lock-unlock', unlock)):
        draw(f'{here}/{lang}/{name}.png', LEFT + CELL * (len(s) + 1), 56, s, LEFT, BASE)
draw(f'{here}/throbber-0001.png', 1, 1)
draw(f'{here}/entry.png', 320, 40)
draw(f'{here}/bullet.png', CELL, 16, '*', 0, 10)   # baseline 10: the star level with the words' middle (13 drew it 3 px low)
