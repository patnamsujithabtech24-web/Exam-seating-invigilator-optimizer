"""Look and feel of the app: the "Hall Ledger" design.

Ivory paper, forest-green ink and muted brass, like an exam cell's register.
Colours and fonts are set in .streamlit/config.toml; this file adds the details:
  - inject_css()      global styles
  - header()          the title block at the top of every page
  - ok() / err()      success and error notes (errors show the database's own message)
  - ledger()          the row of big figures on the dashboard
  - bar_list()        small horizontal progress bars (readiness, hall occupancy, duty load)
  - panel()           a plain card with a serif heading
  - login()           the sign-in screen
  - SEATMAP_CSS       styles for the printable hall plan (Seating Map page)
"""
import hmac
import os
from html import escape

import streamlit as st

# ---------------------------------------------------------------- design tokens
INK, INK_2, PAPER, CARD, RULE = "#1C1B17", "#57534A", "#F3EEE3", "#FBF9F4", "#D8CFBC"
FOREST, BRASS, BRASS_TEXT, CLAY = "#1E3A2F", "#B08A3E", "#7A561C", "#A94A26"

# Muted course colours for the hall plan. They differ in lightness as well as hue, and every
# seat also prints its course code, so colour never carries the meaning on its own.
COURSE_COLOURS = ["#E7C66B", "#A9C6B4", "#E3A88C", "#B9C3DF", "#D8B6C4", "#C8D48E", "#9EC3CE", "#E6D5AC"]

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

# Lucide icons (MIT licence), inlined as SVG so no extra package is needed
_ICON = {
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/>'
             '<path d="M12 9v4"/><path d="M12 17h.01"/>',
}


def icon(name, size=20):
    """Return an inline Lucide SVG icon."""
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{_ICON[name]}</svg>')


