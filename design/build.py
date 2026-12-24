#!/usr/bin/env python3
"""Builds every SVG in ../assets.

    pip install uharfbuzz fonttools brotli
    python3 design/build.py

Text is drawn as outlines, because GitHub does not load web fonts inside SVGs.
To change wording, numbers or colours, edit this file and run it again.
"""
import io
import pathlib
import re
from html import escape

import uharfbuzz as hb
from fontTools.ttLib import TTFont

HERE = pathlib.Path(__file__).parent
OUT = HERE.parent / "assets"

# ---------------------------------------------------------------- palette
PANEL = "#0b3b40"   # control-panel teal: the background of everything
TRACK = "#1f5c61"   # idle track, borders
PAPER = "#f1f8f5"   # main text
MUTED = "#a9cbc8"   # secondary text
AMBER = "#ffa51f"   # traffic
MINT = "#7fe0b4"    # healthy
CORAL = "#ff7a66"   # failing

# ------------------------------------------------------------------- type
_tt = TTFont(HERE / "archivo.woff2")
_tt.flavor = None
_buf = io.BytesIO()
_tt.save(_buf)
_face = hb.Face(_buf.getvalue())
_fonts = {}


def shape(s, wght, wdth):
    if (wght, wdth) not in _fonts:
        f = hb.Font(_face)
        f.set_variations({"wght": wght, "wdth": wdth})
        _fonts[wght, wdth] = f
    font = _fonts[wght, wdth]
    b = hb.Buffer()
    b.add_str(s)
    b.guess_segment_properties()
    hb.shape(font, b, {"kern": True, "liga": True})
    return font, b


def width(s, size, wght=400, wdth=100):
    _, b = shape(s, wght, wdth)
    k = size / _face.upem
    return sum(p.x_advance for p in b.glyph_positions) * k


def n(v):
    return f"{v:.1f}".rstrip("0").rstrip(".").replace("-0.", "-.") or "0"


_glyphs = {}  # glyph outlines used by the file being drawn, shared through <use>


def glyph(font, gid, key):
    if key not in _glyphs:
        d = []
        funcs = hb.DrawFuncs()
        funcs.set_move_to_func(lambda x, y, _: d.append(f"M{x:.0f} {y:.0f}"))
        funcs.set_line_to_func(lambda x, y, _: d.append(f"L{x:.0f} {y:.0f}"))
        funcs.set_quadratic_to_func(
            lambda a, b, x, y, _: d.append(f"Q{a:.0f} {b:.0f} {x:.0f} {y:.0f}"))
        funcs.set_cubic_to_func(
            lambda a, b, c, e, x, y, _: d.append(f"C{a:.0f} {b:.0f} {c:.0f} {e:.0f} {x:.0f} {y:.0f}"))
        funcs.set_close_path_func(lambda _: d.append("Z"))
        font.draw_glyph(gid, funcs, None)
        _glyphs[key] = (f"g{len(_glyphs)}", "".join(d))
    return _glyphs[key]


def text(s, x, y, size, fill=PAPER, wght=400, wdth=100, anchor="start"):
    font, b = shape(s, wght, wdth)
    k = size / _face.upem
    w = width(s, size, wght, wdth)
    x -= {"start": 0, "middle": w / 2, "end": w}[anchor]
    out, pen = "", 0
    for info, pos in zip(b.glyph_infos, b.glyph_positions):
        name, d = glyph(font, info.codepoint, (wght, wdth, info.codepoint))
        if d:
            out += f'<use href="#{name}" x="{pen + pos.x_offset}"/>'
        pen += pos.x_advance
    return f'<g fill="{fill}" transform="translate({n(x)} {n(y)}) scale({k:.5f} {-k:.5f})">{out}</g>'


def lines(rows, x, y, size, lead, **kw):
    return "".join(text(r, x, y + i * lead, size, **kw) for i, r in enumerate(rows))


def fit(s, w, wght, wdth):
    """Largest font size at which `s` is `w` wide."""
    return w / width(s, 1, wght, wdth)


