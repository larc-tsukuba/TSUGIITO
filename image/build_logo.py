"""Build the TSUGIITO logo and icon.

Wordmark: "TSUGIITO" in Comfortaa Bold (SIL Open Font License 1.1, https://github.com/google/fonts/tree/main/ofl/comfortaa),
converted to outlines so that no font is needed to display the logo; colour #241f31.
Mark: a sheet bend (hitoe-tsugi) joining the orange thread of the underexplored gene (left) and the blue thread of
the known gene (right); each thread is one path, and crossings are white gaps in the lower thread; see knot.py.
Usage: python image/build_logo.py path/to/Comfortaa[wght].ttf
Outputs (image/): tsugiito-logo.svg, tsugiito-logo.png, tsugiito-icon.svg, tsugiito-icon.png;
docs/favicon.svg and docs/img/tsugiito-logo.svg.
"""
import shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import knot  # noqa: E402
import make_logo  # noqa: E402

RSVG = shutil.which("rsvg-convert")


def main(font):
    word, _ = make_logo.wordmark(font, "TSUGIITO", 100, 30, 25, {"wght": 700}, 1.2)
    logo = (f'<svg xmlns="http://www.w3.org/2000/svg" width="800" height="368" viewBox="0 0 200 92">\n'
            f'<title>TSUGIITO</title>\n{word}\n<g transform="translate(0 -5)">\n{knot.mark(uid="logo")}\n</g>\n</svg>\n')
    icon = (f'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="66 36 64 64">\n'
            f'<title>TSUGIITO</title>\n<rect x="66" y="36" width="64" height="64" rx="12" fill="#ffffff"/>\n{knot.mark(line=4.2, clearance=1.0, uid="icon", bead=0)}\n</svg>\n')
    (HERE / "tsugiito-logo.svg").write_text(logo)
    (HERE / "tsugiito-icon.svg").write_text(icon)
    web = HERE.parent / "docs"
    (web / "img").mkdir(exist_ok=True)
    shutil.copy(HERE / "tsugiito-logo.svg", web / "img" / "tsugiito-logo.svg")
    shutil.copy(HERE / "tsugiito-icon.svg", web / "favicon.svg")
    if RSVG:
        subprocess.run([RSVG, "-w", "2000", "-b", "white", str(HERE / "tsugiito-logo.svg"), "-o", str(HERE / "tsugiito-logo.png")], check=True)
        subprocess.run([RSVG, "-w", "512", str(HERE / "tsugiito-icon.svg"), "-o", str(HERE / "tsugiito-icon.png")], check=True)
    print("wrote logo and icon")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/claude-1000/fonts/Comfortaa.ttf")
