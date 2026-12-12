"""Build the TSUGIITO logo and icon.

Wordmark: "TSUGIITO" in Lexend SemiBold, weight 600 (SIL Open Font License 1.1, https://github.com/google/fonts/tree/main/ofl/lexend),
converted to outlines so that no font is needed to display the logo; colour #241f31. Lexend's capital I has serifs,
so "II" does not read as a Roman numeral; the I of ITO (thread) is drawn as a spool of thread (SPOOL_I).
Mark: a mizuhiki butterfly bow, orange cord of the underexplored gene on the left and blue cord of the known gene on
the right, with a bead for each gene at the end of its tail; see knot.py.
Usage: python image/build_logo.py path/to/Lexend[wght].ttf   (a static Lexend SemiBold file also works)
Outputs (image/): tsugiito-logo.svg, tsugiito-icon.svg; docs/favicon.svg and docs/img/tsugiito-logo.svg.
tsugiito-logo.png and tsugiito-icon.png are written when rsvg-convert is available.
"""
import shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import knot  # noqa: E402
import make_logo  # noqa: E402

RSVG = shutil.which("rsvg-convert")
# I of ITO as a spool: the two serifs of Lexend's I (font units, cap height 700) as the flanges and six windings
# of thread between them; drawn in place of the sixth letter of TSUGIITO
SPOOL_I = ('<rect x="73" y="0" width="384" height="129"/><rect x="73" y="571" width="384" height="129"/>'
           + "".join(f'<rect x="125" y="{y}" width="280" height="44" rx="22"/>' for y in (160, 228, 296, 364, 432, 500)))


def main(font):
    word, _ = make_logo.wordmark(font, "TSUGIITO", 100, 33, 25, {"wght": 600}, 2.0, custom={5: SPOOL_I})
    logo = (f'<svg xmlns="http://www.w3.org/2000/svg" width="800" height="368" viewBox="0 0 200 92">\n'
            f'<title>TSUGIITO</title>\n{word}\n<g transform="translate(10 35.2) scale(0.9)">\n{knot.mark()}\n</g>\n</svg>\n')
    icon = (f'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="50 -18 100 100">\n'
            f'<title>TSUGIITO</title>\n<rect x="50" y="-18" width="100" height="100" rx="18" fill="#ffffff"/>\n'
            f'{knot.mark(line=6.0, bead=7.0)}\n</svg>\n')
    (HERE / "tsugiito-logo.svg").write_text(logo, encoding="utf-8", newline="\n")
    (HERE / "tsugiito-icon.svg").write_text(icon, encoding="utf-8", newline="\n")
    web = HERE.parent / "docs"
    (web / "img").mkdir(exist_ok=True)
    shutil.copy(HERE / "tsugiito-logo.svg", web / "img" / "tsugiito-logo.svg")
    shutil.copy(HERE / "tsugiito-icon.svg", web / "favicon.svg")
    if RSVG:
        subprocess.run([RSVG, "-w", "2000", "-b", "white", str(HERE / "tsugiito-logo.svg"), "-o", str(HERE / "tsugiito-logo.png")], check=True)
        subprocess.run([RSVG, "-w", "512", str(HERE / "tsugiito-icon.svg"), "-o", str(HERE / "tsugiito-icon.png")], check=True)
    print("wrote logo and icon")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/claude-1000/fonts/Lexend.ttf")