def svg(name, w, h, body, title, desc="", css=""):
    defs = "".join(f'<path id="{i}" d="{d}"/>' for i, d in _glyphs.values() if d)
    _glyphs.clear()
    out = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{n(w)}" height="{n(h)}" '
           f'viewBox="0 0 {n(w)} {n(h)}" role="img" aria-label="{escape(desc or title)}">'
           f"<title>{escape(title)}</title>"
           + (f"<style>{css}</style>" if css else "") + f"<defs>{defs}</defs>" + body + "</svg>\n")
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(out)


def panel(w, h, r=20):
    return f'<rect width="{n(w)}" height="{n(h)}" rx="{r}" fill="{PANEL}"/>'


def icon(name, x, y, size, fill=PAPER):
    src = (HERE / "icons" / f"{name}.svg").read_text()
    box = re.search(r'viewBox="([^"]+)"', src).group(1).split()
    k = size / float(box[2])
    d = "".join(f'<path d="{p}"/>' for p in re.findall(r'<path[^>]*?\sd="([^"]+)"', src))
    return f'<g transform="translate({n(x)} {n(y)}) scale({k:.4f})" fill="{fill}">{d}</g>'


# ------------------------------------------------------------------- hero
# One 16 second story: three zones share traffic, zone B fails, traffic moves
# to A and C, a replacement starts, and B rejoins. "App online" never changes.
T, FAIL, REPLACE, HEAL = 16.0, 5.0, 7.5, 11.0


def windows(name, on, fade=0.25):
    """Keyframes that show an element only during the (start, end) windows."""
    ev = []
    for a, b in on:
        ev += [(a, 1), (b, 0)]
    ev.sort()
    state = 1 if any(a <= 0 < b for a, b in on) else 0
    ks = [(0, state)]
    for t, v in ev:
        if 0 < t < T:
            ks += [(t, state), (t + fade, v)]
            state = v
    ks.append((T, state))
    body = "".join(f"{t / T * 100:.2f}%{{opacity:{v}}}" for t, v in ks)
    return f"@keyframes {name}{{{body}}}.{name}{{animation:{name} {T:g}s linear infinite}}"


