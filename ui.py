"""Look and feel of the app: the lavender design, the same colours as the project presentation.

Lavender page, white cards with a coloured side bar, purple buttons and a deep-purple menu.
Colours and fonts are set in .streamlit/config.toml; this file adds the details:
  - inject_css()      global styles
  - header()          the title block at the top of every page (title + one short line)
  - ok() / err()      success and error notes (errors show the database's own message)
  - stats()           a row of big figures (dashboard, seating, invigilators)
  - step_card()       one step of the dashboard checklist, with its status
  - bar_list()        small horizontal bars (hall occupancy, duty load)
  - panel()           a white card with a heading
  - seat_ticket()     the answer card of the roll-number lookup
  - login()           the sign-in screen
  - SEATMAP_CSS       styles for the printable hall plan (Seating map page)
"""
import hmac
import os
from html import escape

import streamlit as st

# ---------------------------------------------------------------- design tokens (from the presentation)
INK, MUTED, PAGE, CARD, LINE = "#2B2A44", "#6E6B8C", "#F6F4FF", "#FFFFFF", "#E3DEF8"
PURPLE, DEEP, LAVENDER, GREEN, CORAL, AMBER = "#6A4CD4", "#3A2872", "#E6E0FF", "#429A7B", "#E0687A", "#E0A93B"

# Soft course colours for the hall plan. They differ in lightness as well as hue, and every
# seat also prints its course code, so colour never carries the meaning on its own.
COURSE_COLOURS = ["#B9A8FF", "#9ED3BF", "#F4AFB9", "#F2CF85", "#9CC3F0", "#D9B8F2", "#C8DE9A", "#F5C09A"]

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

# Lucide icons (MIT licence), inlined as SVG so no extra package is needed
_ICON = {
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/>'
             '<path d="M12 9v4"/><path d="M12 17h.01"/>',
    "seat": '<path d="M7 13V6a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v7"/><path d="M5 13h14v3H5z"/><path d="M7 16v4"/>'
            '<path d="M17 16v4"/>',
}


def icon(name, size=20):
    """Return an inline Lucide SVG icon."""
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{_ICON[name]}</svg>')


