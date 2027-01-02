"""Build a local, Kitty-only Fastfetch face without changing shared Nerd glyphs."""
import shutil
import subprocess

from core.i18n import tr
from modules.fastfetch import show

FAMILY = "NiriFlow Fetch"
FILE = "NiriFlowFetch.ttf"


def build(source, target, codes):
    # Lazy imports keep the Fastfetch startup path and offline fallback lightweight.
    from fontTools import subset
    from fontTools.pens.transformPen import TransformPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib import TTFont

    font = TTFont(source, recalcTimestamp=False)
    options = subset.Options()
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.hinting = False
    options.drop_tables = [*options.drop_tables, "PfEd"]
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(unicodes=codes)
    subsetter.subset(font)
    cmap = font.getBestCmap()
    em = font["head"].unitsPerEm
    glyphs = font.getGlyphSet()
    # At 12 pt, JetBrains Mono has two 10 px cells for a 16 px em. Bound each
    # outline separately so wide batteries and tall logos both keep their shape.
    advance = round(1.24 * em)
    for name in {cmap[code] for code in codes}:
        glyph = font["glyf"][name]
        scale = min(1.30, advance / (glyph.xMax - glyph.xMin),
                    1.21 * em / (glyph.yMax - glyph.yMin))
        dx = round((advance - (glyph.xMin + glyph.xMax) * scale) / 2)
        dy = round(.33 * em - (glyph.yMin + glyph.yMax) * scale / 2)
        pen = TTGlyphPen(None)
        glyphs[name].draw(TransformPen(pen, (scale, 0, 0, scale, dx, dy)))
        scaled = pen.glyph()
        font["glyf"][name] = scaled
        scaled.recalcBounds(font["glyf"])
        font["hmtx"][name] = (advance, scaled.xMin)

    for record in font["name"].names:
        if record.nameID in (1, 3, 4, 6, 16, 21):
            value = FAMILY.replace(" ", "") if record.nameID == 6 else FAMILY
            record.string = value.encode(record.getEncoding())
    tables = [t for t in font["cmap"].tables if t.format == 12 and t.isUnicode()]
    if not tables:
        raise ValueError("no Unicode format 12 cmap")
    for table in tables:
        table.cmap = {codes[code]: cmap[code] for code in codes}
    font["cmap"].tables = tables
    font.save(target)
    with TTFont(target) as check:
        if set(check.getBestCmap()) != set(codes.values()):
            raise ValueError("incomplete Kitty icon map")


def prepare(root, stage, source, dest):
    codes, token = show.kitty_icon_map()
    try:
        if not source.is_file():
            source = subprocess.check_output(
                ["fc-match", "-f", "%{file}", "Symbols Nerd Font"], text=True, timeout=5).strip()
        family = subprocess.check_output(["fc-query", "-f", "%{family}", str(source)],
                                         text=True, timeout=5)
        if "Symbols Nerd Font" not in family.split(","):
            return ""
        folder = stage / dest
        folder.mkdir(parents=True)
        build(source, folder / FILE, codes)
        result = subprocess.check_output(["fc-query", "-f", "%{family}", str(folder / FILE)],
                                         text=True, timeout=5)
        if FAMILY not in result.split(","):
            raise ValueError("Kitty icon font not recognized")
        shutil.copyfile(root / "modules/fonts/Symbols-LICENSE.txt", folder / "LICENSE.txt")
        (folder / ".managed").touch()
    except (ImportError, OSError, KeyError, ValueError, ZeroDivisionError, subprocess.SubprocessError) as error:
        print(tr("Kitty Fastfetch: using standard icons ({0})").format(error))
        return ""
    return (f"symbol_map U+{min(codes.values()):X}-U+{max(codes.values()):X} {FAMILY}\n"
            f"env NIRIFLOW_KITTY_FETCH={token}\n")