def hero(name, w, h, head, g):
    x0, xl, xz, xm, x1 = g["x"]
    ym, dy, r = g["y"], g["dy"], g["r"]
    ys = {"a": ym - dy, "b": ym, "c": ym + dy}
    c = g["bend"]

    def route(z):
        if z == "b":
            return f"M{x0} {ym}H{x1}"
        y = ys[z]
        return (f"M{x0} {ym}H{xl}C{xl + c} {ym} {xz - r - c} {y} {xz - r} {y}H{xz + r}"
                f"C{xz + r + c} {y} {xm - c} {ym} {xm} {ym}H{x1}")

    def branch(z):
        return route(z).replace(f"M{x0} {ym}H{xl}", f"M{xl} {ym}", 1).rsplit("H", 1)[0]

    # --- tracks
    tw = g["track"]
    b_track = f"M{xl} {ym}H{xm}"
    s = (f'<g fill="none" stroke="{TRACK}" stroke-width="{tw}" stroke-linecap="round">'
         f'<path d="M{x0} {ym}H{xl}M{xm} {ym}H{x1}"/><path d="{branch("a")}"/><path d="{branch("c")}"/>'
         f'<path class="up" d="{b_track}"/>'
         f'<path class="down" opacity="0" stroke-width="{tw / 3:.1f}" stroke-dasharray="1 {tw}" d="{b_track}"/></g>')

    # --- traffic
    speed = g["speed"]
    span = {"b": x1 - x0}
    span["a"] = span["c"] = span["b"] + g["extra"]
    count = g["count"]
    healthy, degraded = ["a", "b", "c"], ["a", "c"]
    i = j = 0
    dots = ""
    for k in range(count):
        t0 = k * T / count
        at_lb = t0 + (xl - x0) / speed
        past_b = t0 + (xz + r + 8 - x0) / speed
        # B takes a request only if it can finish it before failing, or after healing
        def ok(shift):
            return past_b - shift <= FAIL or at_lb - shift >= HEAL + 0.3
        b_ok = ok(0) if at_lb < T else ok(T)
        if b_ok:
            z = healthy[i % 3]
            i += 1
        else:
            z = degraded[j % 2]
            j += 1
        run = span[z] / speed / T
        dots += (f'<circle r="{g["dot"]}"><animateMotion dur="{T:g}s" begin="{t0 - T:.2f}s" repeatCount="indefinite" '
                 f'calcMode="linear" keyPoints="0;1;1" keyTimes="0;{run:.4f};1" path="{route(z)}"/>'
                 f'<animate attributeName="opacity" dur="{T:g}s" begin="{t0 - T:.2f}s" repeatCount="indefinite" '
                 f'calcMode="discrete" values="1;0" keyTimes="0;{run:.4f}"/></circle>')
    s += f'<g class="move" fill="{AMBER}">{dots}</g>'

    # --- stations
    def station(x, y, letter, color=MINT, cls="", extra=""):
        fs = r * 1.05
        return (f'<g {cls}><circle cx="{x}" cy="{y}" r="{r}" fill="{PANEL}" stroke="{color}" stroke-width="{g["ring"]}"{extra}/>'
                + text(letter, x, y + fs * 0.35, fs, fill=color if color != MINT else PAPER, wght=700, anchor="middle") + "</g>")

    s += station(xz, ys["a"], "A") + station(xz, ys["c"], "C")
    s += f'<circle cx="{xz}" cy="{ym}" r="{r + 4}" fill="{PANEL}"/>'
    s += station(xz, ym, "B", cls='class="up"')
    s += station(xz, ym, "B", color=CORAL, cls='class="bad" opacity="0"')
    circ = 2 * 3.14159 * r
    s += (f'<g class="new" opacity="0"><circle cx="{xz}" cy="{ym}" r="{r}" fill="{PANEL}" stroke="{TRACK}" stroke-width="{g["ring"]}"/>'
          f'<circle class="fill" cx="{xz}" cy="{ym}" r="{r}" fill="none" stroke="{AMBER}" stroke-width="{g["ring"]}" '
          f'stroke-dasharray="{circ:.0f}" transform="rotate(-90 {xz} {ym})"/>'
          + text("B", xz, ym + r * .37, r * 1.05, fill=AMBER, wght=700, anchor="middle") + "</g>")

    # ends: visitors, balancer, app
    e = g["end"]
    s += f'<circle cx="{x0}" cy="{ym}" r="{e}" fill="{AMBER}"/>'
    s += f'<rect x="{xl - e}" y="{ym - e * 1.6}" width="{e * 2}" height="{e * 3.2}" rx="{e}" fill="{PAPER}"/>'
    s += f'<circle cx="{x1}" cy="{ym}" r="{e * 1.7}" fill="{MINT}"/>'
    s += (f'<path d="M{x1 - e * .7} {ym}l{e * .5} {e * .55} {e * .95} -{e * 1.1}" fill="none" stroke="{PANEL}" '
          f'stroke-width="{e * .32:.1f}" stroke-linecap="round" stroke-linejoin="round"/>')
    fs = g["label"]
    s += text("Visitors", x0 - e, ym + e + fs * 1.6, fs, fill=MUTED, wght=500)
    s += text("App online", x1 + e * 1.7, ym + e * 1.7 + fs * 1.45, fs, fill=MINT, wght=600, anchor="end")

    # --- captions
    cx, cy, cs, cl = g["cap"]
    for i, (cls, rows) in enumerate(g["story"]):
        s += (f'<g class="{cls}"' + (' opacity="0"' if i else "") + ">"
              + lines(rows, cx, cy, cs, cl, fill=PAPER, wght=500) + "</g>")

    css = (windows("up", [(0, FAIL), (HEAL, T + 1)]) + windows("down", [(FAIL, HEAL)])
           + windows("bad", [(FAIL, REPLACE)]) + windows("new", [(REPLACE, HEAL)])
           + windows("s1", [(0, FAIL), (HEAL + 2.6, T + 1)]) + windows("s2", [(FAIL, REPLACE)])
           + windows("s3", [(REPLACE, HEAL)]) + windows("s4", [(HEAL, HEAL + 2.6)])
           + f"@keyframes fill{{0%,{REPLACE / T * 100:.2f}%{{stroke-dashoffset:{circ:.0f}}}"
             f"{HEAL / T * 100:.2f}%,100%{{stroke-dashoffset:0}}}}.fill{{animation:fill {T:g}s linear infinite}}"
           + "@media (prefers-reduced-motion:reduce){*{animation:none!important}.move{display:none}}")
    svg(name, w, h, panel(w, h) + head + s, "Muhammad Ali Ahmed, DevOps engineer",
        "Muhammad Ali Ahmed, DevOps engineer. Animated diagram: visitor traffic is shared by three zones. "
        "Zone B fails, traffic moves to zones A and C, a replacement starts, and the app stays online throughout.", css)