CSS = f"""
<style>
:root {{ --ink:{INK}; --muted:{MUTED}; --page:{PAGE}; --card:{CARD}; --line:{LINE}; --purple:{PURPLE};
        --deep:{DEEP}; --lav:{LAVENDER}; --green:{GREEN}; --coral:{CORAL}; --amber:{AMBER}; }}
/* the lavender circle in the top-right corner, as on every slide */
[data-testid="stMain"]::before {{ content: ""; position: fixed; top: -130px; right: -110px; width: 300px; height: 300px;
  border-radius: 50%; background: var(--lav); z-index: 0; pointer-events: none; }}
[data-testid="stMainBlockContainer"] {{ position: relative; z-index: 1; padding-top: 2.2rem; max-width: 1240px; }}
[data-testid="stHeader"] {{ background: transparent; }}
h1, h2, h3, h4 {{ letter-spacing: -.005em; color: var(--ink); }}
code, pre {{ font-family: 'JetBrains Mono', Consolas, monospace !important; }}

/* menu: deep purple, current page marked with a light bar */
[data-testid="stNavSectionHeader"] {{ text-transform: uppercase; letter-spacing: .14em; font-size: .68rem !important;
  opacity: .7; }}
[data-testid="stSidebarNavLink"] {{ border-radius: 10px; transition: background .15s, padding-left .15s; }}
[data-testid="stSidebarNavLink"]:hover {{ padding-left: 1.05rem; }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ background: rgba(255,255,255,.13);
  box-shadow: inset 4px 0 0 #C9BCFF; }}
.side-foot {{ font-size: .8rem; line-height: 1.5; padding: .2rem 0 .5rem; color: #C9BCFF; }}
.side-foot b {{ color: #FFFFFF; font-weight: 600; }}

/* buttons lift slightly on hover */
.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] > button {{
  font-weight: 600; transition: transform .12s, box-shadow .12s; }}
.stButton > button:hover, .stDownloadButton > button:hover, [data-testid="stFormSubmitButton"] > button:hover {{
  transform: translateY(-1px); box-shadow: 0 4px 12px rgba(106,76,212,.22); }}
[data-testid="stForm"], [data-testid="stExpander"] details {{ background: var(--card); border-color: var(--line); }}
[data-testid="stPageLink"] a {{ border: 1.5px solid var(--line); background: var(--card); border-radius: 10px;
  padding: .5rem .8rem; transition: border-color .15s, transform .15s; }}
[data-testid="stPageLink"] a:hover {{ border-color: var(--purple); transform: translateY(-1px); }}
[data-testid="stTabs"] button p {{ font-weight: 600; }}

/* page header: bold upper-case title and one short line, like the slides */
.pg-head {{ margin-bottom: 1.2rem; }}
.pg-head h1 {{ margin: 0; padding: 0; font-size: 2.2rem; line-height: 1.1; text-transform: uppercase;
  letter-spacing: .01em; font-weight: 700; }}
.pg-head p {{ margin: .35rem 0 0; color: var(--muted); font-weight: 600; font-size: 1.05rem; }}

/* white cards with a coloured bar on the left */
.card {{ position: relative; background: var(--card); border: 1.5px solid var(--line); border-radius: 14px;
  padding: 1rem 1.2rem 1rem 1.6rem; height: 100%; }}
.card::before {{ content: ""; position: absolute; left: -1.5px; top: 12px; bottom: 12px; width: 8px;
  border-radius: 0 4px 4px 0; background: var(--purple); }}
.card.green::before {{ background: var(--green); }} .card.coral::before {{ background: var(--coral); }}
.card.deep::before {{ background: var(--deep); }} .card.plain::before {{ display: none; }}

/* row of big figures */
.stats {{ display: grid; grid-template-columns: repeat(var(--n, 4), 1fr); gap: 14px; margin: .2rem 0 1.2rem; }}
.stat {{ background: var(--card); border: 1.5px solid var(--line); border-radius: 14px; padding: 1rem .8rem .9rem;
  text-align: center; }}
.stat .n {{ font-size: 2.3rem; font-weight: 700; line-height: 1; color: var(--purple); font-variant-numeric: tabular-nums; }}
.stat .n small {{ font-size: 1.15rem; color: var(--muted); font-weight: 600; }}
.stat .l {{ color: var(--muted); margin-top: .45rem; font-size: .92rem; }}
.stat.done .n {{ color: var(--green); }}

/* dashboard checklist */
[class*="st-key-step"] {{ background: var(--card); border: 1.5px solid var(--line) !important; border-radius: 14px;
  padding: .95rem 1rem .9rem !important; gap: .55rem; }}
.step {{ display: flex; flex-direction: column; gap: .5rem; min-height: 5.6rem; }}
.step .top {{ display: flex; justify-content: space-between; align-items: center; gap: .4rem; }}
.step .dot {{ flex: none; width: 34px; height: 34px; border-radius: 50%; background: var(--purple); color: #fff;
  display: flex; align-items: center; justify-content: center; font-weight: 700; }}
.step .dot.ok {{ background: var(--green); }}
.step b {{ display: block; font-size: 1.02rem; color: var(--ink); line-height: 1.2; }}
.tag {{ display: inline-block; text-align: right; font-size: .74rem; font-weight: 700; border-radius: 99px; padding: .12rem .55rem;
  background: var(--lav); color: var(--deep); }}
.tag.ok {{ background: #DDF1E8; color: #2E7259; }} .tag.todo {{ background: #FDE3E7; color: #A8384B; }}

/* notes: success (green bar) and refused by the database (coral bar) */
.note {{ display: flex; gap: .8rem; align-items: flex-start; background: var(--card); border: 1.5px solid var(--line);
  border-left: 6px solid var(--green); border-radius: 12px; padding: .8rem 1rem; margin: .6rem 0;
  animation: rise .25s ease-out; }}
.note .ic {{ color: var(--green); margin-top: 2px; }}
.note b {{ display: block; margin-bottom: .1rem; }}
.note span {{ color: var(--muted); }}
.note.bad {{ border-left-color: var(--coral); }} .note.bad .ic {{ color: var(--coral); }}
@keyframes rise {{ from {{ opacity: 0; transform: translateY(4px); }} to {{ opacity: 1; transform: none; }} }}

/* panels and bars */
.panel {{ background: var(--card); border: 1.5px solid var(--line); border-radius: 14px; padding: 1.05rem 1.25rem;
  margin-bottom: 1rem; }}
.panel h3 {{ font-size: 1.15rem; margin: 0 0 .15rem; padding: 0; color: var(--deep); }}
.panel .sub {{ color: var(--muted); font-size: .86rem; margin-bottom: .6rem; }}
.bars .row {{ display: grid; grid-template-columns: minmax(7rem, 11rem) 1fr 5.4rem; gap: .9rem; align-items: center;
  padding: .5rem 0; border-top: 1px solid #F0EDFB; font-size: .92rem; }}
.bars .row:first-child {{ border-top: 0; }}
.bars .track {{ height: 10px; background: #EEEAFD; border-radius: 99px; overflow: hidden; }}
.bars .fill {{ height: 100%; background: var(--purple); border-radius: 99px; transform-origin: left;
  animation: grow .7s ease-out both; }}
.bars .fill.warn {{ background: var(--amber); }} .bars .fill.full {{ background: var(--coral); }}
.bars .v {{ text-align: right; font-variant-numeric: tabular-nums; color: var(--muted); }}
.bars small {{ display: block; color: var(--muted); font-size: .76rem; }}
@keyframes grow {{ from {{ transform: scaleX(0); }} to {{ transform: scaleX(1); }} }}
.empty {{ color: var(--muted); font-style: italic; }}
.chips span {{ display: inline-block; font-size: .8rem; font-weight: 600; border-radius: 99px;
  background: var(--lav); color: var(--deep); padding: .16rem .6rem; margin: 0 .3rem .35rem 0; }}

/* roll-number lookup answer */
.ticket {{ display: flex; gap: 1.2rem; align-items: center; background: var(--deep); color: #fff; border-radius: 16px;
  padding: 1.1rem 1.4rem; margin: .5rem 0; }}
.ticket .ic {{ flex: none; width: 54px; height: 54px; border-radius: 50%; background: var(--purple);
  display: flex; align-items: center; justify-content: center; }}
.ticket .who {{ font-size: .85rem; color: #C9BCFF; }}
.ticket .where {{ font-size: 1.6rem; font-weight: 700; line-height: 1.15; }}
.ticket .when {{ font-size: .92rem; color: #E6E0FF; }}

/* sign-in */
.login-art {{ background: var(--deep); color: #fff; border-radius: 18px; padding: 2.4rem 2.3rem; min-height: 440px;
  display: flex; flex-direction: column; justify-content: space-between; position: relative; overflow: hidden; }}
.login-art::after {{ content: ""; position: absolute; right: -90px; top: -90px; width: 240px; height: 240px;
  border-radius: 50%; background: rgba(201,188,255,.18); }}
.login-art h1 {{ color: #fff !important; font-size: 2.6rem; line-height: 1.08; margin: .4rem 0 .8rem; padding: 0;
  text-transform: uppercase; }}
.login-art p {{ color: #E6E0FF; margin: 0; max-width: 34ch; }}
.login-art .k {{ font-size: .76rem; letter-spacing: .14em; text-transform: uppercase; color: #C9BCFF; font-weight: 700; }}
.login-art .fine {{ font-size: .76rem; color: #C9BCFF; letter-spacing: .08em; text-transform: uppercase; margin-top: .9rem; }}
@media (max-width: 900px) {{ .stats {{ grid-template-columns: repeat(2, 1fr); }} .login-art {{ min-height: 0; }} }}
</style>
"""


