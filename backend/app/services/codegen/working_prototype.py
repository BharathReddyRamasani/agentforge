"""Package a generated browser app in a credential-free opaque-origin frame."""
from hashlib import sha256
from html import escape
import re
from html.parser import HTMLParser

from app.schemas.prototype import PrototypeSource


def prototype_styles(theme):
    """Responsive base for semantic prototype markup. Only interpolate hex colors."""
    def color(key, fallback):
        value = theme.get(key) if isinstance(theme, dict) else None
        return value if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else fallback

    def contrast(hex_color):
        channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in channels]
        return "#111" if sum(a * b for a, b in zip(linear, (.2126, .7152, .0722))) > .19 else "#fff"

    brand = color("primary_color", "#3749c7")
    bg = color("background_color", "#f5f7fb")
    accent = color("accent_color", "#0284c7")
    return (f":root{{--brand:{brand};--on-brand:{contrast(brand)};--bg:{bg};--ink:{contrast(bg)};--accent:{accent}}}"
            + """
[hidden],.hidden{display:none!important}
body{background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,sans-serif;overflow-wrap:anywhere}
body>*,main{max-width:76rem;margin-inline:auto;padding:clamp(1rem,3vw,2rem)}
header,nav,.toolbar,.actions,.row{display:flex;align-items:center;gap:.8rem;flex-wrap:wrap}
header{justify-content:space-between;border-bottom:1px solid #8885}
h1,h2,h3{line-height:1.15;letter-spacing:-.025em;margin:.3em 0 .6em}
h1{font-size:clamp(1.65rem,4vw,2.7rem)}
section+section,form,output{margin-top:1rem}
.grid,.cards,.listings{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr));gap:1rem}
article,.card,fieldset,form,.panel{padding:1.25rem;border:1px solid #8884;border-radius:1rem;background:#fff;color:#172135;box-shadow:0 4px 14px #16203609}
form,label{display:grid;gap:.55rem}label{font-size:.92rem;font-weight:600}
input,select,textarea,button{font:inherit;color:inherit;max-width:100%;min-width:0;padding:.65rem .9rem;border:1px solid #8888;border-radius:.6rem}
input,select,textarea{background:white;color:#172135}
button,.button{background:var(--brand);color:var(--on-brand);font-weight:600;cursor:pointer;border:0}
button:hover{filter:brightness(1.12)}button:disabled{opacity:.55;cursor:default}
:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
a{color:inherit;text-underline-offset:.2em}output,[role=status]{display:block;font-weight:600}
img{height:auto;border-radius:.7rem}table,pre{display:block;overflow:auto}
th,td{padding:.65rem;text-align:left;border-bottom:1px solid #8884}
@media(max-width:36rem){form,article,.card,.panel{padding:.9rem}nav{gap:.45rem}input,select,textarea{font-size:1rem}}
""")


class _Markup(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.body_start = self.body_end = None

    def handle_starttag(self, tag, attrs):
        if tag == "body" and self.body_start is None:
            self.body_start = (*self.getpos(), len(self.get_starttag_text()))

    def handle_endtag(self, tag):
        if tag == "body":
            self.body_end = self.getpos()


def _body_fragment(markup: str, strip_section_display_none: bool = False) -> str:
    parser = _Markup()
    parser.feed(markup)
    if parser.body_start and parser.body_end:
        lines = markup.splitlines(keepends=True)
        row, column, length = parser.body_start
        end_row, end_column = parser.body_end
        start = sum(map(len, lines[:row - 1])) + column + length
        end = sum(map(len, lines[:end_row - 1])) + end_column
        fragment = markup[start:end]
    else:
        fragment = markup
    # Strip any external <link> stylesheets or <script> tags injected by an LLM
    # inside markup so CSP `default-src 'none'` never triggers asset load failures.
    fragment = re.sub(r"<link\b[^>]*>", "", fragment, flags=re.I)
    fragment = re.sub(r"<script\b[^>]*>[\s\S]*?</script>", "", fragment, flags=re.I)
    fragment = re.sub(r"<script\b[^>]*/?>", "", fragment, flags=re.I)
    if strip_section_display_none:
        def _clean_style_attr(sm: re.Match) -> str:
            quote = sm.group(1)
            cleaned = re.sub(r"display\s*:\s*none\s*;?", "", sm.group(2), flags=re.I).strip()
            if not cleaned:
                return ""
            return f" style={quote}{cleaned}{quote}"

        def _clean_section_tag(m: re.Match) -> str:
            return re.sub(r'\sstyle=(["\'])(.*?)\1', _clean_style_attr, m.group(0), flags=re.I)

        fragment = re.sub(r"<section\b[^>]*>", _clean_section_tag, fragment, flags=re.I)
    return fragment


def render_working_prototype(name: str, source: PrototypeSource) -> str:
    policy = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
              "img-src data: blob:; media-src data: blob:; form-action 'none'; base-uri 'none'")
    if re.search(r"</script\b", source.javascript, re.I) or re.search(r"</style\b", source.css, re.I):
        raise ValueError("Generated source contains an unexpected closing element")
    uses_active_class = (
        bool(re.search(r"\.active\b", source.css))
        and bool(re.search(r"classList\.(?:add|remove|toggle)\(\s*['\"]active['\"]", source.javascript))
    )
    base_css = "*,*::before,*::after{box-sizing:border-box}img,svg,table,pre{max-width:100%}html,body{max-width:100%;overflow-x:clip;margin:0}\n"
    # A test target doubles as a DOM id when the app did not declare its own.
    bindings = """for (const element of document.querySelectorAll('[data-testid]:not([id])')) {
        const key = element.dataset.testid;
        if (key && !document.getElementById(key)) element.id = key;
    }"""
    document = (
        '<!doctype html><html><head><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{escape(name)}</title><style>{base_css}{source.css}</style></head>'
        f'<body>{_body_fragment(source.markup, strip_section_display_none=uses_active_class)}<script>{bindings}</script><script>{source.javascript}</script></body></html>'
    )
    html = (
        '<!doctype html><html><head><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{escape(name)}</title><style>body{{margin:0}}iframe{{display:block;border:0;width:100%;height:100dvh}}</style>'
        f'</head><body><iframe title="{escape(name, quote=True)}" sandbox="allow-scripts" '
        f'referrerpolicy="no-referrer" srcdoc="{escape(document, quote=True)}"></iframe></body></html>'
    )

    return html.replace("\r\n", "\n").replace("\r", "\n")


def html_digest(content: str) -> str:
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    return sha256(normalized.encode("utf-8")).hexdigest()


def preview_policy(origins: str) -> str:
    return (f"frame-ancestors 'self' {origins}; default-src 'none'; frame-src 'self' about:; "
            "style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data: blob:; "
            "base-uri 'none'; form-action 'none'")