def build_hero():
    nm, W, D = "Muhammad Ali Ahmed", 800, 118
    fs = fit(nm, W, 800, D)
    head = text(nm, 38, 40 + fs * .72, fs, wght=800, wdth=D)
    y = 40 + fs * .72
    head += text("DevOps engineer, AWS Certified Professional", 40, y + 42, 23, fill=AMBER, wght=600)
    head += text("I automate cloud infrastructure so teams ship faster, spend less, and recover quicker.",
                 40, y + 72, 18.5, fill=MUTED)
    hero("hero.svg", 880, 470, head, dict(
        x=(52, 270, 490, 690, 820), y=312, dy=86, r=25, bend=66, track=12, ring=5, dot=4.6, end=11,
        speed=125, extra=48, count=44, label=15.5, cap=(40, 404, 18, 25),
        story=[("s1", ["Three zones share", "the traffic."]),
               ("s2", ["Zone B goes down.", "Traffic shifts to A and C."]),
               ("s3", ["A replacement for B", "starts on its own."]),
               ("s4", ["B is back.", "Nobody noticed."])]))
    fs = fit("Muhammad", 350, 800, D)
    head = text("Muhammad", 23, 26 + fs * .72, fs, wght=800, wdth=D)
    head += text("Ali Ahmed", 23, 26 + fs * 1.66, fs, wght=800, wdth=D)
    y = 26 + fs * 1.66
    head += lines(["DevOps engineer,", "AWS Certified Professional"], 25, y + 40, 21, 27, fill=AMBER, wght=600)
    head += lines(["I automate cloud infrastructure", "so teams ship faster, spend less,", "and recover quicker."],
                  25, y + 104, 19, 26, fill=MUTED)
    hero("hero-mobile.svg", 400, 580, head, dict(
        x=(36, 112, 204, 296, 362), y=400, dy=66, r=20, bend=30, track=9, ring=4, dot=3.8, end=9,
        speed=62, extra=34, count=44, label=16, cap=(25, 528, 19, 26),
        story=[("s1", ["Three zones share the traffic."]),
               ("s2", ["Zone B goes down.", "Traffic shifts to A and C."]),
               ("s3", ["A replacement for B", "starts on its own."]),
               ("s4", ["B is back. Nobody noticed."])]))


# ----------------------------------------------------------------- impact
IMPACT = [
    (80, "less downtime", "Highly available AWS architecture"),
    (25, "lower cloud costs", "Predictive scaling and rightsizing"),
    (40, "faster deployments", "Fully automated CI/CD pipelines"),
    (50, "faster incident recovery", "Prometheus and Grafana monitoring"),
]


def bar(x, y, w, h, cut):
    keep = w * (100 - cut) / 100
    return (f'<rect x="{n(x + 1)}" y="{n(y + 1)}" width="{n(w - 2)}" height="{n(h - 2)}" rx="{n(h / 2 - 1)}" fill="none" '
            f'stroke="{MUTED}" stroke-width="1.6" stroke-dasharray="3 5" stroke-opacity=".75"/>'
            f'<rect x="{n(x)}" y="{n(y)}" width="{n(keep)}" height="{n(h)}" rx="{n(h / 2)}" fill="{MINT}"/>')