CSS = f"""
<style>
:root {{ --ink:{INK}; --ink2:{INK_2}; --paper:{PAPER}; --card:{CARD}; --rule:{RULE};
        --forest:{FOREST}; --brass:{BRASS}; --brass-t:{BRASS_TEXT}; --clay:{CLAY}; }}
/* faint ruled-paper texture behind the main area */
[data-testid="stMain"] {{
  background-image: repeating-linear-gradient(0deg, transparent 0 31px, rgba(120,104,70,.055) 31px 32px); }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stMainBlockContainer"] {{ padding-top: 2.4rem; max-width: 1240px; }}
/* headings in Fraunces; Georgia is the offline fallback on Windows */
h1, h2, h3, h4 {{ font-family: Fraunces, Georgia, 'Times New Roman', serif !important; letter-spacing: -.01em; }}
code, pre {{ font-family: 'JetBrains Mono', Consolas, monospace !important; }}

/* sidebar: forest green, section headers in small caps, current page marked with a brass rule */
[data-testid="stSidebar"] {{ border-right: 1px solid #16302A; }}
[data-testid="stNavSectionHeader"] {{ text-transform: uppercase; letter-spacing: .14em; font-size: .68rem !important;
  opacity: .62; }}
[data-testid="stSidebarNavLink"] {{ border-radius: 4px; transition: background .15s, padding-left .15s; }}
[data-testid="stSidebarNavLink"]:hover {{ padding-left: 1.05rem; }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ box-shadow: inset 3px 0 0 #E2C27A; }}
.side-foot {{ font-size: .8rem; line-height: 1.5; padding: .2rem 0 .5rem; color: #C9D3CB; }}
.side-foot b {{ color: #F3EEE3; font-weight: 600; }}

/* buttons lift slightly on hover */
.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] > button {{
  font-weight: 600; letter-spacing: .01em; transition: transform .12s, box-shadow .12s; }}
.stButton > button:hover, .stDownloadButton > button:hover, [data-testid="stFormSubmitButton"] > button:hover {{
  transform: translateY(-1px); box-shadow: 0 3px 0 rgba(30,58,47,.18); }}
[data-testid="stForm"] {{ background: var(--card); }}
[data-testid="stExpander"] details {{ background: var(--card); }}
[data-testid="stPageLink"] a {{ border: 1px solid var(--rule); background: var(--card); border-radius: 6px;
  padding: .6rem .85rem; transition: border-color .15s, transform .15s; }}
[data-testid="stPageLink"] a:hover {{ border-color: var(--forest); transform: translateY(-1px); }}

/* page header */
.pg-head {{ border-bottom: 1px solid var(--rule); padding-bottom: 1rem; margin-bottom: 1.3rem; }}
.eyebrow {{ font-size: .74rem; letter-spacing: .16em; text-transform: uppercase; color: var(--brass-t);
  font-weight: 600; display: flex; gap: .55rem; align-items: center; }}
.eyebrow i {{ font-style: normal; color: var(--ink2); font-variant-numeric: tabular-nums; }}
.pg-head h1 {{ margin: .3rem 0 .25rem; padding: 0; font-size: 2.4rem; line-height: 1.08; }}
.pg-head p {{ margin: 0; color: var(--ink2); max-width: 64ch; }}

/* notes: a ruled card with an icon instead of a coloured blob */
.note {{ display: flex; gap: .8rem; align-items: flex-start; background: var(--card); border: 1px solid var(--rule);
  border-left: 4px solid var(--forest); border-radius: 4px; padding: .8rem 1rem; margin: .6rem 0;
  animation: rise .25s ease-out; }}
.note .ic {{ color: var(--forest); margin-top: 2px; }}
.note b {{ display: block; margin-bottom: .1rem; }}
.note span {{ color: var(--ink2); }}
.note.bad {{ border-left-color: var(--clay); }} .note.bad .ic {{ color: var(--clay); }}
@keyframes rise {{ from {{ opacity: 0; transform: translateY(4px); }} to {{ opacity: 1; transform: none; }} }}

/* dashboard: masthead, ledger strip, panels, bars */
.mast-l h1 {{ font-size: 3.4rem; line-height: 1.02; margin: .4rem 0 .6rem; padding: 0; }}
.mast-l h1 em {{ color: var(--forest); }}
.mast-l p {{ color: var(--ink2); margin: 0 0 .2rem; font-size: 1.02rem; }}
.mast-rule {{ border-bottom: 2px solid var(--ink); margin-top: -.4rem; }}
.mast {{ display: grid; grid-template-columns: 1.55fr 1fr; gap: 2.2rem; align-items: end;
  border-bottom: 2px solid var(--ink); padding-bottom: 1.3rem; }}
.mast h1 {{ font-size: 3.4rem; line-height: 1.02; margin: .4rem 0 .6rem; padding: 0; }}
.mast h1 em {{ color: var(--forest); }}
.mast p {{ color: var(--ink2); margin: 0; font-size: 1.02rem; }}
.mast .slot {{ border-left: 1px solid var(--rule); padding-left: 1.3rem; }}
.mast .slot .big {{ font-family: Fraunces, Georgia, serif; font-size: 2rem; line-height: 1.1; margin: .3rem 0 .5rem; }}
.ledger {{ display: grid; grid-template-columns: repeat(4, 1fr); border-bottom: 1px solid var(--rule);
  margin-bottom: 1.6rem; }}
.ledger > div {{ padding: 1.15rem 1.2rem 1rem; border-right: 1px solid var(--rule); }}
.ledger > div:first-child {{ padding-left: 0; }}
.ledger > div:last-child {{ border-right: 0; }}
.ledger .n {{ font-family: Fraunces, Georgia, serif; font-size: 2.8rem; line-height: 1; font-variant-numeric: tabular-nums; }}
.ledger .l {{ text-transform: uppercase; letter-spacing: .12em; font-size: .7rem; font-weight: 600; margin-top: .5rem; }}
.ledger .s {{ color: var(--ink2); font-size: .86rem; }}
.chips {{ margin-top: .55rem; }}
.panel {{ background: var(--card); border: 1px solid var(--rule); border-radius: 6px; padding: 1.15rem 1.3rem;
  margin-bottom: 1rem; }}
.panel h3 {{ font-size: 1.2rem; margin: 0 0 .25rem; padding: 0; }}
.panel .sub {{ color: var(--ink2); font-size: .88rem; margin-bottom: .7rem; }}
.chips span {{ display: inline-block; font-family: 'JetBrains Mono', Consolas, monospace; font-size: .78rem;
  border: 1px solid var(--rule); background: var(--paper); border-radius: 3px; padding: .12rem .45rem;
  margin: 0 .3rem .35rem 0; }}
.bars .row {{ display: grid; grid-template-columns: minmax(7rem, 11rem) 1fr 5.6rem; gap: .9rem; align-items: center;
  padding: .5rem 0; border-top: 1px dashed var(--rule); font-size: .92rem; }}
.bars .row:first-child {{ border-top: 0; }}
.bars .track {{ height: 8px; background: #E4DCCB; border-radius: 1px; overflow: hidden; }}
.bars .fill {{ height: 100%; background: var(--forest); transform-origin: left; animation: grow .7s ease-out both; }}
.bars .fill.warn {{ background: var(--brass); }} .bars .fill.full {{ background: var(--clay); }}
.bars .v {{ text-align: right; font-variant-numeric: tabular-nums; color: var(--ink2); }}
.bars small {{ display: block; color: var(--ink2); font-size: .76rem; }}
@keyframes grow {{ from {{ transform: scaleX(0); }} to {{ transform: scaleX(1); }} }}
.empty {{ color: var(--ink2); font-style: italic; }}

/* sign-in */
.login-art {{ background: var(--forest); color: #F3EEE3; border-radius: 6px; padding: 2.4rem 2.3rem;
  min-height: 470px; display: flex; flex-direction: column; justify-content: space-between; }}
.login-art h1 {{ color: #F3EEE3 !important; font-size: 2.9rem; line-height: 1.04; margin: .5rem 0 .9rem; padding: 0; }}
.login-art p {{ color: #C9D3CB; margin: 0; max-width: 34ch; }}
.login-art .eyebrow {{ color: #E2C27A; }}
.login-art .fine {{ font-size: .78rem; color: #9FB3A6; letter-spacing: .08em; text-transform: uppercase; margin-top: .9rem; }}
@media (max-width: 900px) {{ .mast {{ grid-template-columns: 1fr; }} .mast .slot {{ border: 0; padding: 0; }}
  .ledger {{ grid-template-columns: repeat(2, 1fr); }} .ledger > div:first-child {{ padding-left: 1.2rem; }}
  .mast h1 {{ font-size: 2.5rem; }} .login-art {{ min-height: 0; }} }}
</style>
"""