def inject_css():
    """Add the global stylesheet to the page (call once per run)."""
    st.markdown(CSS, unsafe_allow_html=True)


def logo():
    """Wordmark at the top of the menu (a smaller mark when the menu is collapsed)."""
    st.logo(os.path.join(ASSETS, "logo.svg"), icon_image=os.path.join(ASSETS, "mark.svg"), size="large")


def header(title, sub=""):
    """Page title block: bold upper-case title and one short line under it."""
    st.markdown(f"<div class='pg-head'><h1>{escape(title)}</h1>{f'<p>{escape(sub)}</p>' if sub else ''}</div>",
                unsafe_allow_html=True)


def _note(kind, title, msg, hint=""):
    """Draw one note card: kind is 'good' (green) or 'bad' (red), with a title, message and optional hint."""
    body = escape(str(msg)).replace("\n", "<br>")
    extra = f"<br><span>{escape(hint)}</span>" if hint else ""
    st.markdown(f"<div class='note {kind}' role='{'alert' if kind == 'bad' else 'status'}'>"
                f"<div class='ic'>{icon('check' if kind == 'good' else 'alert')}</div>"
                f"<div><b>{escape(title)}</b><span>{body}</span>{extra}</div></div>", unsafe_allow_html=True)


def ok(msg, title="Saved"):
    """Green success note."""
    _note("good", title, msg)