def legend(x, y, size):
    s = bar(x, y - 11, 26, 13, 100).replace(f'<rect x="{n(x)}" y="{n(y - 11)}" width="0"', '<rect width="0"')
    s += text("Before", x + 34, y, size, fill=MUTED, wght=500)
    x2 = x + 34 + width("Before", size, 500) + 24
    s += f'<rect x="{n(x2)}" y="{y - 11}" width="26" height="13" rx="6.5" fill="{MINT}"/>'
    return s + text("After", x2 + 34, y, size, fill=MUTED, wght=500)


def build_impact():
    title, desc = "Impact", "80% less downtime, 25% lower cloud costs, 40% faster deployments, 50% faster incident recovery."
    s, row, top = legend(440, 46, 15.5), 78, 72
    for i, (v, what, how) in enumerate(IMPACT):
        y = top + i * row
        s += text(f"{v}%", 38, y + 43, 44, wght=800, wdth=112)
        s += text(what, 160, y + 25, 20, wght=600)
        s += text(how, 160, y + 48, 16, fill=MUTED)
        s += bar(440, y + 13, 400, 28, v)
    svg("impact.svg", 880, top + 4 * row + 6, panel(880, top + 4 * row + 6) + s, title, desc)

    s, row, top = legend(25, 44, 17), 142, 66
    for i, (v, what, how) in enumerate(IMPACT):
        y = top + i * row
        num = f"{v}%"
        s += text(num, 24, y + 42, 46, wght=800, wdth=112)
        s += text(what, 24 + width(num, 46, 800, 112) + 14, y + 41, 20, wght=600)
        s += bar(25, y + 58, 350, 24, v)
        s += text(how, 25, y + 107, 18, fill=MUTED)
    svg("impact-mobile.svg", 400, top + 4 * row, panel(400, top + 4 * row) + s, title, desc)


# ---------------------------------------------------------------- project
STEPS = [
    (["SQL injection"], ["Gets past", "the login"], CORAL),
    (["Command injection"], ["Runs code on", "the EC2 server"], CORAL),
    (["Stolen credentials"], ["AWS keys used by", "the attacker"], CORAL),
    (["GuardDuty alert"], ["AWS flags the", "attack"], MINT),
]


def mark(i, x, y, color):
    s = f'<circle cx="{x}" cy="{y}" r="21" fill="{PANEL if color == CORAL else color}" stroke="{color}" stroke-width="5"/>'
    ink = color if color == CORAL else PANEL
    if color == CORAL:
        return s + text(str(i + 1), x, y + 7.4, 21, fill=ink, wght=700, anchor="middle")
    return s + (f'<path d="M{x} {y - 11}V{y + 3}M{x} {y + 10}v.1" stroke="{ink}" stroke-width="5" stroke-linecap="round"/>')


def build_project():
    title = "AWS GuardDuty threat detection lab"
    desc = ("The attack in four steps: SQL injection gets past the login, command injection runs code on the EC2 server, "
            "stolen AWS credentials are used by the attacker, and GuardDuty raises an alert.")
    xs = [61, 281, 501, 721]
    y = 66
    s = f'<path d="M{xs[0]} {y}H{xs[2]}" stroke="{CORAL}" stroke-width="10"/>'
    s += f'<path d="M{xs[2]} {y}H{xs[3]}" stroke="{CORAL}" stroke-width="5" stroke-dasharray="1 13" stroke-linecap="round"/>'
    for i, (a, b, col) in enumerate(STEPS):
        s += mark(i, xs[i], y, col)
        s += text(a[0], xs[i] - 23, y + 60, 19.5, wght=650)
        s += lines(b, xs[i] - 23, y + 85, 16, 21, fill=MUTED)
    svg("guardduty.svg", 880, 204, panel(880, 204) + s, title, desc)

    row, x = 88, 48
    ys = [52 + i * row for i in range(4)]
    s = f'<path d="M{x} {ys[0]}V{ys[2]}" stroke="{CORAL}" stroke-width="10"/>'
    s += f'<path d="M{x} {ys[2]}V{ys[3]}" stroke="{CORAL}" stroke-width="5" stroke-dasharray="1 13" stroke-linecap="round"/>'
    for i, (a, b, col) in enumerate(STEPS):
        s += mark(i, x, ys[i], col)
        s += text(a[0], 90, ys[i] - 2, 21, wght=650)
        s += text(" ".join(b), 90, ys[i] + 23, 18, fill=MUTED)
    svg("guardduty-mobile.svg", 400, 368, panel(400, 368) + s, title, desc)


