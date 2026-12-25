# draw.py: the boot screen's pictures for plymouth's two-step style, a folder a language. Needs rsvg-convert and
# Monaspace Neon. A changed word is one line of WORDS; the GRUB lines are LANG/grub.txt. Another renderer draws
# other edges: redraw every picture together, then pin the new sums in src/quiet.sh (screen_sums).
# The lines sit at the top left, where GRUB writes its first line: all four alignments of the theme are 0 and the
# margin is in the pictures, as black. Letters: 13 px, one every 8 pixels, #aaaaaa, the first at x 10, baseline 23.
# throbber-0001.png to 0007: the loading line with one to seven dots. Two-step centers it on the corner, so only its
# lower right quarter shows, and the words are there. lock.png: "disk password:"; lock-unlock.png: "unlock disk:",
# installed as lock.png for anything but one disk with a typed password. entry.png: black. bullet.png: the star.
import os, subprocess
here = os.path.dirname(os.path.abspath(__file__))
CELL, LEFT, BASE = 8, 10, 23   # GRUB's cell width, its first column, its first line's baseline
WORDS = {   # loading, one disk with a typed password, anything else
    'en': ('loading operating system', 'disk password:', 'unlock disk:'),
    'pt_BR': ('carregando o sistema operacional', 'senha do disco:', 'desbloquear o disco:'),
    'es': ('cargando el sistema operativo', 'contrase\u00f1a del disco:', 'desbloquear el disco:'),
}
def draw(path, w, h, s='', x=0, y=0):   # each letter at its own place, so no font moves the line
    xs = ' '.join(str(x + i * CELL) for i in range(len(s))) or '0'
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}"><rect width="100%" height="100%" fill="#000"/>'
           f'<text font-family="Monaspace Neon, monospace" font-size="13" fill="#aaaaaa" x="{xs}" y="{y}">{s}</text></svg>')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(['rsvg-convert', '-o', path], input=svg.encode(), check=True)
for lang, (load, password, unlock) in WORDS.items():
    half = LEFT + CELL * (len(load) + 8) + 10
    for n in range(1, 8):
        draw(f'{here}/{lang}/throbber-{n:04d}.png', 2 * half, 80, f'{load} ' + '.' * n, half + LEFT, 40 + BASE)
    for name, s in (('lock', password), ('lock-unlock', unlock)):
        draw(f'{here}/{lang}/{name}.png', LEFT + CELL * (len(s) + 1), 40, s, LEFT, BASE)
draw(f'{here}/entry.png', 320, 40)
draw(f'{here}/bullet.png', CELL, 16, '*', 0, 10)   # baseline 10: the star level with the words' middle (13 drew it 3 px low)