def err(msg, title="Not allowed", hint="Nothing was saved."):
    """Coral error note. `msg` is usually PostgreSQL's own message from a trigger or constraint."""
    _note("bad", title, msg, hint)


def stats(items):
    """A row of big figures. items: (value, label) or (value, of, label) tuples; a value equal to
    its 'of' is shown in green (the step is done)."""
    cells = []
    for it in items:
        val, of, label = it if len(it) == 3 else (it[0], None, it[1])
        done = " done" if of is not None and of and val == of else ""
        tail = f"<small> / {escape(str(of))}</small>" if of is not None else ""
        cells.append(f"<div class='stat{done}'><div class='n'>{escape(str(val))}{tail}</div>"
                     f"<div class='l'>{escape(label)}</div></div>")
    st.markdown(f"<div class='stats' style='--n:{len(items)}'>{''.join(cells)}</div>", unsafe_allow_html=True)


def step_card(n, title, status, done):
    """Heading of one checklist step: numbered dot (green tick when done) and a status tag."""
    dot = f"<div class='dot ok'>{icon('check', 18)}</div>" if done else f"<div class='dot'>{n}</div>"
    tag = f"<span class='tag {'ok' if done else 'todo'}'>{escape(status)}</span>"
    st.markdown(f"<div class='step'><div class='top'>{dot}{tag}</div><b>{escape(title)}</b></div>",
                unsafe_allow_html=True)


def bar_list(rows, kind="progress"):
    """Horizontal bars as HTML. rows: (label, sub-label, value, maximum) tuples.
    kind="progress": more is better, so the bar stays purple.
    kind="capacity": a limit (hall seats, duty limit); amber from 85 % so a full hall or a teacher
    at the limit stands out. Coral only when a value is over its maximum."""
    out = []
    for label, sub, val, mx in rows:
        pct = 0 if not mx else min(100, round(100 * val / mx))
        cls = "full" if mx and val > mx else "warn" if kind == "capacity" and pct >= 85 else ""
        out.append(f"<div class='row'><div>{escape(str(label))}<small>{escape(str(sub))}</small></div>"
                   f"<div class='track' role='img' aria-label='{val} of {mx}'>"
                   f"<div class='fill {cls}' style='width:{pct}%'></div></div>"
                   f"<div class='v'>{val} / {mx}</div></div>")
    return f"<div class='bars'>{''.join(out)}</div>"


def panel(title, inner_html, sub=""):
    """A white card with a heading and an optional one-line description."""
    st.markdown(f"<div class='panel'><h3>{escape(title)}</h3>"
                f"{f'<div class=sub>{escape(sub)}</div>' if sub else ''}{inner_html}</div>",
                unsafe_allow_html=True)


def chips(words):
    """Small rounded labels, e.g. the course codes of a sitting."""
    st.markdown("<div class='chips'>" + "".join(f"<span>{escape(str(w))}</span>" for w in words) + "</div>",
                unsafe_allow_html=True)


def seat_ticket(name, roll, course, where, when):
    """Answer card of the roll-number lookup: who, which hall and seat, and when."""
    st.markdown(f"<div class='ticket'><div class='ic'>{icon('seat', 28)}</div><div>"
                f"<div class='who'>{escape(roll)} · {escape(name)} · {escape(course)}</div>"
                f"<div class='where'>{escape(where)}</div><div class='when'>{escape(when)}</div></div></div>",
                unsafe_allow_html=True)


def seat_motif():
    """A small hall plan for the sign-in panel: a front desk and rows of seats with courses mixed."""
    cols, rows, size, gap = 9, 4, 22, 8
    rects = []
    for r in range(rows):
        for c in range(cols):
            colour = COURSE_COLOURS[(c + 2 * r) % 3]
            rects.append(f"<rect x='{c * (size + gap)}' y='{r * (size + gap) + 18}' width='{size}' height='{size}' "
                         f"rx='4' fill='{colour}' opacity='{0.95 - r * 0.15:.2f}'/>")
    w, h = cols * (size + gap) - gap, rows * (size + gap) + 18
    return (f"<svg width='{w}' height='{h}' viewBox='0 0 {w} {h}' aria-hidden='true'>"
            f"<rect x='0' y='0' width='{w}' height='6' rx='3' fill='#FFFFFF'/>" + "".join(rects) + "</svg>")


