"""Rich text inside one text box: styled spans, paragraphs, lists and spacing.

A text layer with a ``rich`` record draws several styles in one box. ``layer["text"]`` stays the
plain text (variables, search, checks and timelines read it); ``rich`` adds:

``spans``       ``[{"text", <character style overrides>}]`` whose texts concatenate to the text
``paragraphs``  one settings object per line of the text (lists, alignment, spacing, indent)
``line_height`` (a multiple of the font size, from the line-height table for new layers),
``line_basis`` (``"size"`` on layers made since 0.23; older layers, without it, multiply the font's own
line pitch and default to 1.2), ``paragraph_spacing`` (px after each paragraph), ``list_indent`` (px)
``font_variants`` ``{"bold", "italic", "bold_italic"}`` registered font names

Character styles override the layer's own font, size and color: ``bold``, ``italic``,
``underline``, ``strike``, ``color``, ``size``, ``font``, ``highlight``, ``baseline`` (super or
sub), ``tracking`` (extra px between letters) and ``small_caps``. Bold and italic use a registered
variant when one exists (``inter-700``, ``inter-400-italic``, or ``font_variants``) and are
synthesized otherwise; small caps use the font's own small capitals (OpenType ``smcp``) or are
synthesized. One shaped layout (``layout``) feeds PNG, SVG, PDF and PPTX output, and applies the
layer's ``hanging_punctuation``.
"""

from copy import deepcopy
from dataclasses import dataclass, field
import io
import math
import re
import unicodedata
import xml.etree.ElementTree as ET

from .constants import PROOFING_FONT
from .errors import VixlError, require
from .model import finite
from .notices import note

STYLE_KEYS = ("bold", "italic", "underline", "strike", "color", "size", "font", "highlight", "baseline", "tracking",
              "small_caps", "rise", "rotate")
FLAGS = ("bold", "italic", "underline", "strike", "super", "sub", "small-caps", "accent", "accent-bg")
# The accent flags as styles: the palette's accent text color, or accent ink on an accent highlight.
ACCENT = {"color": "@accent-text"}
ACCENT_BACKGROUND = {"highlight": "@accent", "color": "@on-accent"}
PARAGRAPH_KEYS = ("list", "level", "align", "space_before", "space_after", "indent", "line_height", "start")
ROOT_KEYS = ("spans", "paragraphs", "line_height", "line_basis", "paragraph_spacing", "list_indent", "font_variants",
             "ink_box")
BULLETS = ("•", "◦", "▪", "‣")
MAX_SPANS = 4000
SYNTHETIC_SKEW = math.tan(math.radians(12))
SVG = "{http://www.w3.org/2000/svg}"


def plain(rich):
    return "".join(span["text"] for span in rich["spans"])


def paragraph_count(text):
    return text.count("\n") + 1


def normalize_spans(spans):
    """Merge neighbouring spans with identical styles and drop empty ones."""
    result = []
    for span in spans:
        if not span.get("text"):
            continue
        style = {k: v for k, v in span.items() if k != "text" and v not in (None, False)}
        if result and {k: v for k, v in result[-1].items() if k != "text"} == style:
            result[-1]["text"] += span["text"]
        else:
            result.append({"text": span["text"], **style})
    return result or [{"text": ""}]


INLINE = re.compile(
    r"\[(?P<btext>[^\]\n]*)\]\{(?P<battrs>[^}\n]*)\}"   # [text]{color=#f00 size=40 bold}
    r"|\*\*\*(?P<bolditalic>.+?)\*\*\*"
    r"|\*\*(?P<bold>.+?)\*\*"
    r"|__(?P<under>.+?)__"
    r"|~~(?P<strike>.+?)~~"
    r"|==(?P<mark>.+?)=="
    r"|\^(?P<sup>[^\^\s]+)\^"
    r"|~(?P<sub>[^~\s]+)~"
    r"|(?<![\w*])\*(?P<italic>[^*\n]+?)\*(?![\w*])"
    r"|(?<![\w_])_(?P<italic2>[^_\n]+?)_(?![\w_])"
)


def _attributes(text):
    """``color=#f00 size=40 font=heading bold italic small-caps accent`` → a style dict."""
    style = {}
    for token in re.findall(r'([\w-]+)=("[^"]*"|\S+)|([\w-]+)', text):
        key, value, flag = token
        if flag:
            flag = flag.replace("_", "-")
            require(flag in FLAGS, f"Unknown rich-text flag {flag!r}; flags are {', '.join(FLAGS)}", field="markdown",
                    allowed=list(FLAGS))
            if flag in ("super", "sub"):
                style["baseline"] = flag
            elif flag == "small-caps":
                style["small_caps"] = True
            elif flag == "accent":
                style.update(ACCENT)
            elif flag == "accent-bg":
                style.update(ACCENT_BACKGROUND)
            else:
                style[flag] = True
            continue
        value = value.strip('"')
        require(key in ("color", "size", "font", "highlight", "tracking", "baseline", "rise", "rotate", "scale"),
                f"Unknown rich-text attribute {key!r}; use color, size, font, highlight, tracking, baseline, rise, "
                "rotate or scale", field="markdown")
        numeric = key in ("size", "tracking", "rise", "rotate", "scale") and re.fullmatch(r"-?\d+(\.\d+)?", value)
        style[key] = float(value) if numeric else value
    return style


def _inline(text, base=None):
    """Spans for one line of Markdown-like inline markup."""
    base = base or {}
    spans, cursor = [], 0
    for match in INLINE.finditer(text):
        if match.start() > cursor:
            spans.append({"text": text[cursor:match.start()], **base})
        if match.group("btext") is not None:
            spans.extend(_inline(match.group("btext"), {**base, **_attributes(match.group("battrs"))}))
        else:
            group = match.lastgroup
            inner = match.group(group)
            extra = {"bolditalic": {"bold": True, "italic": True}, "bold": {"bold": True}, "under": {"underline": True}, "strike": {"strike": True},
                     "mark": {"highlight": "#fff176"}, "sup": {"baseline": "super"}, "sub": {"baseline": "sub"},
                     "italic": {"italic": True}, "italic2": {"italic": True}}[group]
            spans.extend(_inline(inner, {**base, **extra}))
        cursor = match.end()
    if cursor < len(text):
        spans.append({"text": text[cursor:], **base})
    return spans