def inject_css():
    """Add the global stylesheet to the page (call once per run)."""
    st.markdown(CSS, unsafe_allow_html=True)


def logo():
    """Wordmark at the top of the sidebar (a smaller mark when the sidebar is collapsed)."""
    st.logo(os.path.join(ASSETS, "logo.svg"), icon_image=os.path.join(ASSETS, "mark.svg"), size="large")


def header(eyebrow, title, lede="", number=""):
    """Page title block: small-caps eyebrow with the section number, serif title, one-line explanation."""
    num = f"<i>{escape(number)}</i>" if number else ""
    st.markdown(f"<div class='pg-head'><div class='eyebrow'>{num}{escape(eyebrow)}</div>"
                f"<h1>{escape(title)}</h1>{f'<p>{escape(lede)}</p>' if lede else ''}</div>",
                unsafe_allow_html=True)


def _note(kind, title, msg, hint=""):
    body = escape(str(msg)).replace("\n", "<br>")
    extra = f"<br><span>{escape(hint)}</span>" if hint else ""
    st.markdown(f"<div class='note {kind}' role='{'alert' if kind == 'bad' else 'status'}'>"
                f"<div class='ic'>{icon('check' if kind == 'good' else 'alert')}</div>"
                f"<div><b>{escape(title)}</b><span>{body}</span>{extra}</div></div>", unsafe_allow_html=True)


def ok(msg, title="Saved"):
    """Green-ruled success note."""
    _note("good", title, msg)


def err(msg, title="Not allowed", hint="Nothing was saved. Check the data and try again."):
    """Clay-ruled error note. `msg` is usually PostgreSQL's own message from a trigger or constraint."""
    _note("bad", title, msg, hint)


def ledger(items):
    """A row of big figures. items: (number, label, small text) tuples."""
    cells = "".join(f"<div><div class='n'>{escape(str(n))}</div><div class='l'>{escape(l)}</div>"
                    f"<div class='s'>{escape(s)}</div></div>" for n, l, s in items)
    st.markdown(f"<div class='ledger'>{cells}</div>", unsafe_allow_html=True)


def bar_list(rows, kind="progress"):
    """Horizontal bars as HTML. rows: (label, sub-label, value, maximum) tuples.
    kind="progress": more is better (seated, halls covered), so the bar stays green.
    kind="capacity": a limit (hall seats, duty limit); brass from 85 % so a full hall or a teacher
    at the limit stands out. Clay (red) only when a value is over its maximum."""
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
    """A plain card with a serif heading and an optional one-line description."""
    st.markdown(f"<div class='panel'><h3>{escape(title)}</h3>"
                f"{f'<div class=sub>{escape(sub)}</div>' if sub else ''}{inner_html}</div>",
                unsafe_allow_html=True)


def seat_motif():
    """A small hall plan for the sign-in panel: a front desk and rows of seats with courses mixed."""
    cols, rows, size, gap = 9, 4, 22, 8
    rects = []
    for r in range(rows):
        for c in range(cols):
            colour = COURSE_COLOURS[(c + 2 * r) % 4]
            rects.append(f"<rect x='{c * (size + gap)}' y='{r * (size + gap) + 18}' width='{size}' height='{size}' "
                         f"rx='3' fill='{colour}' opacity='{0.95 - r * 0.15:.2f}'/>")
    w, h = cols * (size + gap) - gap, rows * (size + gap) + 18
    return (f"<svg width='{w}' height='{h}' viewBox='0 0 {w} {h}' aria-hidden='true'>"
            f"<rect x='0' y='0' width='{w}' height='6' rx='2' fill='#E2C27A'/>" + "".join(rects) + "</svg>")


