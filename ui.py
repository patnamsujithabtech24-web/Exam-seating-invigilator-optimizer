"""Look and feel: purple theme, stat cards, alert cards, login screen."""
import hmac
import os
from html import escape

import streamlit as st

CSS = """
<style>
.stApp{background:linear-gradient(180deg,#f7f5ff 0%,#eef0ff 100%);}
[data-testid="stHeader"]{background:transparent;}
h1,h2,h3{color:#2a1a6e !important;}
h2{border-left:6px solid #6d4aff;padding-left:12px !important;}
/* sidebar */
[data-testid="stSidebar"]{background:linear-gradient(180deg,#2a1a6e 0%,#4b2fb8 100%);}
[data-testid="stSidebar"] *{color:#f4f0ff !important;}
[data-testid="stSidebar"] [role="radiogroup"]{gap:6px;}
[data-testid="stSidebar"] [role="radiogroup"] label{background:rgba(255,255,255,.08);border-radius:12px;
  padding:9px 14px;width:100%;transition:.2s;}
[data-testid="stSidebar"] [role="radiogroup"] label:hover{background:rgba(255,255,255,.20);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:#fff;}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) *{color:#4b2fb8 !important;font-weight:700;}
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child{display:none;}
.brand{text-align:center;padding:8px 0 14px;font-size:20px;line-height:1.4;}
.brand small{opacity:.8;font-size:12px;}
/* buttons, forms, tables */
.stButton>button,.stDownloadButton>button,[data-testid="stFormSubmitButton"]>button{
  background:linear-gradient(90deg,#5b3fd1,#7c5cff);color:#fff !important;border:0;border-radius:12px;
  font-weight:600;padding:.5rem 1.3rem;box-shadow:0 4px 12px rgba(91,63,209,.30);transition:.15s;}
.stButton>button:hover,.stDownloadButton>button:hover,[data-testid="stFormSubmitButton"]>button:hover{
  transform:translateY(-1px);box-shadow:0 6px 16px rgba(91,63,209,.40);}
[data-testid="stForm"]{background:#fff;border:1px solid #e1dbff;border-radius:16px;box-shadow:0 4px 14px rgba(80,60,180,.08);}
[data-testid="stDataFrame"]{border-radius:12px;overflow:hidden;box-shadow:0 4px 14px rgba(80,60,180,.10);}
.stTabs [data-baseweb="tab"]{font-weight:600;}
[data-testid="stExpander"]{background:#fff;border-radius:14px;border:1px solid #e1dbff;}
/* hero + stat cards */
.hero{display:flex;justify-content:space-between;align-items:center;background:linear-gradient(120deg,#4b2fb8,#8a6bff);
  color:#fff;border-radius:22px;padding:26px 32px;margin-bottom:18px;box-shadow:0 10px 26px rgba(75,47,184,.30);}
.hero h1{color:#fff !important;font-style:italic;margin:0;font-size:30px;}
.hero p{font-size:20px;font-weight:700;margin:8px 0 2px;} .hero span{opacity:.85;}
.hero-ico{font-size:58px;}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px;margin:14px 0;}
.stat{background:#fff;border-radius:18px;padding:18px;text-align:center;box-shadow:0 6px 18px rgba(80,60,180,.10);}
.stat .ico{width:56px;height:56px;border-radius:16px;display:grid;place-items:center;font-size:28px;margin:0 auto 8px;}
.stat b{display:block;font-size:32px;color:#2a1a6e;} .stat span{color:#6b6790;font-size:14px;}
.panel{background:#fff;border-radius:18px;padding:18px 22px;box-shadow:0 6px 18px rgba(80,60,180,.10);margin:12px 0;}
.panel h3{margin:0 0 8px;} .chip{display:inline-block;border-radius:20px;padding:4px 12px;font-size:13px;margin:4px 6px 0 0;font-weight:600;}
.chip.g{background:#dff6e7;color:#1a7a3e;} .chip.r{background:#ffe0e6;color:#b0102f;}
/* alerts */
.alert{display:flex;gap:14px;align-items:center;border-radius:16px;padding:14px 18px;margin:10px 0;border:1px solid;}
.alert .ico{font-size:30px;} .alert small{opacity:.85;}
.alert.good{background:linear-gradient(135deg,#ecfcf1,#d7f5e1);border-color:#9fdcb4;color:#14653a;}
.alert.bad{background:linear-gradient(135deg,#fff2f4,#ffdfe6);border-color:#ffb3c1;color:#b0102f;}
/* login */
.login-top{text-align:center;margin-top:30px;} .login-top .cap{font-size:54px;}
.login-top h2{border:0 !important;padding:0 !important;margin:0;}
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def _alert(kind, icon, title, msg, hint=""):
    body = escape(str(msg)).replace("\n", "<br>")
    st.markdown(f"<div class='alert {kind}'><div class='ico'>{icon}</div><div><b>{escape(title)}</b><br>"
                f"{body}{('<br><small>' + hint + '</small>') if hint else ''}</div></div>", unsafe_allow_html=True)


def ok(msg, title="Success!"):
    _alert("good", "✅", title, msg)


def err(msg, title="Validation Error!"):
    _alert("bad", "⚠️", title, msg, "Please check the data and try again.")


def hero():
    st.markdown("<div class='hero'><div><h1>Plan Smart… Exams Smooth…</h1><p>Exam Seating &amp; Invigilation "
                "Optimizer</p><span>Smarter Allocation. Fairer Exams.</span></div><div class='hero-ico'>🎓📚</div></div>",
                unsafe_allow_html=True)


def stats(items):
    """items: (icon, value, label, background colour)"""
    cards = "".join(f"<div class='stat'><div class='ico' style='background:{bg}'>{ic}</div>"
                    f"<b>{v}</b><span>{lb}</span></div>" for ic, v, lb, bg in items)
    st.markdown(f"<div class='grid'>{cards}</div>", unsafe_allow_html=True)


def login():
    user, pw = os.getenv("APP_USER", "admin"), os.getenv("APP_PASS", "admin123")
    _, mid, _ = st.columns([1, 1.3, 1])
    with mid:
        img = os.path.join(os.path.dirname(__file__), "assets", "hero.png")
        if os.path.exists(img):
            st.image(img, use_container_width=True)
        st.markdown("<div class='login-top'><div class='cap'>🎓</div><h2>Welcome Back!</h2>"
                    "<p>Login to manage your exams</p></div>", unsafe_allow_html=True)
        with st.form("login"):
            u = st.text_input("Username", placeholder="Username")
            p = st.text_input("Password", type="password", placeholder="Password")
            if st.form_submit_button("Login →", use_container_width=True):
                if hmac.compare_digest(u.encode(), user.encode()) and hmac.compare_digest(p.encode(), pw.encode()):
                    st.session_state.auth = True
                    st.rerun()
                else:
                    err("Incorrect username or password.", "Login failed")
        st.caption("Default login: admin / admin123 (change with the APP_USER and APP_PASS settings)")