def parse_markdown(markdown):
    """Spans and paragraph settings from a small Markdown dialect. Each line is a paragraph.

    ``- item`` / ``* item`` / ``+ item`` bullets and ``1. item`` numbers (indent two spaces or a tab
    per level), ``# `` to ``### `` headings (bold, larger), ``**bold**``, ``*italic*``,
    ``__underline__``, ``~~strike~~``, ``==highlight==``, ``^super^``, ``~sub~`` and
    ``[text]{color=#e33 size=40 font=heading bold}``. A backslash escapes a marker character."""
    require(isinstance(markdown, str) and len(markdown) <= 100000, "markdown must be text up to 100000 characters",
            field="markdown")
    spans, paragraphs = [], []
    escapes = {}

    def protect(match):
        key = f"\ue000{len(escapes)}\ue001"
        escapes[key] = match.group(1)
        return key

    lines = re.sub(r"\\([*_~=^\[\]{}#\\-])", protect, markdown.replace("\r\n", "\n")).split("\n")
    for index, line in enumerate(lines):
        settings = {}
        expanded = line.replace("\t", "  ")
        indent = len(expanded) - len(expanded.lstrip(" "))
        body = expanded.lstrip(" ")
        heading = re.match(r"(#{1,3})\s+", body)
        bullet = re.match(r"[-*+]\s+", body)
        number = re.match(r"(\d{1,6})[.)]\s+", body)
        base = {}
        if heading:
            body = body[heading.end():]
            level = len(heading.group(1))
            base = {"bold": True, "scale": (1.6, 1.3, 1.15)[level - 1], "_stage": f"h{level}"}
        elif bullet:
            body = body[bullet.end():]
            settings = {"list": "bullet", "level": min(8, indent // 2)}
        elif number:
            body = body[number.end():]
            settings = {"list": "number", "level": min(8, indent // 2)}
            if int(number.group(1)) != 1:
                settings["start"] = int(number.group(1))
        line_spans = _inline(body, base)
        for key, value in escapes.items():
            for span in line_spans:
                span["text"] = span["text"].replace(key, value)
        if index:
            spans.append({"text": "\n"})
        spans.extend(line_spans)
        paragraphs.append(settings)
    return spans, paragraphs


def resolve_scale(spans, size):
    """Heading ``scale`` markers become concrete sizes relative to the base size."""
    for span in spans:
        if "scale" in span:
            factor = span.pop("scale")
            span.setdefault("size", round(size * factor, 2))
    return spans


def validate_rich(rich, state, text=None):
    """Validate a stored rich record (on load and on every commit)."""
    from .design import resolve_color
    from .render import color

    require(isinstance(rich, dict) and not set(rich) - set(ROOT_KEYS), "Invalid rich text record", "invalid_project")
    spans = rich.get("spans")
    require(isinstance(spans, list) and 1 <= len(spans) <= MAX_SPANS, f"Rich text needs 1–{MAX_SPANS} spans",
            "invalid_project")
    for span in spans:
        require(isinstance(span, dict) and isinstance(span.get("text"), str) and not set(span) - {"text", *STYLE_KEYS},
                "Invalid rich text span", "invalid_project")
        validate_style(span, state)
    joined = plain(rich)
    if text is not None:
        require(joined == text, "Rich text spans do not match the layer text", "invalid_project")
    paragraphs = rich.get("paragraphs", [])
    require(isinstance(paragraphs, list) and len(paragraphs) == paragraph_count(joined),
            "Rich text needs one paragraph entry per line", "invalid_project")
    for item in paragraphs:
        validate_paragraph(item)
    require(isinstance(rich.get("ink_box", False), bool), "ink_box must be true or false", "invalid_project")
    finite(rich.get("line_height", 1.2), "line_height", 0.5, 5)
    require(rich.get("line_basis", "size") == "size", "Invalid rich text line_basis", "invalid_project")
    finite(rich.get("paragraph_spacing", 0), "paragraph_spacing", 0, 2000)
    finite(rich.get("list_indent", 0), "list_indent", 0, 2000)
    variants = rich.get("font_variants", {})
    require(isinstance(variants, dict) and not set(variants) - {"bold", "italic", "bold_italic"}
            and all(isinstance(v, str) for v in variants.values()), "Invalid font_variants", "invalid_project")
    for key in ("color", "highlight"):
        for span in spans:
            if key in span:
                color(resolve_color(span[key], state))


def validate_style(style, state):
    for key in ("bold", "italic", "underline", "strike", "small_caps"):
        if key in style:
            require(isinstance(style[key], bool), f"{key} must be true or false", field=key)
    if "size" in style:
        finite(style["size"], "size", 1, 4096)
    if "tracking" in style:
        finite(style["tracking"], "tracking", -1000, 1000)
    if "rise" in style:
        finite(style["rise"], "rise", -1000, 1000)
    if "rotate" in style:
        finite(style["rotate"], "rotate", -180, 180)
    if "scale" in style:
        finite(style["scale"], "scale", 0.1, 10)
    if "baseline" in style:
        require(style["baseline"] in ("super", "sub", "normal"), "baseline must be super, sub or normal", field="baseline")
    if "font" in style:
        require(isinstance(style["font"], str) and 0 < len(style["font"]) <= 300, "Invalid span font", field="font")


def validate_paragraph(item):
    require(isinstance(item, dict) and not set(item) - set(PARAGRAPH_KEYS), "Invalid paragraph settings",
            field="paragraphs")
    require(item.get("list", "none") in ("none", "bullet", "number"), "list must be none, bullet or number", field="list")
    level = item.get("level", 0)
    require(isinstance(level, int) and 0 <= level <= 8, "level must be 0–8", field="level")
    require(item.get("align", "left") in ("left", "center", "right", "justify"),
            "align must be left, center, right or justify", field="align")
    for key, high in (("space_before", 2000), ("space_after", 2000), ("indent", 4000)):
        if key in item:
            finite(item[key], key, 0, high)
    if "line_height" in item:
        finite(item["line_height"], "line_height", 0.5, 5)
    if "start" in item:
        require(isinstance(item["start"], int) and 0 <= item["start"] <= 999999, "start must be a whole number", field="start")


def _registered_name(state, font):
    for name, asset in state.get("fonts", {}).items():
        if asset == font:
            return name
    return None


def variant_font(project, base_font, bold, italic, rich):
    """(font value, synthetic bold, synthetic italic) for a style."""
    if not bold and not italic:
        return base_font, False, False
    fonts = project.state.get("fonts", {})
    variants = rich.get("font_variants", {})
    key = "bold_italic" if bold and italic else "bold" if bold else "italic"
    if variants.get(key) in fonts:
        return fonts[variants[key]], False, False
    name = _registered_name(project.state, base_font)
    match = re.fullmatch(r"(.+)-(\d{3})(-italic)?", name or "")
    if match:
        family, weight, slanted = match[1], int(match[2]), bool(match[3])
        weights = [700, 800, 600, 900] if bold else [weight]
        for w in weights:
            candidate = f"{family}-{w}{'-italic' if italic or slanted else ''}"
            if candidate in fonts:
                return fonts[candidate], False, False
        if italic and not slanted:
            for w in weights:
                if f"{family}-{w}" in fonts:
                    return fonts[f"{family}-{w}"], False, True
        if bold:
            candidate = f"{family}-{weight}{'-italic' if italic else ''}"
            if candidate in fonts:
                return fonts[candidate], True, False
    return base_font, bold, italic


def style_font_data(project, font, text):
    """Font bytes for a font value, with document and bundled fallbacks when ``text`` needs them."""
    from .text import font_data
    from .variables import RESOLVED
    return font_data(project, {"font": font, "size": 12, "text": text, RESOLVED: True})


@dataclass
class Placed:
    """One positioned glyph: ``x`` and ``y`` are its pen position (baseline) in box pixels."""

    data: bytes
    name: str
    x: float
    y: float
    size: float
    color: tuple
    text: str = ""
    bold: bool = False
    italic: bool = False
    line: int = 0  # index into Layout.lines
    hung: bool = False  # punctuation hanging_punctuation sets outside the line's edge
    # (degrees clockwise, pivot x, pivot y) for a word or letter turned by a span's ``rotate`` or the layer's
    # ``hand_set``. ``x`` and ``y`` stay the pen position before the turn, so runs and line metrics are unchanged.
    turn: tuple = None
    # (y, size) without the layer's ``hand_set`` variation: the layer's box follows these, so it does not move
    # when a word is edited or the seed changes.
    rest: tuple = None


@dataclass
class Layout:
    width: int
    height: int
    glyphs: list = field(default_factory=list)
    rects: list = field(default_factory=list)  # (x, y, w, h, rgba, kind)
    box: tuple = (0, 0, 0, 0)
    lines: list = field(default_factory=list)  # [(top, baseline, height, paragraph, descent)] for PPTX
    size_scale: float = 1.0
    word_breaks: list = field(default_factory=list)
    # {paragraph: [character offsets where a wrapped line starts]} for balance and pretty wrapping, whose
    # breaks PowerPoint cannot work out itself, so PPTX writes them as line breaks.
    breaks: dict = field(default_factory=dict)
    # {paragraph: px} the first line of a start-aligned paragraph hangs into the margin (hanging_punctuation),
    # which PPTX writes as a negative first-line indent.
    hangs: dict = field(default_factory=dict)


def _metrics(data):
    from .text import face

    primary = data[0] if isinstance(data, tuple) else data
    outline = face(primary)[0]
    upem = outline["head"].unitsPerEm
    return outline["hhea"].ascent / upem, outline["hhea"].descent / upem


def styled_spans(project, layer, variables=None):
    """Spans with every style resolved against the layer: font value, size, color and flags."""
    from .design import resolve_color
    from .render import color, document_variables, substitute
    from .variables import RESOLVED

    rich = layer["rich"]
    variables = {**document_variables(project), **(variables or {})}
    base_font = layer.get("font", PROOFING_FONT)
    result = []
    for span in rich["spans"]:
        text = span["text"] if layer.get(RESOLVED) else substitute(span["text"], variables)
        font = span.get("font", base_font)
        font, fake_bold, fake_italic = variant_font(project, font, span.get("bold", False), span.get("italic", False), rich)
        result.append({
            "text": text,
            "font": font,
            "size": float(span.get("size", layer.get("size", 48))),
            "color": color(resolve_color(span.get("color", layer.get("color", "white")), project.state, variables)),
            "highlight": color(resolve_color(span["highlight"], project.state, variables)) if span.get("highlight") else None,
            "underline": span.get("underline", False),
            "strike": span.get("strike", False),
            "baseline": span.get("baseline", "normal"),
            # A span's own tracking replaces the layer's.
            "tracking": float(span.get("tracking", layer.get("tracking", 0))),
            "rise": float(span.get("rise", 0)),
            "rotate": float(span.get("rotate", 0)),
            "small_caps": bool(span.get("small_caps")),
            "fake_bold": fake_bold,
            "fake_italic": fake_italic,
        })
    return result


def _paragraphs(spans):
    """Split styled spans into paragraphs at newlines."""
    paragraphs = [[]]
    column = 0
    for span in spans:
        parts = span["text"].split("\n")
        for i, part in enumerate(parts):
            if i:
                paragraphs.append([])
                column = 0
            if part:
                # Tabs use four-character stops, including text in preceding styled spans.
                expanded = (" " * (column % 4) + part).expandtabs(4)[column % 4:]
                paragraphs[-1].append({**span, "text": expanded})
                column += len(expanded)
    return paragraphs


def _marker(kind, level, number):
    if kind == "bullet":
        return BULLETS[level % len(BULLETS)]
    style = level % 3
    if style == 0:
        return f"{number}."
    if style == 1:
        letters = ""
        n = number
        while n > 0:
            n, r = divmod(n - 1, 26)
            letters = chr(97 + r) + letters
        return f"{letters}."
    numerals = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"),
                (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
    out, n = "", number
    for value, letters in numerals:
        while n >= value:
            out, n = out + letters, n - value
    return f"{out}."


HAND_SET_KEYS = ("seed", "unit", "rise", "rotate", "scale", "tracking")
HAND_SET_UNITS = ("word", "glyph")


def hand_variation(hand, index, size):
    """``(rise px, degrees, scale factor, tracking px)`` of the ``index``-th word or letter of a hand-set layer.
    Each unit draws its own numbers from the seed and its index, so changing one word leaves the others as they
    were. Amounts not given follow the size: 4% rise, 3 degrees, 6% scale, no tracking."""
    import random

    rng = random.Random(f"vixl-hand-set:{int(hand.get('seed', 0))}:{index}")
    rise, turn, grow, track = (rng.uniform(-1, 1) for _ in range(4))
    return (rise * float(hand.get("rise", 0.04 * size)), turn * float(hand.get("rotate", 3)),
            1 + grow * float(hand.get("scale", 0.06)), track * float(hand.get("tracking", 0)))


def _tokens(project, paragraph, scale, hand=None, counter=None):
    """Shaped words and spaces: [(kind, glyphs, width, style, ascent, descent)]. ``hand`` (the layer's
    ``hand_set``) varies each word or letter; ``counter`` is the one-item running count of units in the layer."""
    from .text import shape

    tokens = []
    for span in paragraph:
        for piece in re.findall(r" +|[^ ]+", span["text"]):
            size = em = span["size"] * scale * (0.65 if span["baseline"] in ("super", "sub") else 1)
            data = style_font_data(project, span["font"], piece)
            tracking = span["tracking"] * scale
            space = piece.isspace() and "\u00a0" not in piece
            rise, turn, units, lift = span["rise"] * scale, span["rotate"], None, 0.0
            if hand is not None and not space and hand.get("unit", "word") == "word":
                lift, tilt, grow, track = hand_variation(hand, counter[0], span["size"])
                counter[0] += 1
                size, tracking, lift, turn = size * grow, tracking + track * scale, lift * scale, turn + tilt
            glyphs, advance, trail = tracked(*shape(data, piece, size, span["small_caps"]), tracking)
            if hand is not None and not space and hand.get("unit", "word") == "glyph":
                # Each letter (HarfBuzz cluster; marks stay with their base) gets its own numbers. Its scale
                # changes the letter in place; its tracking moves the letters after it.
                units, moved, current = [], 0.0, None
                for index, glyph in enumerate(glyphs):
                    if glyph.text or index == 0:
                        if current is not None:
                            moved += current[3] * scale
                        current = hand_variation(hand, counter[0], span["size"])
                        counter[0] += 1
                    glyph.x += moved
                    units.append((current[0] * scale, current[1], current[2]))
                advance += moved
            ascent, descent = _metrics(data)
            tokens.append({"space": space, "glyphs": glyphs, "width": advance, "style": span, "size": size, "em": em,
                           "ascent": ascent * span["size"] * scale, "descent": descent * span["size"] * scale,
                           "data": data, "text": piece, "tracking": tracking, "trail": trail,
                           "rise": rise + lift, "turn": turn, "units": units,
                           "lift": lift if hand is not None and not space else None})
    return tokens


def tracked(glyphs, advance, tracking):
    """``(glyphs, advance, trail)`` with ``tracking`` px added after every character (HarfBuzz cluster, so
    marks stay on their base and a ligature counts once). ``advance`` includes the space after the last
    character, which is ``trail``: it separates this piece from the next on the line, and is dropped
    where a line ends, so tracked text measures, centres and right-aligns by its glyphs."""
    if not tracking or not glyphs:
        return glyphs, advance, 0.0
    count = 0
    for index, glyph in enumerate(glyphs):
        if glyph.text or index == 0:
            count += 1
        glyph.x += tracking * (count - 1)
    return glyphs, advance + tracking * count, tracking


def _split_word(project, token, width):
    """Break a word wider than the line at safe shaping boundaries."""
    from .text import clusters, mid_word, shape

    tracking = token.get("tracking", 0.0)
    small_caps = token["style"]["small_caps"]
    pieces, current, count = [], "", 0
    for cluster in clusters(token["data"], token["text"]):
        # A line ends after this piece, so its last character carries no tracking.
        if current and shape(token["data"], current + cluster, token["size"], small_caps)[1] + tracking * count > width:
            pieces.append(current)
            current, count = "", 0
        current += cluster
        count += 1
    if current:
        pieces.append(current)
    result = []
    for index, piece in enumerate(pieces):
        glyphs, advance, trail = tracked(*shape(token["data"], piece, token["size"], small_caps), tracking)
        result.append({**token, "glyphs": glyphs, "width": advance, "text": piece, "trail": trail, "units": None,
                       "word_break": index < len(pieces) - 1 and mid_word(piece, pieces[index + 1])})
    return result


def _wrap(project, tokens, limit, hang=(False, False)):
    """Greedy line breaking of shaped tokens at ``limit`` pixels (None: no wrapping). ``hang`` says whether
    punctuation hangs past a line's (start, end): what hangs needs no room inside the limit."""
    lines, current, x, lead = [], [], 0.0, 0.0
    for token in tokens:
        tail = _tail(token)[0] if hang[1] and limit is not None and not token["space"] else 0.0
        # A line ends at its last character: the tracking after it does not need room.
        if limit is not None and not token["space"] and current and x - lead + token["width"] - token["trail"] - tail > limit:
            while current and current[-1]["space"]:
                current.pop()
            lines.append(current)
            current, x, lead = [], 0.0, 0.0
        if hang[0] and not current and not token["space"]:
            lead = _lead([token])[0]
        if limit is not None and not token["space"] and not current and token["width"] - token["trail"] - lead - tail > limit:
            pieces = _split_word(project, token, limit)
            lines.extend([piece] for piece in pieces[:-1])
            token = pieces[-1]
            lead = _lead([token])[0] if hang[0] and len(pieces) == 1 else 0.0
        current.append(token)
        x += token["width"]
    if current:
        lines.append(current)
    return [line for line in lines if line] or [[]]


def _words(line):
    """A line's words as runs of non-space tokens (a word can change style midway)."""
    words, current = [], []
    for token in line:
        if token["space"]:
            if current:
                words.append(current)
            current = []
        else:
            current.append(token)
    return words + ([current] if current else [])


def _rewrap(project, tokens, limit, greedy, wrap, hang=(False, False)):
    """``balance`` or ``pretty`` line breaks for a paragraph (see ``text.lines``, which plain text uses)."""
    from .text import narrowest_width

    widest = max((sum(t["width"] for t in word) for word in _words(tokens)), default=0)
    if widest > limit:
        return greedy
    if wrap == "balance":
        narrowest = narrowest_width(lambda width: len(_wrap(project, tokens, width, hang)), widest, limit)
        return _wrap(project, tokens, narrowest, hang) if narrowest < limit else greedy
    before, last = greedy[-2], greedy[-1]
    if len(_words(last)) != 1 or len(_words(before)) < 3:
        return greedy
    cut = max(i for i, token in enumerate(before) if token["space"]) + 1
    head = before[:cut]
    while head and head[-1]["space"]:
        head.pop()
    spaces = before[len(head):cut]
    moved = before[cut:] + spaces + last
    if sum(t["width"] for t in moved) > limit:
        return greedy
    return [*greedy[:-2], head, moved]


# hanging_punctuation sets these outside a line's aligned edge, so the letters line up with the margin: opening
# quotes and brackets (and a bullet with the space after it) at the start, closing quotes and brackets, stops and
# commas at the end.
HANG_BULLETS = frozenset("•◦▪‣")


def opens(char):
    return char in "\"'" or char in HANG_BULLETS or unicodedata.category(char) in ("Ps", "Pi")


def closes(char):
    return char in "\"'.," or unicodedata.category(char) in ("Pe", "Pf")


def hangable(text, align="left"):
    """Whether hanging punctuation can move anything in ``text``: an opening mark that starts a word, or for centred
    and right-aligned text a closing mark that ends one (lines break between words)."""
    last = len(text) - 1
    return any(opens(char) and (i == 0 or text[i - 1].isspace()) for i, char in enumerate(text)) or (
        align in ("center", "right") and any(closes(char) and (i == last or text[i + 1].isspace())
                                            for i, char in enumerate(text)))


def _lead(tokens):
    """``(width, glyphs)``: how far a line's opening punctuation reaches from its start, and how many glyphs of
    each leading token that is (by token index)."""
    first = tokens[0]
    glyphs = first["glyphs"]
    if first["space"] or not glyphs or not opens(first["text"][0]) or not glyphs[0].text \
            or not first["text"].startswith(glyphs[0].text):
        return 0.0, {}
    for index, glyph in enumerate(glyphs):
        if glyph.text and not all(opens(char) for char in glyph.text):
            return (glyph.x, {0: index}) if index else (0.0, {})
    # A token of punctuation alone (a bullet) hangs with the spaces after it.
    width, counts = first["width"], {0: len(glyphs)}
    for number, token in enumerate(tokens[1:], 1):
        if not token["space"]:
            break
        width += token["width"]
        counts[number] = len(token["glyphs"])
    return width, counts


def _tail(token):
    """``(width, first)``: how far a line's closing punctuation reaches back from its end, and the index of its
    first glyph in the line's last token."""
    glyphs = token["glyphs"]
    if token["space"] or not glyphs or not closes(token["text"][-1]):
        return 0.0, len(glyphs)
    first = len(glyphs)
    for index in range(len(glyphs) - 1, -1, -1):
        text = glyphs[index].text
        if text:
            if not all(closes(char) for char in text):
                break
            first = index
    if first == len(glyphs):
        return 0.0, first
    return token["width"] - token["trail"] - glyphs[first].x, first


def _hang(row, available):
    """``(lead, tail, hung)`` of a laid-out row: the punctuation hanging_punctuation sets past its start and end
    edge, and ``{(token, glyph)}`` of the glyphs that hang. Only an edge the row is aligned to hangs; list items
    keep their marker column."""
    tokens = row["tokens"]
    if not tokens or row["listed"]:
        return 0.0, 0.0, set()
    align = row["align"]
    justified = align == "justify" and available is not None and not row["last"] and any(t["space"] for t in tokens)
    lead, counts = _lead(tokens) if align in ("left", "justify", "center") else (0.0, {})
    hung = {(number, index) for number, count in counts.items() for index in range(count)}
    tail = 0.0
    if align in ("right", "center") or justified:
        number = len(tokens) - 1
        tail, first = _tail(tokens[number])
        if any((number, index) in hung for index in range(first, len(tokens[number]["glyphs"]))):
            tail = 0.0
        else:
            hung |= {(number, index) for index in range(first, len(tokens[number]["glyphs"]))}
    return lead, tail, hung


def layout(project, layer, *, width=None, scale=1.0, variables=None):
    """Lay out a rich text layer. ``width`` wraps lines (default: the text-layout box width);
    ``scale`` multiplies every size, indent and spacing (used to fit text to its box)."""
    from .lettering import view
    from .text import shape

    layer = view(project, layer, variables)
    rich = layer["rich"]
    spans = styled_spans(project, layer, variables)
    settings = rich.get("paragraphs") or []
    box = layer.get("text_layout") or {}
    if width is None and "width" in box:
        width = layer["width"]
    stroke = layer.get("stroke_width", 0)
    available = None if width is None else max(1.0, width - 2 * stroke)
    base_size = float(layer.get("size", 48)) * scale
    line_factor = float(rich.get("line_height", 1.2))
    # Since 0.23 line_height is a multiple of the font size and sets the whole pitch; older records multiply
    # the font's own pitch and add the layer's pixel spacing.
    by_size = rich.get("line_basis") == "size"
    spacing = 0.0 if by_size else float(layer.get("spacing", 0)) * scale
    after_default = float(rich.get("paragraph_spacing", 0)) * scale
    list_indent = float(rich["list_indent"]) * scale if rich.get("list_indent") else base_size * 1.4
    wrap = box.get("wrap", "greedy")
    hanging = bool(layer.get("hanging_punctuation"))
    from .lettering import hand_set

    hand, units = (layer["hand_set"] if hand_set(layer) else None), [0]

    # Pass 1: break every paragraph into lines.
    rows, counters, breaks = [], {}, {}
    word_breaks = []
    for index, paragraph in enumerate(_paragraphs(spans)):
        para = settings[index] if index < len(settings) else {}
        kind = para.get("list", "none")
        level = para.get("level", 0)
        marker = None
        if kind != "none":
            for key in [k for k in counters if k[0] > level or (k[0] == level and k[1] != kind)]:
                counters.pop(key)
            counters[(level, kind)] = counters.get((level, kind), para.get("start", 1) - 1) + 1
            marker = _marker(kind, level, counters[(level, kind)])
        else:
            counters.clear()
        left = float(para.get("indent", 0)) * scale + (level * list_indent if kind != "none" or level else 0)
        text_left = left + (list_indent if marker else 0)
        factor = float(para.get("line_height", line_factor))
        before = float(para.get("space_before", 0)) * scale
        after = float(para["space_after"]) * scale if "space_after" in para else after_default
        tokens = _tokens(project, paragraph, scale, hand, units)
        limit = None if available is None else max(1.0, available - text_left)
        align = para.get("align", layer.get("align", "left"))
        hang = ((align in ("left", "justify", "center"), align in ("right", "center")) if hanging and kind == "none"
                else (False, False))
        lines = _wrap(project, tokens, limit, hang)
        if wrap != "greedy" and len(lines) > 1:
            lines = _rewrap(project, tokens, limit, lines, wrap, hang)
            offsets, count = {}, 0
            for token in tokens:
                offsets[id(token)] = count
                count += len(token["text"])
            breaks[index] = [offsets[id(line[0])] for line in lines[1:] if line and id(line[0]) in offsets]
        for number, line in enumerate(lines):
            if line and line[-1].get("word_break"):
                word_breaks.append((index, number))
            if line:
                ascent = max(t["ascent"] for t in line)
                descent = min(t["descent"] for t in line)
            else:
                data = style_font_data(project, layer.get("font", PROOFING_FONT), " ")
                a, d = _metrics(data)
                ascent, descent = a * base_size, d * base_size
            rows.append({
                "tokens": line, "ascent": ascent, "descent": descent, "factor": factor,
                "em": max((t["em"] for t in line), default=base_size) if line else base_size,
                "marker": marker if number == 0 else None, "left": left, "text_left": text_left,
                "align": para.get("align", layer.get("align", "left")), "limit": limit,
                "last": number == len(lines) - 1, "before": before if number == 0 else 0.0,
                "after": after if number == len(lines) - 1 else 0.0, "paragraph": index,
                "listed": kind != "none", "first": number == 0,
            })

    # Pass 2: the container width (the box, or the widest line for auto-sized text).
    # A line ends at its last character: the tracking after it is not part of the line.
    contents = [sum(t["width"] for t in row["tokens"]) - (row["tokens"][-1]["trail"] if row["tokens"] else 0.0)
                for row in rows]
    # Hanging punctuation sits outside the edge, so a line is aligned and measured by what lies between.
    hangs = [_hang(row, available) if hanging else (0.0, 0.0, set()) for row in rows]
    visible = [content - lead - tail for content, (lead, tail, _) in zip(contents, hangs)]
    container = available if available is not None else max(
        [row["text_left"] + width for row, width in zip(rows, visible)] + [0.0])

    # Pass 3: place glyphs and decorations.
    result = Layout(0, 0, size_scale=scale, breaks=breaks, word_breaks=word_breaks)
    def overhang(row):
        # Tight leading (a line height below the font's own pitch) lets the first line's ascenders and
        # the last line's descenders reach past the line box; the layer box still holds them.
        return max(0.0, (row["ascent"] - row["descent"]) - row["em"] * row["factor"]) / 2 if by_size else 0.0

    y = float(stroke) + (overhang(rows[0]) if rows else 0.0)
    widest = 0.0
    for row, content, (lead, tail, hung) in zip(rows, visible, hangs):
        y += row["before"]
        natural = row["ascent"] - row["descent"]
        height = (row["em"] if by_size else natural) * row["factor"]
        baseline = y + row["ascent"] + (height - natural) / 2
        span_width = container - row["text_left"]
        extra, offset = 0.0, 0.0
        gaps = sum(1 for t in row["tokens"] if t["space"])
        if row["align"] == "center":
            offset = (span_width - content) / 2
        elif row["align"] == "right":
            offset = span_width - content
        elif row["align"] == "justify" and available is not None and not row["last"] and gaps:
            extra = (span_width - content) / gaps
        cursor = stroke + row["text_left"] + max(0.0, offset) - lead
        if lead and row["first"] and row["align"] in ("left", "justify"):
            result.hangs[row["paragraph"]] = lead
        if row["marker"] and row["tokens"]:
            first = row["tokens"][0]
            mstyle = first["style"]
            data = style_font_data(project, mstyle["font"], row["marker"])
            glyphs, advance = shape(data, row["marker"], first["em"])
            mx = stroke + row["left"] + max(0.0, list_indent * 0.75 - advance)
            for glyph in glyphs:
                result.glyphs.append(Placed(glyph.data, glyph.name, mx + glyph.x, baseline + glyph.y, first["em"],
                                            mstyle["color"], glyph.text, line=len(result.lines)))
        last = row["tokens"][-1] if row["tokens"] else None
        for number, token in enumerate(row["tokens"]):
            style = token["style"]
            # A span's rise and the hand-set lift move the word (and its highlight and lines) off the baseline.
            shift = {"super": -0.35, "sub": 0.15}.get(style["baseline"], 0.0) * style["size"] * scale - token["rise"]
            advance = token["width"] + (extra if token["space"] else 0) - (token["trail"] if token is last else 0.0)
            if style["highlight"]:
                result.rects.append((cursor, baseline - token["rise"] - token["ascent"], advance,
                                     token["ascent"] - token["descent"], style["highlight"], "highlight"))
            # A word turns about the middle of its baseline.
            turn = ((token["turn"], cursor + (token["width"] - token["trail"]) / 2, baseline + shift)
                    if token["turn"] and not token["space"] else None)
            # Space glyphs draw nothing, but PDF text extraction reads them as word breaks.
            for index, glyph in enumerate(token["glyphs"]):
                placed = Placed(glyph.data, glyph.name, cursor + glyph.x, baseline + shift + glyph.y,
                                token["size"] * glyph.scale, style["color"], glyph.text, style["fake_bold"],
                                style["fake_italic"], len(result.lines), (number, index) in hung, turn)
                if token["lift"] is not None:
                    placed.rest = (placed.y + token["lift"], token["em"] * glyph.scale)
                if token["units"]:
                    # A letter of its own: lifted, resized where it stands and turned about the middle of its advance.
                    lift, tilt, grow = token["units"][index]
                    placed.y -= lift
                    placed.size *= grow
                    if tilt or token["turn"]:
                        placed.turn = (token["turn"] + tilt, placed.x + glyph.advance * grow / 2, placed.y)
                result.glyphs.append(placed)
            thickness = max(1.0, token["size"] * 0.06)
            if style["underline"]:
                result.rects.append((cursor, baseline - token["rise"] + token["size"] * 0.12, advance, thickness,
                                     style["color"], "underline"))
            if style["strike"]:
                result.rects.append((cursor, baseline - token["rise"] - token["size"] * 0.3, advance, thickness,
                                     style["color"], "strike"))
            cursor += advance
        widest = max(widest, cursor - tail + stroke)
        result.lines.append((y, baseline, height, row["paragraph"], row["descent"]))
        y += height + spacing + row["after"]
    y -= spacing if rows else 0
    y += overhang(rows[-1]) if rows else 0.0
    result.width = int(width) if width is not None else max(1, math.ceil(widest))
    result.height = max(1, math.ceil(y + stroke))
    result.box = (0, 0, widest, y + stroke)
    if rich.get("ink_box"):
        _ink_box(result, stroke, width)
    return result


def turned(glyph, matrix):
    """``matrix`` (font units to layout pixels, SVG order) with the glyph's turn about its pivot applied."""
    if not glyph.turn:
        return matrix
    from .kinetic import multiply

    degrees, px, py = glyph.turn
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return multiply((c, s, -s, c, px - px * c + py * s, py - px * s - py * c), matrix)


def glyph_ink(glyph, bounds, f, skew=0.0):
    """``(left, top, right, bottom)`` of a glyph's outline box ``bounds`` (font units) in layout pixels, after
    its slant and turn."""
    a, b, c, d, e, g = turned(glyph, (f, 0, f * skew, -f, glyph.x, glyph.y))
    xs = [a * x + c * y + e for x in (bounds[0], bounds[2]) for y in (bounds[1], bounds[3])]
    ys = [b * x + d * y + g for x in (bounds[0], bounds[2]) for y in (bounds[1], bounds[3])]
    return min(xs), min(ys), max(xs), max(ys)


def _ink_box(result, stroke, width):
    """Give the layout plain text's box (``text.measure``): its top at the ink, its left at the pen or the
    ink when a glyph reaches left of it, so a plain layer laid out here (for its tracking) stays where the
    plain engine put it."""
    from .text import face, glyph_outline

    boxes, hung = [], []
    for glyph in result.glyphs:
        path, bounds = glyph_outline(glyph.data, glyph.name, glyph.size)
        if path and bounds:
            f = glyph.size / face(glyph.data)[0]["head"].unitsPerEm
            box = glyph_ink(glyph, bounds, f)
            if glyph.rest:
                # A hand-set glyph counts by where it sits and how tall it is without the variation.
                rest = glyph.rest[1] / face(glyph.data)[0]["head"].unitsPerEm
                box = (box[0], glyph.rest[0] - bounds[3] * rest, box[2], glyph.rest[0] - bounds[1] * rest)
            (hung if glyph.hung else boxes).append(box)
    if not boxes:
        return
    # Hung punctuation reaches past the sides by design; the box follows the letters.
    left, right = min(b[0] for b in boxes), max(b[2] for b in boxes)
    top, bottom = min(b[1] for b in boxes + hung), max(b[3] for b in boxes + hung)
    dx, dy = max(0.0, stroke - left), stroke - top
    for glyph in result.glyphs:
        glyph.x += dx
        glyph.y += dy
        if glyph.turn:
            glyph.turn = (glyph.turn[0], glyph.turn[1] + dx, glyph.turn[2] + dy)
        if glyph.rest:
            glyph.rest = (glyph.rest[0] + dy, glyph.rest[1])
    result.rects = [(x + dx, y + dy, w, h, rgba, kind) for x, y, w, h, rgba, kind in result.rects]
    result.lines = [(top_ + dy, baseline + dy, *rest) for top_, baseline, *rest in result.lines]
    extent = max(result.box[2] - stroke, right) + dx + stroke
    result.box = (0, 0, extent, bottom + dy + stroke)
    if width is None:
        result.width = max(1, math.ceil(extent))
    result.height = max(1, math.ceil(bottom + dy + stroke))


def fitted(project, layer, variables=None):
    """The layout, shrunk when the text box has ``fit`` so everything fits its width and height."""
    box = layer.get("text_layout") or {}
    base = layout(project, layer, variables=variables)
    if not box.get("fit") or "width" not in box:
        return base
    height = layer["height"]
    if base.height <= height and _fits_width(base, layer["width"]):
        return base
    low, high, best = 0.05, 1.0, None
    for _ in range(14):
        middle = (low + high) / 2
        candidate = layout(project, layer, scale=middle, variables=variables)
        if candidate.height <= height and _fits_width(candidate, layer["width"]):
            low, best = middle, candidate
        else:
            high = middle
    return best or layout(project, layer, scale=low, variables=variables)


def _fits_width(result, width):
    return result.box[2] <= width + 0.5


def measure(project, layer, variables=None):
    """(width, height, box) for auto-sized rich text, like ``text_metrics``."""
    result = layout(project, layer, variables=variables)
    return result.width, result.height, (0, 0, result.width, result.height)


def append_svg(parent, result, layer, project, *, node=None, motion=None):
    """Add the layout's highlights, glyph paths and decorations to an SVG element. ``motion``
    (kinetic type) gives each glyph a ``(matrix prefix, opacity, fill or None)``."""
    from .design import resolve_color
    from .render import color
    from .text import face, glyph_outline

    def add(kind, attrs):
        if node is not None:
            return node(parent, kind, **attrs)
        return ET.SubElement(parent, SVG + kind, {k.replace("_", "-"): str(v) for k, v in attrs.items()})

    def paint(rgba):
        return f"rgb({rgba[0]},{rgba[1]},{rgba[2]})", rgba[3] / 255

    for x, y, w, h, rgba, kind in result.rects:
        if kind == "highlight":
            fill, alpha = paint(rgba)
            add("rect", {"x": f"{x:.3f}", "y": f"{y:.3f}", "width": f"{w:.3f}", "height": f"{h:.3f}", "fill": fill,
                         "fill_opacity": alpha})
    outline_width = layer.get("stroke_width", 0)
    outline_color = color(resolve_color(layer.get("stroke_color", "black"), project.state))
    for index, glyph in enumerate(result.glyphs):
        path, _ = glyph_outline(glyph.data, glyph.name, glyph.size)
        if not path:
            continue
        upem = face(glyph.data)[0]["head"].unitsPerEm
        f = glyph.size / upem
        skew = f * SYNTHETIC_SKEW if glyph.italic else 0
        fill, alpha = paint(glyph.color)
        transform = f"matrix({f:.6f} 0 {skew:.6f} {-f:.6f} {glyph.x:.3f} {glyph.y:.3f})"
        if glyph.turn:
            transform = "matrix(" + " ".join(f"{v:.6f}" for v in turned(glyph, (f, 0, skew, -f, glyph.x, glyph.y))) + ")"
        extra = {}
        if motion:
            from .kinetic import multiply

            prefix, opacity, override = motion[index]
            transform = "matrix(" + " ".join(
                f"{v:.6f}" for v in multiply(prefix, turned(glyph, (f, 0, skew, -f, glyph.x, glyph.y)))) + ")"
            if override:
                fill, alpha = paint(override)
            if opacity < 1:
                extra["opacity"] = f"{opacity:.4f}"
        from .emojis import EmojiArt, append_art
        if isinstance(path, EmojiArt):
            matrix = turned(glyph, (f, 0, 0, -f, glyph.x, glyph.y))
            if motion:
                matrix = multiply(motion[index][0], matrix)
            append_art(parent, path, matrix, float(extra.get("opacity", 1)),
                       override if motion and override else glyph.color)
            continue
        attrs = {"d": path, "transform": transform, "fill": fill, "fill_opacity": alpha, **extra}
        width = 0.0
        stroke = fill
        stroke_alpha = alpha
        if glyph.bold:
            width = glyph.size * 0.045 / f
        if outline_width:
            width = max(width, 2 * outline_width / f)
            stroke, stroke_alpha = paint(outline_color)
        if width:
            attrs.update(stroke=stroke, stroke_opacity=stroke_alpha, stroke_width=f"{width:.3f}", stroke_linejoin="round",
                         paint_order="stroke fill")
        add("path", attrs)
    for x, y, w, h, rgba, kind in result.rects:
        if kind != "highlight":
            fill, alpha = paint(rgba)
            add("rect", {"x": f"{x:.3f}", "y": f"{y:.3f}", "width": f"{w:.3f}", "height": f"{h:.3f}", "fill": fill,
                         "fill_opacity": alpha})


def layout_box(layer, result):
    """The (width, height) the layout is drawn into: the text box, or the natural size of auto-sized text."""
    return (layer["width"], layer["height"]) if layer.get("text_layout") else (result.width, result.height)


def ink_overhang(project, layer, result, box=None):
    """``(left, top, right, bottom)``: how far glyph ink reaches past the layout box, in layout pixels.
    Script swashes, italic and synthetic-italic slants, bold and outline strokes draw past the advance
    widths and line boxes that set the box. Lines whose baseline falls below a text box overflow it
    and stay cut off at its edge, so only the lines that fit count."""
    from .design import resolve_color
    from .render import color
    from .text import face, glyph_outline

    width, height = box or layout_box(layer, result)
    outline = layer.get("stroke_width", 0)
    if outline and color(resolve_color(layer.get("stroke_color", "black"), project.state))[3] == 0:
        outline = 0
    left = top = right = bottom = 0.0
    for glyph in result.glyphs:
        if glyph.y > height + 0.5:
            continue
        path, bounds = glyph_outline(glyph.data, glyph.name, glyph.size)
        if not path or not bounds:
            continue
        f = glyph.size / face(glyph.data)[0]["head"].unitsPerEm
        skew = SYNTHETIC_SKEW if glyph.italic else 0.0
        pad = max(outline, glyph.size * 0.0225 if glyph.bold else 0.0)
        x0, y0, x1, y1 = glyph_ink(glyph, bounds, f, skew)
        left = max(left, pad - x0)
        right = max(right, x1 + pad - width)
        top = max(top, pad - y0)
        bottom = max(bottom, y1 + pad - height)
    return left, top, right, bottom


def hung_reach(project, layer):
    """``(left, right)``: how far punctuation set by ``hanging_punctuation`` reaches past the sides of a resolved
    text layer's box, in the layer's own pixels (0 where nothing hangs), or None when nothing hangs. The bounds
    and margin checks judge the layer by this wider extent."""
    from .text import face, glyph_outline

    if not layer.get("hanging_punctuation") or not active(layer):
        return None
    result = fitted(project, layer)
    xs = []
    for glyph in result.glyphs:
        path, bounds = glyph_outline(glyph.data, glyph.name, glyph.size)
        if glyph.hung and path and bounds:
            f = glyph.size / face(glyph.data)[0]["head"].unitsPerEm
            xs += [glyph.x + bounds[0] * f, glyph.x + bounds[2] * f]
    if not xs:
        return None
    width, _ = layout_box(layer, result)
    scale = layer["width"] / max(1e-6, width)
    return max(0.0, -min(xs)) * scale, max(0.0, max(xs) - width) * scale


def render(project, layer, size=None, matrix=None):
    """The rich text layer as an RGBA image of its box (or natural size when auto-sized). Ink that
    reaches past the box (swashes, slants) is drawn on a padded canvas centred on the box. ``size`` and
    ``matrix`` draw it into an image of ``size``, mapped by the affine ``matrix`` from the pixels of the
    image this returns without them (see ``text.render_text``)."""
    import resvg_py
    from PIL import Image

    result = fitted(project, layer)
    natural = layout_box(layer, result)
    width, height = math.ceil(natural[0]), math.ceil(natural[1])
    reach = ink_overhang(project, layer, result, natural)
    if layer.get("_kinetic"):
        from .kinetic import padding, rich_motion, svg_canvas

        moves, boxes = rich_motion(project, layer, result)
        margin = padding(boxes, [m[0] for m in moves], width, height, layer.get("stroke_width", 0) + 0.05 * layer.get("size", 48))
        margin = tuple(max(m, math.ceil(max(a, b)) + 1 if max(a, b) > 0 else 0)
                       for m, (a, b) in zip(margin, ((reach[0], reach[2]), (reach[1], reach[3]))))
        size, attrs = svg_canvas(width, height, *margin)
        project.limits.size(*size)
        root = ET.Element(SVG + "svg", attrs)
        append_svg(root, result, layer, project, motion=moves)
        image = Image.open(io.BytesIO(resvg_py.svg_to_bytes(svg_string=ET.tostring(root, encoding="unicode"))), formats=["PNG"]).convert("RGBA")
        image.info["vixl_vector_overflow"] = True
        return image
    if max(reach) > 0:
        # Drawn at the layer's box size, as the pipeline would resize the unpadded image (auto-sized text
        # whose stored box differs from its natural size, as in scaled previews), with room for the ink,
        # on a canvas centred on the box the way the layer pipeline places an overflowing image.
        target = (layer["width"], layer["height"])
        sx, sy = target[0] / max(1e-6, natural[0]), target[1] / max(1e-6, natural[1])
        mx, my = [math.ceil(max(a, b) * s) + 1 if max(a, b) > 0 else 0
                  for (a, b), s in (((reach[0], reach[2]), sx), ((reach[1], reach[3]), sy))]
        boxed = [max(1, math.ceil(v)) for v in target]
        padded = (boxed[0] + 2 * mx, boxed[1] + 2 * my)
        inner = (f"translate({mx + (boxed[0] - target[0]) / 2:.9g} {my + (boxed[1] - target[1]) / 2:.9g}) "
                 f"scale({sx:.9g} {sy:.9g})")
        width, height = size or padded
        project.limits.size(width, height)
        root = ET.Element(SVG + "svg", {"width": str(width), "height": str(height), "viewBox": f"0 0 {width} {height}"})
        parent = root
        if matrix is not None:
            from .vector_raster import placed

            parent = placed(root, matrix, ns=SVG)
        append_svg(ET.SubElement(parent, SVG + "g", {"transform": inner}), result, layer, project)
        image = Image.open(io.BytesIO(resvg_py.svg_to_bytes(svg_string=ET.tostring(root, encoding="unicode"))), formats=["PNG"]).convert("RGBA")
        image.info["vixl_vector_overflow"] = True
        return image
    width, height = size or (width, height)
    project.limits.size(width, height)
    root = ET.Element(SVG + "svg", {"width": str(width), "height": str(height), "viewBox": f"0 0 {width} {height}"})
    if matrix is None:
        append_svg(root, result, layer, project)
    else:
        from .vector_raster import placed

        append_svg(placed(root, matrix, ns=SVG), result, layer, project)
    data = resvg_py.svg_to_bytes(svg_string=ET.tostring(root, encoding="unicode"))
    return Image.open(io.BytesIO(data), formats=["PNG"]).convert("RGBA")


def active(layer):
    """Whether a text layer draws its rich record: the record must still match the text (a
    timeline that replaced the text falls back to plain drawing; text-set rewrites the record)."""
    rich = layer.get("rich")
    return bool(rich) and plain(rich) == layer.get("text")


def refuse_bent(layer, operation):
    """Refuse an edit that would put rich-text spans on a path or warp: this engine sets flat lines only, so the path
    or warp would be lost. Checked when editing, not when validating, so documents saved with both still open."""
    from .text import bent

    require(not bent(layer),
            f"Text {layer['name']!r}: rich-text spans cannot be set along a path or warped; use the layer's own "
            f"tracking and text_transform, or remove the path or warp ({operation})", field="text_layout")


def fonts_used(layer, fallback=PROOFING_FONT):
    """The stored font of each run of visible text a text layer draws: the layer font for plain
    text, and for rich text each span's own font (``font`` on the span) or else the layer font."""
    base = layer.get("font", fallback)
    if not active(layer):
        return [base]
    used = [span.get("font", base) for span in layer["rich"]["spans"] if span["text"].strip()]
    return used or [base]


def glyph_coverage(project, layer):
    """``text.glyph_coverage`` for rich text: each span is checked against its own font, then the
    document and bundled fallbacks, the way it is drawn."""
    from .text import glyph_coverage as span_coverage
    from .variables import RESOLVED

    missing, fallback, local, local_fonts = set(), set(), set(), set()
    for span in styled_spans(project, layer):
        # styled_spans has already substituted variables; a second pass would turn an escaped
        # $${name}, now the literal ${name}, back into a lookup.
        report = span_coverage(project, {"font": span["font"], "text": span["text"], RESOLVED: True})
        missing.update(report["missing"])
        fallback.update(report["fallback"])
        local.update(report.get("local", ()))
        local_fonts.update(report.get("local_fonts", ()))
    result = {"missing": sorted(missing), "fallback": sorted(fallback - missing)}
    if local - missing:
        result.update(local=sorted(local - missing), local_fonts=sorted(local_fonts))
    return result


def fill_variables(rich, variables):
    """Fill ``${variable}`` references inside the spans of a resolved layer's rich record. The
    resolver substitutes the layer text the same way, so the record keeps matching it (``active``)
    and each substituted value inherits the formatting of the span it sits in."""
    from .render import substitute

    for span in rich["spans"]:
        span["text"] = substitute(span["text"], variables)


TYPES = ("rich-text", "text-style")


def schemas(add):
    from .schema import S, N, B, COORD, SIZE, FONT, HANGING_FIELD, HAND_SET_FIELD, field

    style = {"bold": B, "italic": B, "underline": B, "strike": B, "color": S, "size": N, "font": FONT, "highlight": S,
             "baseline": {"enum": ["super", "sub", "normal"]}, "tracking": N,
             "rise": field(N, "Lift these characters off the baseline by this many pixels (negative lowers them); "
                              "their highlight, underline and strike move with them. 0 removes it."),
             "rotate": field(N, "Turn each word of these characters by this many degrees (clockwise) about the middle "
                                "of its baseline, -180 to 180. The line keeps its spacing. 0 removes it."),
             "scale": field(N, "Resize these characters to this multiple of their current size (0.1-10); stored as "
                               "their size."),
             "small_caps": field(B, "Small capitals on or off: lowercase letters drawn as small capitals, from the "
                                    "font's own (OpenType smcp) or synthesized at 0.7 of the size; capitals keep "
                                    "their size.")}
    para = {"list": {"enum": ["none", "bullet", "number"]}, "level": {"type": "integer", "minimum": 0, "maximum": 8},
            "align": {"enum": ["left", "center", "right", "justify"]}, "space_before": N, "space_after": N, "indent": N,
            "line_height": N, "start": {"type": "integer", "minimum": 0}}
    obj = {"type": "object"}
    add("rich-text", {"name": S, "markdown": S, "spans": {"type": "array", "items": obj, "maxItems": MAX_SPANS},
                      "paragraphs": {"type": "array", "items": obj}, "font": FONT, "size": N, "color": S,
                      "align": {"enum": ["left", "center", "right", "justify"]}, "line_height": N, "paragraph_spacing": N,
                      "list_indent": N, "font_variants": obj, "width": SIZE, "height": SIZE, "fit": B,
                      "wrap": {"enum": ["greedy", "balance", "pretty"]}, "x": COORD,
                      "y": COORD, "hanging_punctuation": HANGING_FIELD, "hand_set": HAND_SET_FIELD},
        anyOf=[{"required": ["markdown"]}, {"required": ["spans"]}])
    add("text-style", {"match": {**S, "description": "Style every occurrence of this text (see occurrence)."},
                       "occurrence": {"anyOf": [{"type": "integer", "minimum": 1}, {"enum": ["all"]}]},
                       "start": {"type": "integer", "minimum": 0, "description": "First character of a range (with end)."},
                       "end": {"type": "integer", "minimum": 0},
                       "paragraphs": {"anyOf": [{"type": "array", "items": {"type": "integer", "minimum": 0}}, {"enum": ["all"]}]},
                       "clear": B, **style, **{{"align": "paragraph_align", "start": "number_start"}.get(k, k): v
                                               for k, v in para.items()},
                       "paragraph_spacing": N, "list_indent": N, "font_variants": obj},
        description="Style part of a text layer: a matched phrase, a start/end character range or paragraphs. With no range "
        "it styles all the text; on a plain layer, color/size/font alone act as text-set. To change the layer's content "
        "or overall color/size/font use text-set. Plain text becomes rich text the first time.")


def _resolve_span_fonts(project, spans):
    from .operations import embed_font_file
    from .render import resolve_font

    for span in spans:
        if "font" in span:
            holder = {"font": resolve_font(project, span["font"])[0]}
            embed_font_file(project, holder)
            span["font"] = holder["font"]
    return spans


def _resolve_variants(project, variants):
    fonts = project.state.get("fonts", {})
    for key, name in (variants or {}).items():
        require(key in ("bold", "italic", "bold_italic"), "font_variants keys are bold, italic and bold_italic",
                field="font_variants")
        require(name in fonts, f"font_variants.{key} must name a registered font; registered: {', '.join(fonts) or 'none'}",
                field=f"font_variants.{key}")
    return dict(variants or {})


def _stage_fonts(project, spans):
    """Markdown headings take the h1–h3 stage fonts once the document typography sets one; the stage face
    carries the weight, so the heading is not also synthesized bold."""
    from .type_roles import role_font

    for span in spans:
        stage = span.pop("_stage", None)
        if stage and "font" not in span and role_font(project, stage):
            span["font"] = stage
            span.pop("bold", None)


def accent_spans(text, words):
    """``(ranges, missing)``: the ``(start, end)`` of every whole-word match of ``words`` in ``text``, without regard
    to case (``winter`` matches ``Winter`` but not ``winterland``), and the words that have none."""
    ranges, missing = [], []
    for word in words:
        found = [(m.start(), m.end()) for m in re.finditer(rf"(?<!\w){re.escape(word.strip())}(?!\w)", text, re.IGNORECASE)]
        if found:
            ranges.extend(found)
        else:
            missing.append(word)
    return ranges, missing


def accent_layer(project, layer, words):
    """Set ``words`` of a text layer in the accent text color through rich-text spans (``accent_words`` on text and
    text-set), and warn about the words it does not contain."""
    from .notices import warn

    require(isinstance(words, list) and len(words) <= 32 and all(isinstance(w, str) and w.strip() for w in words),
            "accent_words must be a list of up to 32 words", field="accent_words")
    if not words:
        return
    if layer.get("color") in ("@accent", "@accent-text"):
        warn(project, f"accent_words were not accented: {layer['name']!r} is already set in the accent color")
        return
    _require_roles(project.state, [ACCENT], "accent_words")
    ranges, missing = accent_spans(layer["text"], words)
    for start, end in ranges:
        execute(project, {"type": "text-style", "target": layer["id"], "start": start, "end": end, **ACCENT})
    if missing:
        warn(project, f"accent_words {', '.join(map(repr, missing))} not found as whole words in {layer['name']!r}; "
                      "nothing was accented for them")


def _require_roles(state, spans, field="markdown"):
    """Refuse, with the remedy, a span color that names a palette role (as the accent flags do) the document does
    not define; otherwise the commit would fail on an unknown swatch."""
    from .palette_roles import ROLES

    swatches = state.get("swatches", {})
    for span in spans:
        for key in ("color", "highlight"):
            value = span.get(key)
            if isinstance(value, str) and value.startswith("@") and value[1:] in ROLES and value[1:] not in swatches:
                raise VixlError("invalid_operation", f"{value} is a palette role this document does not define yet "
                                "(the accent flags and accent_words use @accent-text, @accent and @on-accent); apply "
                                "a palette with roles first (palette-apply, layout-apply or a rolled direction) or "
                                "give the color directly", field=field, suggestions=[
                                    "Apply a palette with roles first (palette-apply with roles: true, layout-apply or "
                                    "roll --apply)", "Or give the color directly: [word]{color=#c2410c}"])


def _make_rich(project, op, size):
    if "markdown" in op:
        spans, paragraphs = parse_markdown(op["markdown"])
        _stage_fonts(project, spans)
    else:
        spans = deepcopy(op["spans"])
        require(all(isinstance(s, dict) and isinstance(s.get("text"), str) for s in spans), "Each span needs text",
                field="spans")
        for span in spans:
            # scale is a size relative to the layer's: it is stored as the span's size.
            unknown = sorted(set(span) - {"text", "scale", *STYLE_KEYS})
            require(not unknown, f"Unknown span field(s) {', '.join(unknown)}; allowed: text, {', '.join(STYLE_KEYS)}, "
                    "scale", field="spans")
            validate_style(span, project.state)
        paragraphs = None
    spans = normalize_spans(resolve_scale(spans, size))
    count = paragraph_count(plain({"spans": spans}))
    if op.get("paragraphs") is not None:
        paragraphs = deepcopy(op["paragraphs"])
        require(len(paragraphs) == count, f"paragraphs needs {count} entries, one per line", field="paragraphs")
    paragraphs = paragraphs or [{} for _ in range(count)]
    for item in paragraphs:
        validate_paragraph(item)
    rich = {"spans": _resolve_span_fonts(project, spans), "paragraphs": paragraphs}
    for key in ("line_height", "paragraph_spacing", "list_indent"):
        if key in op:
            rich[key] = op[key]
    if op.get("font_variants"):
        rich["font_variants"] = _resolve_variants(project, op["font_variants"])
    return rich


def size_leading(project, layer, rich, multiple=None):
    """Give a new rich record size-based leading: ``multiple`` × the font size between baselines, from the
    line-height table when none is given. The layer's pixel spacing no longer applies."""
    from .craft import LINE_HEIGHT, body_size, stage_for

    if multiple is None:
        multiple = layer.get("line_height") or LINE_HEIGHT[stage_for(float(layer.get("size", 48)), body_size(project))]
    rich["line_height"] = finite(multiple, "line_height", 0.5, 5)
    rich["line_basis"] = "size"
    layer["spacing"] = 0
    layer.pop("line_height", None)


def execute(project, op):
    from .operations import execute as apply

    if op["type"] == "rich-text":
        layer = project.layer(op["target"]) if op.get("target") else None
        if layer is None:
            base = {k: op[k] for k in ("name", "font", "size", "color", "x", "y") if k in op}
            if "font" not in base and (project.state.get("typography") or {}).get("body"):
                # Rich text is running copy: its base face is body at any size; its headings take the h stages.
                base["font"] = "body"
            align = op.get("align", "left")
            apply(project, {"type": "text", "text": "x", **base, "align": "center" if align == "center" else "right"
                            if align == "right" else "left"})
            layer = project.layer()
        else:
            require(layer["type"] == "text", "rich-text needs a text layer", field="target")
            refuse_bent(layer, "rich-text")
            for key in ("size", "color"):
                if key in op:
                    layer[key] = op[key]
            if "font" in op:
                apply(project, {"type": "text-set", "target": layer["id"], "font": op["font"]})
        rich = _make_rich(project, op, float(layer.get("size", 48)))
        size_leading(project, layer, rich, op.get("line_height"))
        if "align" in op:
            for item in rich["paragraphs"]:
                item.setdefault("align", op["align"])
        layer["rich"] = rich
        layer["text"] = plain(rich)
        _require_roles(project.state, rich["spans"], "markdown" if "markdown" in op else "spans")
        if "hanging_punctuation" in op or "hand_set" in op:
            from .lettering import store

            store(layer, {key: op[key] for key in ("hanging_punctuation", "hand_set") if key in op})
        from .system_fonts import add_variants

        add_variants(project, layer)
        if "width" in op or "height" in op:
            settings = layer.setdefault("text_layout", {})
            for key in ("width", "height"):
                if key in op:
                    settings[key] = op[key]
                    layer[key] = op[key]
            if "fit" in op:
                settings["fit"] = op["fit"]
            layer["auto_size"] = False
            if "height" not in op:
                layer["height"] = layout(project, layer).height
                settings["height"] = layer["height"]
        require("wrap" not in op or "width" in (layer.get("text_layout") or {}),
                "wrap breaks lines in a text box; give a width too", field="wrap")
        if "wrap" in op:
            # Balanced and runt-free breaks keep the greedy line count, so the box keeps its height.
            layer["text_layout"]["wrap"] = op["wrap"]
        if not layer.get("text_layout"):
            layer["width"], layer["height"], _ = measure(project, layer)
            layer["auto_size"] = True
        if op.get("x") == "center" or op.get("y") == "center":
            c = project.state["canvas"]
            if op.get("x") == "center":
                layer["x"] = (c["width"] - layer["width"]) / 2
            if op.get("y") == "center":
                layer["y"] = (c["height"] - layer["height"]) / 2
        return
    layer = project.layer(op.get("target"))
    require(layer["type"] == "text", "text-style needs a text layer", field="target")
    whole = whole_layer_style(op) if not active(layer) else None
    if whole:
        # No range and nothing that needs spans: this is a layer-level change, which text-set makes
        # without turning the layer into rich text (where text-set could no longer recolour it).
        validate_style(whole, project.state)
        apply(project, {"type": "text-set", "target": layer["id"], **whole})
        note(project, f"text-style on {layer['name']!r} had no match, start/end or paragraphs, so it set the layer's "
                      f"{', '.join(whole)} as text-set does; give a range to style part of the text")
        return
    refuse_bent(layer, "text-style")
    if not layer.get("rich") or plain(layer["rich"]) != layer["text"]:
        previous = layer.get("rich") or {}
        # The plain engine's box (its top at the ink) and line pitch, so styling the text does not move it.
        layer["rich"] = {"spans": [{"text": layer["text"]}], "paragraphs": [{} for _ in range(paragraph_count(layer["text"]))],
                         "ink_box": True}
        if previous.get("line_basis") == "size" or (not previous and "line_height" in layer):
            # Text whose leading is a multiple of its size keeps the same line pitch as rich text.
            size_leading(project, layer, layer["rich"], previous.get("line_height", layer.get("line_height")))
        else:
            layer["rich"]["line_height"] = 1.0
    rich = layer["rich"]
    style = {k: op[k] for k in STYLE_KEYS if k in op}
    validate_style({**style, **({"scale": op["scale"]} if "scale" in op else {})}, project.state)
    if style.get("font"):
        style["font"] = _resolve_span_fonts(project, [{"font": style["font"]}])[0]["font"]
    text = layer["text"]
    ranges = []
    if "match" in op:
        require(isinstance(op["match"], str) and op["match"], "match needs text", field="match")
        positions = [m.start() for m in re.finditer(re.escape(op["match"]), text)]
        require(positions, f"{op['match']!r} does not appear in {layer['name']!r}", field="match")
        which = op.get("occurrence", "all")
        if which != "all":
            require(which <= len(positions), f"{op['match']!r} appears {len(positions)} time(s)", field="occurrence")
            positions = [positions[which - 1]]
        ranges = [(p, p + len(op["match"])) for p in positions]
    elif "start" in op or "end" in op:
        start, end = op.get("start", 0), op.get("end", len(text))
        require(0 <= start < end <= len(text), f"start and end must lie in 0–{len(text)}", field="start")
        ranges = [(start, end)]
    elif style or op.get("clear") or "scale" in op:
        ranges = [(0, len(text))]
    if ranges and (style or op.get("clear") or "scale" in op):
        chars = []
        for span in rich["spans"]:
            own = {k: v for k, v in span.items() if k != "text"}
            chars.extend((ch, own) for ch in span["text"])
        for start, end in ranges:
            for i in range(start, end):
                ch, own = chars[i]
                own = {} if op.get("clear") else dict(own)
                for key, value in style.items():
                    if value is False or value == "normal" or (key in ("rise", "rotate") and not value):
                        own.pop(key, None)
                    else:
                        own[key] = value
                if "scale" in op:
                    # A size relative to the one the characters have now.
                    own["size"] = round(float(own.get("size", layer.get("size", 48))) * op["scale"], 2)
                chars[i] = (ch, own)
        rich["spans"] = normalize_spans([{"text": ch, **own} for ch, own in chars])
    para = {k: op[k] for k in ("list", "level", "space_before", "space_after", "indent") if k in op}
    if "paragraph_align" in op:
        para["align"] = op["paragraph_align"]
    if "number_start" in op:
        para["start"] = op["number_start"]
    if "line_height" in op and "paragraphs" in op:
        para["line_height"] = op["line_height"]
    if para:
        validate_paragraph(para)
        targets = op.get("paragraphs", "all")
        count = len(rich["paragraphs"])
        indices = range(count) if targets == "all" else targets
        for index in indices:
            require(0 <= index < count, f"Paragraph {index} does not exist; the text has {count}", field="paragraphs")
            rich["paragraphs"][index].update(para)
            if rich["paragraphs"][index].get("list") == "none":
                rich["paragraphs"][index].pop("list")
    for key in ("paragraph_spacing", "list_indent"):
        if key in op:
            rich[key] = op[key]
    if "line_height" in op and "paragraphs" not in op:
        rich["line_height"] = op["line_height"]
    if op.get("font_variants"):
        rich["font_variants"] = _resolve_variants(project, op["font_variants"])
    from .system_fonts import add_variants

    add_variants(project, layer)
    if layer.get("auto_size", True) and not (layer.get("text_layout") or {}).get("width"):
        layer["width"], layer["height"], _ = measure(project, layer)


TEXT_STYLE_FIELDS = ("match", "occurrence", "start", "end", "paragraphs", "clear", "bold", "italic", "underline", "strike",
                     "highlight", "baseline", "tracking", "small_caps", "rise", "rotate", "scale", "list", "level", "paragraph_align", "space_before",
                     "space_after", "indent")
TEXT_SET_FIELDS = ("text", "spacing", "stroke_width", "stroke_color", "align", "content")


def field_hint(kind, extras):
    """A sentence (empty when none applies) steering a text-set or text-style that was given the other's fields."""
    if kind == "text-set" and any(k in TEXT_STYLE_FIELDS for k in extras):
        return (". text-set changes a whole layer (text, color, size, font, align, spacing, stroke); to style part of the "
                "text or set bold, italic, tracking, highlight or paragraph settings use text-style")
    if kind == "text-set" and any(k in ("width", "height") for k in extras):
        return (". A text box's size is set with text-layout (target, width, height: text then wraps inside it); "
                "text and rich-text take width and height when they create the layer")
    if kind == "text-style" and any(k in TEXT_SET_FIELDS for k in extras):
        return (". text-style styles ranges and paragraphs of rich text; use text-set to change the layer's text, spacing, "
                "stroke or alignment, or rich-text to replace formatted content")
    return ""


def whole_layer_style(op):
    """The color, size and font of a text-style that styles a whole plain layer and nothing else
    (what text-set sets), or None when the operation needs rich text."""
    layer_level = {k: op[k] for k in ("color", "size", "font") if k in op}
    others = set(op) - {"type", "target", *layer_level}
    if not layer_level or others or ("size" in layer_level and layer_level["size"] != int(layer_level["size"])):
        return None
    return {k: int(v) if k == "size" else v for k, v in layer_level.items()}


def compile_command(cmd, args):
    if cmd not in TYPES:
        return None
    from .commands import Parser

    p = Parser(prog=f"vixl {cmd}")
    if cmd == "rich-text":
        p.add_argument("markdown")
        p.add_argument("--name")
        p.add_argument("--target")
        p.add_argument("--font")
        p.add_argument("--color")
        p.add_argument("--align", choices=["left", "center", "right", "justify"])
        for key in ("size", "line-height", "paragraph-spacing", "list-indent", "x", "y"):
            p.add_argument("--" + key, type=float)
        for key in ("width", "height"):
            p.add_argument("--" + key, type=int)
        p.add_argument("--fit", action="store_true", default=None)
        data = {k: v for k, v in vars(p.parse_args(args)).items() if v is not None}
        data["markdown"] = data["markdown"].replace("\\n", "\n")
        return {"type": cmd, **data}
    p.add_argument("target")
    p.add_argument("--match")
    p.add_argument("--occurrence", type=lambda v: v if v == "all" else int(v))
    for key in ("start", "end", "level", "number-start"):
        p.add_argument("--" + key, type=int)
    for flag in ("bold", "italic", "underline", "strike", "small-caps", "clear"):
        p.add_argument("--" + flag, action="store_true", default=None)
    for key in ("color", "font", "highlight"):
        p.add_argument("--" + key)
    p.add_argument("--baseline", choices=["super", "sub", "normal"])
    for key in ("size", "tracking", "space-before", "space-after", "indent", "line-height", "paragraph-spacing", "list-indent"):
        p.add_argument("--" + key, type=float)
    p.add_argument("--list", choices=["none", "bullet", "number"])
    p.add_argument("--align", dest="paragraph_align", choices=["left", "center", "right", "justify"])
    p.add_argument("--paragraphs", type=lambda v: v if v == "all" else [int(x) for x in v.split(",")])
    return {"type": cmd, **{k: v for k, v in vars(p.parse_args(args)).items() if v is not None}}