def login():
    """Sign-in screen. Username/password come from APP_USER / APP_PASS (default admin / admin123)."""
    user, pw = os.getenv("APP_USER", "admin"), os.getenv("APP_PASS", "admin123")
    st.write("")
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.markdown(
            "<div class='login-art'><div><div class='eyebrow'>Exam cell · DBMS project</div>"
            "<h1>Every seat<br>accounted for.</h1><p>Seat students, assign invigilators and print hall plans, "
            "while PostgreSQL refuses every clash.</p></div><div>" + seat_motif()
            + "<div class='fine'>Gati Shakti Vishwavidyalaya · B.Tech AI &amp; Data Science</div></div></div>",
            unsafe_allow_html=True)
    with right:
        st.markdown("<div class='pg-head'><div class='eyebrow'>Sign in</div><h1>Exam Seating &amp; "
                    "Invigilation Optimizer</h1><p>Use the exam-cell account to continue.</p></div>",
                    unsafe_allow_html=True)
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
        st.caption("Demo account: admin / admin123 (change with the APP_USER and APP_PASS settings).")


# ------------------------------------------------------------- printable hall plan
SEATMAP_CSS = """
body{font-family:'Instrument Sans','Segoe UI',Arial,sans-serif;background:#F3EEE3;margin:0;padding:18px;color:#1C1B17}
.sheet{background:#FBF9F4;border:1px solid #D8CFBC;max-width:1000px;margin:0 auto 26px;padding:26px 28px;
  page-break-after:always}
.top{display:flex;justify-content:space-between;align-items:flex-end;gap:20px;border-bottom:2px solid #1C1B17;
  padding-bottom:12px}
.eb{font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:#7A561C;font-weight:700}
h1{font-family:Fraunces,Georgia,serif;font-weight:600;font-size:34px;margin:4px 0 0;line-height:1}
.meta{text-align:right;font-size:13px;line-height:1.65;color:#57534A}.meta b{color:#1C1B17}
.legend{margin:14px 0 4px;font-size:12px}.legend span{display:inline-block;margin:0 8px 6px 0;padding:3px 8px;
  border:1px solid #1C1B1733;border-radius:3px;font-family:'JetBrains Mono',Consolas,monospace}
.legend em{font-style:normal;color:#57534A}
.front{margin:12px 0 10px;text-align:center;font-size:11px;letter-spacing:.3em;text-transform:uppercase;
  color:#F3EEE3;background:#1E3A2F;padding:7px;border-radius:2px}
.grid{display:grid;gap:7px}
.seat{border:1px solid #1C1B1726;border-top-width:5px;border-radius:3px;padding:5px 2px 6px;text-align:center;
  min-height:44px}
.seat small{display:block;font-size:9.5px;color:#57534A;letter-spacing:.04em}
.seat b{display:block;font-family:'JetBrains Mono',Consolas,monospace;font-size:12.5px;margin:1px 0}
.seat.empty{border-style:dashed;border-top-width:1px;background:transparent;color:#B8AE98}
.foot{display:flex;justify-content:space-between;gap:16px;margin-top:14px;padding-top:10px;
  border-top:1px solid #D8CFBC;font-size:12.5px;color:#57534A}
.ok{color:#1E3A2F;font-weight:600}.warn{color:#A94A26;font-weight:600}
@media print{body{background:#fff;padding:0}.sheet{border:0;margin:0;max-width:none}}
"""

NOTICE_CSS = """
body{font-family:'Segoe UI',Arial,sans-serif;margin:26px;color:#1C1B17}
.pb{page-break-after:always}
.eb{font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:#7A561C;font-weight:700}
h1{font-family:Georgia,serif;font-weight:600;font-size:30px;margin:4px 0 2px}
h2{font-size:15px;font-weight:400;color:#57534A;margin:0 0 12px;padding-bottom:10px;border-bottom:2px solid #1C1B17}
table{border-collapse:collapse;width:100%}
th{background:#E9E2D2;text-align:left;font-size:12px;letter-spacing:.06em;text-transform:uppercase}
th,td{border-bottom:1px solid #D8CFBC;padding:6px 10px}
td:nth-child(4){font-family:Consolas,monospace;font-weight:600}
"""