# ------------------------------------------------------- buttons and chips
GLOBE = '<g fill="none" stroke="{c}" stroke-width="1.9"><circle cx="{x}" cy="{y}" r="9"/><ellipse cx="{x}" cy="{y}" rx="4" ry="9"/><path d="M{l} {y}h18"/></g>'
MAIL = '<g fill="none" stroke="{c}" stroke-width="1.9" stroke-linejoin="round"><rect x="{l}" y="{t}" width="19" height="14" rx="2.5"/><path d="M{l} {t2}l9.5 7 9.5-7"/></g>'


def chip(file, label, ic, h=34, size=15.5, bg=PANEL, ink=PAPER, wght=500):
    pad, isz = h * .4, h * .53
    w = round(pad + isz + 8 + width(label, size, wght) + pad)
    s = f'<rect width="{w}" height="{h}" rx="{h / 2:g}" fill="{bg}"/>'
    cy = h / 2
    if ic == "globe":
        s += GLOBE.format(c=ink, x=n(pad + 10), y=n(cy), l=n(pad + 1))
    elif ic == "mail":
        s += MAIL.format(c=ink, l=n(pad), t=n(cy - 7), t2=n(cy - 5))
    else:
        s += icon(ic, pad, cy - isz / 2, isz, ink)
    s += text(label, pad + isz + 8, cy + size * .35, size, fill=ink, wght=wght)
    svg(file, w, h, s, label)


def cert(file, name, level):
    h, w = 66, round(84 + width("AWS Certified Solutions Architect", 18, 650) + 26)
    s = panel(w, h, 14) + icon("amazonwebservices", 22, 11, 44, AMBER)
    s += text(name, 84, 29, 18, wght=650) + text(level, 84, 50, 15.5, fill=MUTED)
    svg(file, w, h, s, f"{name}, {level}")


TOOLS = {
    "aws": ("AWS", "amazonwebservices"), "gcp": ("Google Cloud", "googlecloud"),
    "cloudflare": ("Cloudflare", "cloudflare"), "digitalocean": ("DigitalOcean", "digitalocean"),
    "terraform": ("Terraform", "terraform"), "ansible": ("Ansible", "ansible"), "vagrant": ("Vagrant", "vagrant"),
    "bash": ("Bash", "gnubash"), "python": ("Python", "python"),
    "docker": ("Docker", "docker"), "kubernetes": ("Kubernetes", "kubernetes"),
    "githubactions": ("GitHub Actions", "githubactions"), "jenkins": ("Jenkins", "jenkins"),
    "prometheus": ("Prometheus", "prometheus"), "grafana": ("Grafana", "grafana"), "loki": ("Loki / Promtail", "loki"),
    "linux": ("Linux", "linux"), "ubuntu": ("Ubuntu", "ubuntu"), "redhat": ("Red Hat", "redhat"),
    "centos": ("CentOS", "centos"),
}


def build_small():
    for key, (label, ic) in TOOLS.items():
        chip(f"tools/{key}.svg", label, ic)
    chip("btn-website.svg", "Website", "globe", 42, 17, AMBER, PANEL, 650)
    chip("btn-linkedin.svg", "LinkedIn", "linkedin", 42, 17, wght=600)
    chip("btn-medium.svg", "Medium", "medium", 42, 17, wght=600)
    chip("btn-email.svg", "Email", "mail", 42, 17, wght=600)
    chip("btn-x.svg", "X", "x", 42, 17, wght=600)
    cert("cert-devops.svg", "AWS Certified DevOps Engineer", "Professional")
    cert("cert-architect.svg", "AWS Certified Solutions Architect", "Associate")


if __name__ == "__main__":
    build_hero()
    build_impact()
    build_project()
    build_small()