def login():
    """Sign-in screen. Username/password come from APP_USER / APP_PASS (default admin / admin123)."""
    user, pw = os.getenv("APP_USER", "admin"), os.getenv("APP_PASS", "admin123")
    st.write("")
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.markdown(
            "<div class='login-art'><div><div class='k'>Exam cell · DBMS project</div>"
            "<h1>Every seat<br>accounted for</h1><p>Seat students, assign invigilators and print hall plans.</p>"
            "</div><div>" + seat_motif()
            + "<div class='fine'>Gati Shakti Vishwavidyalaya · B.Tech AI &amp; Data Science</div></div></div>",
            unsafe_allow_html=True)
    with right:
        header("Sign in", "Exam Seating & Invigilation Optimizer")
        with st.form("login"):
            u = st.text_input("Username", placeholder="Enter username")
            p = st.text_input("Password", type="password", placeholder="Enter password")
            if st.form_submit_button("Sign in", type="primary", width="stretch"):
                if hmac.compare_digest(u.encode(), user.encode()) and hmac.compare_digest(p.encode(), pw.encode()):
                    st.session_state.auth = True
                    st.session_state.user = u
                    st.rerun()
                else:
                    _note("bad", "Sign-in failed", "Incorrect username or password.")
        st.caption("Demo account: admin / admin123")


# ------------------------------------------------------------- printable hall plan
SEATMAP_CSS = """
body{font-family:'Instrument Sans','Segoe UI',Arial,sans-serif;background:#F6F4FF;margin:0;padding:18px;color:#2B2A44}
.sheet{background:#FFFFFF;border:1.5px solid #E3DEF8;border-radius:14px;max-width:1000px;margin:0 auto 26px;
  padding:24px 28px;page-break-after:always}
.top{display:flex;justify-content:space-between;align-items:flex-end;gap:20px;border-bottom:2px solid #E3DEF8;
  padding-bottom:12px}
.eb{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:#6A4CD4;font-weight:700}
h1{font-weight:700;font-size:32px;margin:4px 0 0;line-height:1;text-transform:uppercase;color:#2B2A44}
.meta{text-align:right;font-size:13px;line-height:1.65;color:#6E6B8C}.meta b{color:#2B2A44}
.legend{margin:14px 0 4px;font-size:12px}.legend span{display:inline-block;margin:0 8px 6px 0;padding:3px 9px;
  border-radius:99px;font-weight:600}
.legend em{font-style:normal;color:#6E6B8C}
.front{margin:12px 0 10px;text-align:center;font-size:11px;letter-spacing:.3em;text-transform:uppercase;
  color:#FFFFFF;background:#3A2872;padding:7px;border-radius:8px}
.grid{display:grid;gap:7px}
.seat{border:1px solid #2B2A4418;border-top-width:5px;border-radius:7px;padding:5px 2px 6px;text-align:center;
  min-height:44px}
.seat small{display:block;font-size:9.5px;color:#6E6B8C;letter-spacing:.04em}
.seat b{display:block;font-family:'JetBrains Mono',Consolas,monospace;font-size:12.5px;margin:1px 0}
.seat.empty{border-style:dashed;border-top-width:1px;background:transparent;color:#B9B3D6}
.foot{display:flex;justify-content:space-between;gap:16px;margin-top:14px;padding-top:10px;
  border-top:1px solid #E3DEF8;font-size:12.5px;color:#6E6B8C}
.ok{color:#429A7B;font-weight:700}.warn{color:#E0687A;font-weight:700}
@media print{body{background:#fff;padding:0}.sheet{border:0;margin:0;max-width:none}}
"""

NOTICE_CSS = """
body{font-family:'Segoe UI',Arial,sans-serif;margin:26px;color:#2B2A44}
.pb{page-break-after:always}
.eb{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:#6A4CD4;font-weight:700}
h1{font-weight:700;font-size:28px;margin:4px 0 2px;text-transform:uppercase}
h2{font-size:15px;font-weight:600;color:#6E6B8C;margin:0 0 12px;padding-bottom:10px;border-bottom:2px solid #E3DEF8}
table{border-collapse:collapse;width:100%}
th{background:#EEEAFD;color:#3A2872;text-align:left;font-size:12px;letter-spacing:.06em;text-transform:uppercase}
th,td{border-bottom:1px solid #E3DEF8;padding:6px 10px}
td:nth-child(4){font-family:Consolas,monospace;font-weight:600}
"""
