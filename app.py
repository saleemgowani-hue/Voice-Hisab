"""
SN Voice Hisab - Bolkar Rozana Hisab-Kitab
SN Softech Solutions | Smart Software Solutions for Growing Businesses
Run:  streamlit run app.py
"""
import datetime as dt
import urllib.parse

import pandas as pd
import streamlit as st

import db
import reports as rp
from ai_parser import parse_offline, parse_with_gemini

st.set_page_config(page_title="SN Voice Hisab", page_icon="🎙️", layout="wide")
db.init_db()

TYPE_LABEL = {"IN": "Aaya (IN)", "OUT": "Diya (OUT)"}
LABEL_TYPE = {v: k for k, v in TYPE_LABEL.items()}
MIME = {"wav": "audio/wav", "mp3": "audio/mp3", "m4a": "audio/mp4", "mp4": "audio/mp4", "aac": "audio/aac",
        "ogg": "audio/ogg", "opus": "audio/ogg", "webm": "audio/webm", "amr": "audio/amr", "flac": "audio/flac"}

st.markdown("""
<style>
.block-container {padding-top: 1.2rem;}
.sn-head {background: linear-gradient(90deg,#E8710A,#1A4FA0); color:#fff; padding:10px 16px; border-radius:10px; margin-bottom:10px}
.sn-head h2 {margin:0; color:#fff; font-size:1.4rem}
.sn-head small {opacity:.9}
div[data-testid="stMetricValue"] {font-size:1.35rem}
section[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {display:none}
.st-key-page {position: sticky; top: 3.2rem; z-index: 1000; background: var(--background-color, #fff);
              padding: 6px 0; border-bottom: 2px solid #E8710A;}
.st-key-page div[data-baseweb="select"] > div {background:#FFF4EA; font-weight:600;}
@media (max-width: 640px) {
  .block-container {padding-left:.6rem; padding-right:.6rem; padding-top:.6rem}
  .sn-head h2 {font-size:1.1rem}
  div[data-testid="stMetricValue"] {font-size:1.1rem}
  .stButton button, .stDownloadButton button {min-height:48px; font-size:1rem}
}
</style>""", unsafe_allow_html=True)


def R(v):
    return "₹ " + rp.fmt(v)


def show(df, height=None):
    """Numbers ko Indian format me dikhana"""
    if df is None or df.empty:
        st.info("Koi entry nahi mili.")
        return
    d = df.copy()
    for c in d.columns:
        if pd.api.types.is_float_dtype(d[c]) and c not in ("id",):
            d[c] = d[c].map(rp.fmt)
    if height:
        st.dataframe(d, width="stretch", hide_index=True, height=height)
    else:
        st.dataframe(d, width="stretch", hide_index=True)


def header(title):
    st.markdown(f"<div class='sn-head'><h2>{db.get_setting('company')}</h2>"
                f"<small>{title}</small></div>", unsafe_allow_html=True)


def downloads(name, sheets, pdf_title, pdf_sub, pdf_sections, key):
    c1, c2 = st.columns(2)
    c1.download_button("⬇️ Excel", rp.to_excel(sheets), f"{name}.xlsx", key=f"x_{key}", width="stretch")
    c2.download_button("⬇️ PDF", rp.to_pdf(db.get_setting("company"), pdf_title, pdf_sub, pdf_sections),
                       f"{name}.pdf", mime="application/pdf", key=f"p_{key}", width="stretch")


# ====================== LOGIN ======================
if not st.session_state.get("auth"):
    st.markdown("""<style>
    .block-container {max-width: 380px; padding-top: 3rem;}
    .login-head {text-align:center; background: linear-gradient(90deg,#E8710A,#1A4FA0); color:#fff;
                 padding:10px; border-radius:10px; margin-bottom:8px}
    .login-head b {font-size:1.15rem} .login-head small {display:block; opacity:.9; font-size:.75rem}
    </style>""", unsafe_allow_html=True)
    st.markdown("<div class='login-head'><b>🎙️ SN Voice Hisab</b><small>SN Softech Solutions</small></div>",
                unsafe_allow_html=True)
    with st.form("login", border=True):
        pw = st.text_input("Password", type="password", placeholder="Password daalein",
                           label_visibility="collapsed")
        if st.form_submit_button("Login", type="primary", width="stretch"):
            if db.check_password(pw):
                st.session_state.auth = True
                st.rerun()
            else:
                st.error("Galat password")
    st.caption("Pehli baar password: 1234")
    st.stop()

# ====================== MENU (mobile friendly - upar) ======================
PAGES = ["🏠 Dashboard", "🎙️ Bolkar Entry", "✍️ Manual Entry", "📋 Sab Entries", "📊 Reports",
         "👤 Party Ledger", "🧾 Kharcha Ledger", "💰 Cash / Bank Book", "⚙️ Settings"]
if "page" not in st.session_state:
    st.session_state.page = PAGES[0]


def go(p):
    st.session_state.page = p


page = st.selectbox("📱 Menu", PAGES, key="page", label_visibility="collapsed")

today = dt.date.today()


# ====================== DASHBOARD ======================
if page == "🏠 Dashboard":
    header("Aaj ka hisab — " + today.strftime("%d %b %Y, %A"))
    q1, q2 = st.columns(2)
    q1.button("🎙️ Bolkar Entry", type="primary", width="stretch", on_click=go, args=("🎙️ Bolkar Entry",))
    q2.button("📊 Reports / PDF", width="stretch", on_click=go, args=("📊 Reports",))
    q3, q4 = st.columns(2)
    q3.button("👤 Party Ledger", width="stretch", on_click=go, args=("👤 Party Ledger",))
    q4.button("🧾 Kharcha", width="stretch", on_click=go, args=("🧾 Kharcha Ledger",))
    s = rp.period_summary(today, today)
    c1, c2, c3 = st.columns(3)
    c1.metric("Aaj Aaya ⬇️", R(s["total_in"]))
    c2.metric("Aaj Diya ⬆️", R(s["total_out"]))
    c3.metric("Aaj ka Net", R(s["total_in"] - s["total_out"]))

    st.subheader("Abhi ka Balance (mode-wise)")
    bal = rp.mode_balances_before(today + dt.timedelta(days=1))
    used = [m for m in db.MODES if abs(bal.get(m, 0)) > 0.004] or ["Cash", "UPI", "Bank Transfer"]
    cols = st.columns(min(len(used), 4))
    for i, m in enumerate(used):
        cols[i % len(cols)].metric(m, R(bal[m]))
    st.caption(f"Kul balance: **{R(sum(bal.values()))}**")

    st.subheader("Pichhle 30 din")
    p30 = rp.period_summary(today - dt.timedelta(days=29), today)
    if not p30["daywise"].empty:
        ch = p30["daywise"].set_index("Date")[["Aaya (IN)", "Diya (OUT)"]]
        st.bar_chart(ch, color=["#2E9E4F", "#D9472B"])
    else:
        st.info("Abhi koi entry nahi. '🎙️ Bolkar Entry' se shuru karein.")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Aaj ki entries")
        e = s["entries"]
        if not e.empty:
            e = e.assign(Type=e.etype.map(TYPE_LABEL))[["Type", "party", "head", "amount", "mode"]]
            e.columns = ["Type", "Party", "Head", "Amount", "Mode"]
        show(e)
    with c2:
        st.subheader("Lena / Dena (Top)")
        pb = rp.all_party_balances(today)
        if not pb.empty:
            pb = pb[pb.Status != "Nil"].copy()
            pb["Abs"] = pb.Balance.abs()
            pb = pb.sort_values("Abs", ascending=False).head(10)
            pb["Balance"] = pb["Abs"]
            show(pb[["Party", "Status", "Balance"]])
        else:
            st.info("Koi party nahi.")

    st.download_button("📄 Aaj ki report PDF", rp.to_pdf(
        db.get_setting("company"), f"Daily Report — {today:%d-%m-%Y}",
        f"Aaya Rs. {rp.fmt(s['total_in'])} | Diya Rs. {rp.fmt(s['total_out'])}",
        [("Mode-wise Summary", s["modes"]), ("Kharcha Head-wise", s["heads_out"]),
         ("Aamdani Head-wise", s["heads_in"]), ("Entries", e)]),
        f"Daily_{today}.pdf", mime="application/pdf", width="stretch")


# ====================== VOICE ENTRY ======================
elif page == "🎙️ Bolkar Entry":
    header("🎙️ Bolkar entry — Hindi / English / Hinglish")
    st.markdown("**Udaharan:** _\"Ramesh se 5000 UPI me aaye, Suresh ko 2000 cash diye, petrol me 500 diye "
                "aur dukaan ka kiraya 8000 bank transfer kiya\"_ — ek saath kai entries bol sakte hain.")

    tab1, tab2, tab3 = st.tabs(["🎤 Mic se bolein", "📁 Voice file", "⌨️ Likhkar"])
    audio_bytes, mime, text = None, None, None
    with tab1:
        rec = st.audio_input("Mic dabaiye aur boliye") if hasattr(st, "audio_input") else None
        if rec is not None:
            audio_bytes, mime = rec.getvalue(), "audio/wav"
    with tab2:
        up = st.file_uploader("WhatsApp voice note / audio file", type=list(MIME.keys()))
        if up is not None:
            audio_bytes, mime = up.getvalue(), MIME.get(up.name.rsplit(".", 1)[-1].lower(), "audio/mpeg")
            st.audio(audio_bytes)
    with tab3:
        text = st.text_area("Yahan likhiye (Hinglish chalega)", placeholder="Ramesh se 5000 upi aaye, chai 120 cash")

    key = db.gemini_key()
    if st.button("🤖 Samjho aur entry banao", type="primary", width="stretch"):
        parties = db.party_names()
        eh, ih = db.head_names("EXPENSE"), db.head_names("INCOME")
        try:
            if key:
                with st.spinner("AI sun raha hai..."):
                    transcript, entries, used_model = parse_with_gemini(
                        key, db.get_setting("gemini_model"), parties, eh, ih,
                        audio_bytes=audio_bytes, mime_type=mime, text=(text or None))
                st.session_state.transcript = transcript
            elif text:
                entries = parse_offline(text, parties, eh, ih)
                st.session_state.transcript = text + "  (offline parser — Settings me Gemini key daalein behtar result ke liye)"
            else:
                entries = []
                st.error("Voice samajhne ke liye Settings me Gemini API key daalein. Tab tak 'Likhkar' tab use karein.")
            if (audio_bytes or text) and not entries and (key or text):
                st.warning("Koi paise ki entry samajh nahi aayi. Dobara saaf bolkar try karein.")
            st.session_state.batch = st.session_state.get("batch", 0) + 1
            st.session_state.pending = [dict(e, uid=i) for i, e in enumerate(entries)] if entries else None
        except Exception as ex:
            st.error(f"Error: {ex}")

    pend = st.session_state.get("pending")
    if pend:
        b = st.session_state.get("batch", 0)
        if st.session_state.get("transcript"):
            st.info(f"🗣️ **Suna gaya:** {st.session_state.transcript}")
        st.subheader(f"✅ {len(pend)} entry mili — check karein, galti ho to sudharein")
        all_parties = db.party_names()
        tot_in = tot_out = 0.0
        remove = None
        for e in pend:
            k = f"{b}_{e['uid']}"
            with st.container(border=True):
                t_now = st.session_state.get(f"ty_{k}", TYPE_LABEL[e["type"]])
                a_now = st.session_state.get(f"am_{k}", float(e["amount"]))
                p_now = st.session_state.get(f"pa_{k}", e["party"]) or ""
                st.markdown(f"**{'🟢' if t_now.startswith('Aaya') else '🔴'} {t_now} — {R(a_now)}**"
                            + (f" &nbsp;·&nbsp; {p_now}" if p_now else ""))
                c1, c2 = st.columns(2)
                typ = c1.radio("Aaya ya Diya", list(TYPE_LABEL.values()), horizontal=True, key=f"ty_{k}",
                               index=0 if e["type"] == "IN" else 1)
                c2.number_input("Amount ₹", min_value=0.0, step=100.0, value=float(e["amount"]), key=f"am_{k}")
                c1, c2 = st.columns(2)
                popts = [""] + sorted(set(all_parties) | ({e["party"]} if e["party"] else set()), key=str.lower)
                c1.selectbox("Party (kis se / kisko)", popts, index=popts.index(e["party"]) if e["party"] in popts else 0,
                             key=f"pa_{k}", accept_new_options=True,
                             help="List se chunein ya naya naam type karein")
                c2.date_input("Date", value=e["date"], format="DD-MM-YYYY", key=f"dt_{k}")
                c1, c2 = st.columns(2)
                hopts = db.head_names("INCOME" if typ.startswith("Aaya") else "EXPENSE")
                if e["head"] and e["head"] not in hopts:
                    hopts = [e["head"]] + hopts
                cur_h = st.session_state.get(f"hd_{k}")
                if cur_h and cur_h not in hopts:
                    hopts = [cur_h] + hopts
                c1.selectbox("Head / Kharcha", hopts, index=hopts.index(cur_h or e["head"]) if (cur_h or e["head"]) in hopts else 0,
                             key=f"hd_{k}", accept_new_options=True)
                c2.selectbox("Mode of payment", db.MODES,
                             index=db.MODES.index(e["mode"]) if e["mode"] in db.MODES else 0, key=f"md_{k}")
                c1, c2 = st.columns(2)
                c1.text_input("UTR / Cheque no.", value=e.get("reference", ""), key=f"rf_{k}")
                c2.text_input("Note", value=e.get("note", ""), key=f"nt_{k}")
                if st.button("🗑️ Ye entry hatao", key=f"del_{k}"):
                    remove = e["uid"]
            if typ.startswith("Aaya"):
                tot_in += float(st.session_state.get(f"am_{k}") or 0)
            else:
                tot_out += float(st.session_state.get(f"am_{k}") or 0)
        if remove is not None:
            st.session_state.pending = [x for x in pend if x["uid"] != remove]
            st.rerun()
        if st.button("➕ Ek aur entry jodein", width="stretch"):
            nxt = max(st.session_state.get("next_uid", 0), max(x["uid"] for x in pend) + 1, 1000)
            st.session_state.next_uid = nxt + 1
            pend.append({"type": "OUT", "party": "", "head": "Misc Kharcha", "amount": 0.0, "mode": "Cash",
                         "date": today, "reference": "", "note": "", "uid": nxt})
            st.rerun()
        st.markdown(f"**Kul Aaya: {R(tot_in)}  |  Kul Diya: {R(tot_out)}**")
        c1, c2 = st.columns(2)
        if c1.button("💾 Sab Save karein", type="primary", width="stretch"):
            n = 0
            for e in pend:
                k = f"{b}_{e['uid']}"
                amt = float(st.session_state.get(f"am_{k}") or 0)
                if amt <= 0:
                    continue
                db.add_entry(st.session_state.get(f"dt_{k}") or today, LABEL_TYPE[st.session_state[f"ty_{k}"]], amt,
                             st.session_state.get(f"md_{k}") or "Cash",
                             party=(st.session_state.get(f"pa_{k}") or "").strip(),
                             head=(st.session_state.get(f"hd_{k}") or "").strip(),
                             reference=st.session_state.get(f"rf_{k}") or "", note=st.session_state.get(f"nt_{k}") or "",
                             source="voice", etime=dt.datetime.now().strftime("%H:%M"))
                n += 1
            st.session_state.pending = None
            st.session_state.transcript = ""
            st.session_state.saved_msg = f"{n} entry save ho gayi ✅"
            st.rerun()
        if c2.button("✖️ Cancel", width="stretch"):
            st.session_state.pending = None
            st.rerun()

    if st.session_state.get("saved_msg"):
        st.success(st.session_state.pop("saved_msg"))
    st.divider()
    n1, n2, n3 = st.columns(3)
    n1.button("🏠 Home", width="stretch", on_click=go, args=("🏠 Dashboard",))
    n2.button("📋 Entries", width="stretch", on_click=go, args=("📋 Sab Entries",))
    n3.button("📊 Reports", width="stretch", on_click=go, args=("📊 Reports",))


# ====================== MANUAL ENTRY ======================
elif page == "✍️ Manual Entry":
    header("✍️ Haath se entry")
    etype = st.radio("Kya hua?", ["Aaya (IN)", "Diya (OUT)"], horizontal=True)
    t = LABEL_TYPE[etype]
    with st.form("manual", clear_on_submit=True):
        c1, c2 = st.columns(2)
        d = c1.date_input("Date", today, format="DD-MM-YYYY")
        amt = c2.number_input("Amount ₹", min_value=0.0, step=100.0)
        c1, c2 = st.columns(2)
        plist = ["— koi nahi —", "+ Nayi party"] + db.party_names()
        psel = c1.selectbox("Party (kis se / kisko)", plist)
        pnew = c1.text_input("Nayi party ka naam (agar '+ Nayi party' chuna)")
        mode = c2.selectbox("Mode of payment", db.MODES)
        c1, c2 = st.columns(2)
        hlist = db.head_names("INCOME" if t == "IN" else "EXPENSE")
        head = c1.selectbox("Head / Kharcha type", hlist + ["+ Naya head"])
        hnew = c1.text_input("Naya head (agar '+ Naya head' chuna)")
        ref = c2.text_input("UTR / Cheque no. (optional)")
        note = st.text_input("Note")
        if st.form_submit_button("💾 Save", type="primary", width="stretch"):
            party = pnew.strip() if psel == "+ Nayi party" else ("" if psel.startswith("—") else psel)
            hd = hnew.strip() if head == "+ Naya head" else head
            if amt <= 0:
                st.error("Amount daalein")
            else:
                db.add_entry(d, t, amt, mode, party, hd, ref, note, "manual", dt.datetime.now().strftime("%H:%M"))
                st.success(f"Save ho gaya: {etype} {R(amt)} {('— ' + party) if party else ''} ({mode})")


# ====================== ALL ENTRIES ======================
elif page == "📋 Sab Entries":
    header("📋 Sab entries — dekhein, badlein, delete karein")
    c1, c2, c3, c4 = st.columns(4)
    s = c1.date_input("Se", today.replace(day=1), format="DD-MM-YYYY")
    e = c2.date_input("Tak", today, format="DD-MM-YYYY")
    ty = c3.selectbox("Type", ["Sab", "Aaya (IN)", "Diya (OUT)"])
    md = c4.selectbox("Mode", ["Sab"] + db.MODES)
    srch = st.text_input("🔍 Search (party / head / note)")
    df = rp.entries_df(s, e, etype=LABEL_TYPE.get(ty), mode=None if md == "Sab" else md, search=srch or None)
    if df.empty:
        st.info("Koi entry nahi.")
    else:
        st.caption(f"{len(df)} entries | Aaya {R(df[df.etype == 'IN'].amount.sum())} | "
                   f"Diya {R(df[df.etype == 'OUT'].amount.sum())}")
        if st.session_state.get("ent_msg"):
            st.success(st.session_state.pop("ent_msg"))
        view_mode = st.radio("Dikhane ka tarika", ["📱 List", "📊 Table"], horizontal=True,
                             label_visibility="collapsed")

        if view_mode == "📱 List":
            sel_mode = st.toggle("☑️ Ek saath kai entries delete karni hain")
            lst = df.sort_values(["edate", "id"], ascending=False)
            limit = st.session_state.get("ent_limit", 30)
            chosen = []
            for _, r in lst.head(limit).iterrows():
                eid = int(r["id"])
                with st.container(border=True):
                    dot = "🟢" if r["etype"] == "IN" else "🔴"
                    word = "Aaya" if r["etype"] == "IN" else "Diya"
                    line1 = f"{dot} **{word} {R(r['amount'])}**" + (f" · {r['party']}" if r["party"] else "")
                    line2 = " · ".join(x for x in [f"{r['edate']:%d-%m-%Y}", r["head"], r["mode"], r["reference"]] if x)
                    if sel_mode:
                        if st.checkbox(f"{line1}", key=f"chk_{eid}"):
                            chosen.append(eid)
                    else:
                        st.markdown(line1)
                    st.caption(line2 + (f"  \n📝 {r['note']}" if r["note"] else ""))

                    if not sel_mode:
                        if st.session_state.get("confirm_del") == eid:
                            st.warning("Ye entry pakka delete karni hai? Wapas nahi aayegi.")
                            c1, c2 = st.columns(2)
                            if c1.button("✅ Haan, delete", key=f"yes_{eid}", type="primary", width="stretch"):
                                db.delete_entry(eid)
                                st.session_state.confirm_del = None
                                st.session_state.ent_msg = f"Entry delete ho gayi: {word} {R(r['amount'])}"
                                st.rerun()
                            if c2.button("✖️ Nahi", key=f"no_{eid}", width="stretch"):
                                st.session_state.confirm_del = None
                                st.rerun()
                        elif st.session_state.get("edit_id") == eid:
                            with st.form(f"edit_{eid}"):
                                c1, c2 = st.columns(2)
                                n_ty = c1.radio("Aaya ya Diya", list(TYPE_LABEL.values()), horizontal=True,
                                                index=0 if r["etype"] == "IN" else 1)
                                n_am = c2.number_input("Amount ₹", min_value=0.0, step=100.0, value=float(r["amount"]))
                                c1, c2 = st.columns(2)
                                pl = [""] + db.party_names()
                                n_pa = c1.selectbox("Party", pl, index=pl.index(r["party"]) if r["party"] in pl else 0,
                                                    accept_new_options=True)
                                n_dt = c2.date_input("Date", value=r["edate"], format="DD-MM-YYYY")
                                c1, c2 = st.columns(2)
                                hl = db.head_names()
                                if r["head"] and r["head"] not in hl:
                                    hl = [r["head"]] + hl
                                n_hd = c1.selectbox("Head", hl, index=hl.index(r["head"]) if r["head"] in hl else 0,
                                                    accept_new_options=True)
                                n_md = c2.selectbox("Mode", db.MODES,
                                                    index=db.MODES.index(r["mode"]) if r["mode"] in db.MODES else 0)
                                c1, c2 = st.columns(2)
                                n_rf = c1.text_input("UTR / Cheque no.", value=r["reference"])
                                n_nt = c2.text_input("Note", value=r["note"])
                                c1, c2 = st.columns(2)
                                ok = c1.form_submit_button("💾 Save", type="primary", width="stretch")
                                cancel = c2.form_submit_button("✖️ Cancel", width="stretch")
                            if ok:
                                db.update_entry(eid, etype=LABEL_TYPE[n_ty], edate=n_dt, party=(n_pa or "").strip(),
                                                head=(n_hd or "").strip(), amount=float(n_am), mode=n_md,
                                                reference=n_rf or "", note=n_nt or "")
                                st.session_state.edit_id = None
                                st.session_state.ent_msg = "Entry badal di gayi ✅"
                                st.rerun()
                            if cancel:
                                st.session_state.edit_id = None
                                st.rerun()
                        else:
                            c1, c2 = st.columns(2)
                            if c1.button("✏️ Edit", key=f"ed_{eid}", width="stretch"):
                                st.session_state.edit_id = eid
                                st.session_state.confirm_del = None
                                st.rerun()
                            if c2.button("🗑️ Delete", key=f"dl_{eid}", width="stretch"):
                                st.session_state.confirm_del = eid
                                st.session_state.edit_id = None
                                st.rerun()
            if len(lst) > limit:
                if st.button(f"⬇️ Aur dikhao ({len(lst) - limit} baaki)", width="stretch"):
                    st.session_state.ent_limit = limit + 30
                    st.rerun()
            if sel_mode:
                if chosen:
                    st.warning(f"{len(chosen)} entries chuni gayi hain.")
                    if st.button(f"🗑️ {len(chosen)} entries delete karein", type="primary", width="stretch"):
                        for eid in chosen:
                            db.delete_entry(eid)
                        st.session_state.ent_msg = f"{len(chosen)} entries delete ho gayi"
                        st.rerun()
                else:
                    st.caption("Delete karne wali entries par tick karein.")
        else:
            view = pd.DataFrame({
                "id": df.id, "Delete": False, "Type": df.etype.map(TYPE_LABEL), "Date": df.edate, "Party": df.party,
                "Head": df["head"], "Amount": df.amount, "Mode": df["mode"], "Ref": df.reference, "Note": df.note,
                "Source": df.source})
            ed = st.data_editor(view, hide_index=True, width="stretch", key="all_ed",
                                disabled=["id", "Source"],
                                column_config={
                                    "Delete": st.column_config.CheckboxColumn("🗑️"),
                                    "Type": st.column_config.SelectboxColumn(options=list(TYPE_LABEL.values())),
                                    "Date": st.column_config.DateColumn(format="DD-MM-YYYY"),
                                    "Head": st.column_config.SelectboxColumn(options=db.head_names()),
                                    "Mode": st.column_config.SelectboxColumn(options=db.MODES),
                                    "Amount": st.column_config.NumberColumn(format="%.2f", min_value=0.0)})
            if st.button("💾 Badlav save karein", type="primary"):
                orig = view.set_index("id")
                ch = dl = 0
                for _, r in ed.iterrows():
                    if r["Delete"] == True:  # noqa: E712
                        db.delete_entry(r["id"]); dl += 1; continue
                    o = orig.loc[r["id"]]
                    fields = ["Type", "Date", "Party", "Head", "Amount", "Mode", "Ref", "Note"]
                    if any(str(o[f]) != str(r[f]) for f in fields):
                        db.update_entry(int(r["id"]), etype=LABEL_TYPE[r["Type"]], edate=r["Date"], party=r["Party"] or "",
                                        head=r["Head"] or "", amount=float(r["Amount"]), mode=r["Mode"],
                                        reference=r["Ref"] or "", note=r["Note"] or "")
                        ch += 1
                st.session_state.ent_msg = f"{ch} badli, {dl} delete hui"
                st.rerun()
        exp = df.assign(Type=df.etype.map(TYPE_LABEL))[["edate", "Type", "party", "head", "amount", "mode", "reference", "note"]]
        exp.columns = ["Date", "Type", "Party", "Head", "Amount", "Mode", "Ref", "Note"]
        downloads(f"Entries_{s}_{e}", {"Entries": exp}, "Entries List", f"{s:%d-%m-%Y} se {e:%d-%m-%Y}",
                  [("Entries", exp)], "ent")


# ====================== REPORTS ======================
elif page == "📊 Reports":
    header("📊 Reports — Daily / Weekly / Monthly")
    kind = st.radio("Report", ["Daily", "Weekly", "Monthly", "Custom"], horizontal=True)
    if kind == "Daily":
        d = st.date_input("Date", today, format="DD-MM-YYYY"); s = e = d
        title = f"Daily Report — {d:%d-%m-%Y (%A)}"
    elif kind == "Weekly":
        d = st.date_input("Hafte ka koi bhi din", today, format="DD-MM-YYYY")
        s = d - dt.timedelta(days=d.weekday()); e = s + dt.timedelta(days=6)
        title = f"Weekly Report — {s:%d-%m-%Y} se {e:%d-%m-%Y}"
    elif kind == "Monthly":
        c1, c2 = st.columns(2)
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        mo = c1.selectbox("Mahina", range(1, 13), index=today.month - 1, format_func=lambda m: months[m - 1])
        yr = c2.number_input("Saal", 2020, 2100, today.year)
        s = dt.date(int(yr), mo, 1)
        e = (s.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
        title = f"Monthly Report — {months[mo - 1]} {yr}"
    else:
        c1, c2 = st.columns(2)
        s = c1.date_input("Se", today.replace(day=1), format="DD-MM-YYYY")
        e = c2.date_input("Tak", today, format="DD-MM-YYYY")
        title = f"Report — {s:%d-%m-%Y} se {e:%d-%m-%Y}"

    r = rp.period_summary(s, e)
    st.markdown(f"#### {title}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Kul Aaya", R(r["total_in"])); c2.metric("Kul Diya", R(r["total_out"]))
    c3.metric("Net (Bachat)", R(r["total_in"] - r["total_out"]))

    st.markdown("**Mode-wise summary (Cash / UPI / Bank...)**")
    show(r["modes"])
    if kind != "Daily" and not r["daywise"].empty:
        st.markdown("**Din-wise**")
        st.bar_chart(r["daywise"].set_index("Date")[["Aaya (IN)", "Diya (OUT)"]], color=["#2E9E4F", "#D9472B"])
        show(r["daywise"])
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Kharcha head-wise**"); show(r["heads_out"])
    with c2:
        st.markdown("**Aamdani head-wise**"); show(r["heads_in"])
    st.markdown("**Party-wise (is period me)**"); show(r["parties"])

    ent = r["entries"]
    if not ent.empty:
        ent = ent.assign(Type=ent.etype.map(TYPE_LABEL))[["edate", "Type", "party", "head", "amount", "mode", "note"]]
        ent.columns = ["Date", "Type", "Party", "Head", "Amount", "Mode", "Note"]
    with st.expander("Sabhi entries dekhein"):
        show(ent)
    sub = f"Kul Aaya: Rs. {rp.fmt(r['total_in'])} | Kul Diya: Rs. {rp.fmt(r['total_out'])} | Net: Rs. {rp.fmt(r['total_in'] - r['total_out'])}"
    sections = [("Mode-wise Summary", r["modes"])]
    if kind != "Daily":
        sections.append(("Din-wise", r["daywise"]))
    sections += [("Kharcha Head-wise", r["heads_out"]), ("Aamdani Head-wise", r["heads_in"]),
                 ("Party-wise", r["parties"]), ("Entries", ent)]
    downloads(f"{kind}_Report_{s}_{e}",
              {"Summary": r["modes"], "Daywise": r["daywise"], "Kharcha": r["heads_out"], "Aamdani": r["heads_in"],
               "Party": r["parties"], "Entries": ent}, title, sub, sections, "rep")


# ====================== PARTY LEDGER ======================
elif page == "👤 Party Ledger":
    header("👤 Party Ledger — kisse kitna lena / kisko kitna dena")
    tab1, tab2 = st.tabs(["Ek party ka khata", "Sab parties ka balance"])
    with tab1:
        names = db.party_names()
        if not names:
            st.info("Abhi koi party nahi.")
        else:
            party = st.selectbox("Party", names)
            c1, c2 = st.columns(2)
            s = c1.date_input("Se", dt.date(today.year, 1, 1) if today.month > 3 else dt.date(today.year - 1, 4, 1),
                              format="DD-MM-YYYY", key="pl_s")
            e = c2.date_input("Tak", today, format="DD-MM-YYYY", key="pl_e")
            led, op, cl = rp.party_ledger(party, s, e)
            c1, c2, c3 = st.columns(3)
            c1.metric("Kul Diya (Dr)", R(led["Diya (Dr)"].sum()))
            c2.metric("Kul Aaya (Cr)", R(led["Aaya (Cr)"].sum()))
            c3.metric("Closing", R(abs(cl)), "Lena" if cl > 0 else ("Dena" if cl < 0 else "Nil"),
                      delta_color="normal" if cl >= 0 else "inverse")
            st.success(f"**{party}:** {rp.bal_label(cl)}")
            show(led)
            st.caption("Balance + = party se LENA hai, − = party ko DENA hai. (Diya = Dr, Aaya = Cr)")
            downloads(f"Ledger_{party}_{s}_{e}", {"Ledger": led}, f"Party Ledger — {party}",
                      f"{s:%d-%m-%Y} se {e:%d-%m-%Y} | Closing: {rp.bal_label(cl)}", [("Ledger", led)], "pl")
            phone = next((p["phone"] for p in db.list_parties() if p["name"] == party), "")
            msg = (f"Namaste {party} ji,\n{db.get_setting('company')} ke hisab se {e:%d-%m-%Y} tak:\n"
                   f"Kul diya: Rs. {rp.fmt(led['Diya (Dr)'].sum())}\nKul aaya: Rs. {rp.fmt(led['Aaya (Cr)'].sum())}\n"
                   f"Balance: {rp.bal_label(cl)}\nDhanyavaad")
            digits = "".join(ch for ch in (phone or "") if ch.isdigit())
            if len(digits) == 10:
                digits = "91" + digits
            st.link_button("📲 WhatsApp pe balance bhejein",
                           f"https://wa.me/{digits}?text={urllib.parse.quote(msg)}", width="stretch")
    with tab2:
        asof = st.date_input("Kis date tak", today, format="DD-MM-YYYY", key="pb_d")
        pb = rp.all_party_balances(asof)
        if pb.empty:
            st.info("Koi party nahi.")
        else:
            c1, c2 = st.columns(2)
            c1.metric("Kul LENA hai", R(pb[pb.Balance > 0].Balance.sum()))
            c2.metric("Kul DENA hai", R(-pb[pb.Balance < 0].Balance.sum()))
            pb = pb.sort_values("Balance", ascending=False)
            show(pb)
            downloads(f"Party_Balances_{asof}", {"Balances": pb}, "Sab Parties ka Balance",
                      f"{asof:%d-%m-%Y} tak (+ Lena, - Dena)", [("Balances", pb)], "pb")


# ====================== EXPENSE LEDGER ======================
elif page == "🧾 Kharcha Ledger":
    header("🧾 Kharcha (Expense) Ledger")
    c1, c2, c3 = st.columns(3)
    s = c1.date_input("Se", today.replace(day=1), format="DD-MM-YYYY")
    e = c2.date_input("Tak", today, format="DD-MM-YYYY")
    hd = c3.selectbox("Head", ["Sab heads"] + db.head_names("EXPENSE"))
    led = rp.expense_ledger(s, e, None if hd == "Sab heads" else hd)
    if led.empty:
        st.info("Is period me koi kharcha nahi.")
    else:
        st.metric("Kul Kharcha", R(led.Amount.sum()))
        summ = led.groupby("Kharcha Head")["Amount"].agg(["count", "sum"]).sort_values("sum", ascending=False).reset_index()
        summ.columns = ["Kharcha Head", "Entries", "Amount"]
        if hd == "Sab heads":
            st.bar_chart(summ.set_index("Kharcha Head")["Amount"], color="#D9472B")
            show(summ)
        st.markdown("**Detail**")
        show(led)
        tot = pd.concat([summ, pd.DataFrame([{"Kharcha Head": "TOTAL", "Entries": int(summ.Entries.sum()),
                                              "Amount": summ.Amount.sum()}])], ignore_index=True)
        downloads(f"Kharcha_{s}_{e}", {"Summary": tot, "Detail": led}, f"Kharcha Ledger — {hd}",
                  f"{s:%d-%m-%Y} se {e:%d-%m-%Y} | Kul: Rs. {rp.fmt(led.Amount.sum())}",
                  [("Head-wise", tot), ("Detail", led)], "ex")


# ====================== CASH / BANK BOOK ======================
elif page == "💰 Cash / Bank Book":
    header("💰 Cash Book / UPI / Bank Book")
    c1, c2, c3 = st.columns(3)
    mode = c1.selectbox("Mode", db.MODES)
    s = c2.date_input("Se", today.replace(day=1), format="DD-MM-YYYY")
    e = c3.date_input("Tak", today, format="DD-MM-YYYY")
    book, op, cl = rp.mode_book(mode, s, e)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Opening", R(op)); c2.metric("Aaya", R(book["Aaya (IN)"].sum()))
    c3.metric("Diya", R(book["Diya (OUT)"].sum())); c4.metric("Closing", R(cl))
    show(book)
    downloads(f"{mode}_Book_{s}_{e}", {"Book": book}, f"{mode} Book",
              f"{s:%d-%m-%Y} se {e:%d-%m-%Y} | Opening Rs. {rp.fmt(op)} | Closing Rs. {rp.fmt(cl)}",
              [(f"{mode} Book", book)], "mb")


# ====================== SETTINGS ======================
elif page == "⚙️ Settings":
    header("⚙️ Settings")
    t0, t1, t2, t3, t4, t5 = st.tabs(["🔑 Gemini & Supabase", "Business", "Opening Balance", "Parties", "Heads",
                                      "Password & Backup"])
    with t0:
        st.markdown(f"**Abhi data yahan save ho raha hai:** {db.BACKEND} · tables: `{db.PREFIX}_...`")
        cfg = db.load_local_config()
        # ---- Gemini
        st.markdown("##### 🤖 Gemini API Key")
        if db.secret_source("GEMINI_API_KEY") == "secrets":
            st.success("Gemini key Streamlit Secrets se lagi hui hai ✅")
        with st.form("gem"):
            gk = st.text_input("Gemini API Key", cfg.get("GEMINI_API_KEY") or db.get_setting("gemini_key"),
                               type="password", placeholder="AIza...",
                               help="aistudio.google.com → Get API key → Create API key")
            if st.form_submit_button("💾 Gemini key save", type="primary", width="stretch"):
                db.save_local_config(GEMINI_API_KEY=gk)
                db.set_setting("gemini_key", gk.strip())
                st.success("Gemini key save ho gayi ✅")
        st.caption("Key kahan se: aistudio.google.com → Get API key → Create API key → copy")
        st.divider()
        # ---- Supabase
        st.markdown("##### 🗄️ Supabase (online data)")
        if "secrets" in (db.secret_source("SUPABASE_URL"), db.secret_source("DATABASE_URL")):
            st.success("Supabase Streamlit Secrets se laga hua hai ✅ (yahan badalne ki zarurat nahi)")
        else:
            st.info("Laptop par khali chhod sakte hain — data hisab.db me rahega. Mobile/online ke liye "
                    "Streamlit Cloud ke **Secrets** me SUPABASE_URL aur SUPABASE_KEY daalein.")
            with st.form("supa"):
                su = st.text_input("SUPABASE_URL", cfg.get("SUPABASE_URL", ""),
                                   placeholder="https://xxxx.supabase.co")
                sk = st.text_input("SUPABASE_KEY (secret key)", cfg.get("SUPABASE_KEY", ""), type="password",
                                   placeholder="sb_secret_...")
                c1, c2, c3 = st.columns(3)
                b_test = c1.form_submit_button("🔌 Test", width="stretch")
                b_save = c2.form_submit_button("💾 Save & Connect", type="primary", width="stretch")
                b_off = c3.form_submit_button("💻 Laptop (SQLite)", width="stretch")
            if b_test or b_save:
                ok, msg = db.test_rest(su, sk) if (su.strip() and sk.strip()) else (False, "URL aur KEY dono daalein")
                (st.success if ok else st.error)(msg)
                if ok and b_save:
                    db.save_local_config(SUPABASE_URL=su, SUPABASE_KEY=sk, DATABASE_URL="")
                    db.configure(); db.init_db()
                    st.session_state.auth = False
                    st.rerun()
            if b_off:
                db.save_local_config(SUPABASE_URL="", SUPABASE_KEY="", DATABASE_URL="")
                db.configure(); db.init_db()
                st.session_state.auth = False
                st.rerun()
        with st.expander("Supabase URL aur KEY kahan milegi?"):
            st.markdown("1. supabase.com → apna project kholein\n"
                        "2. **Project Settings → API Keys** → **Secret key** (sb_secret_...) copy karein\n"
                        "3. **Project Settings → Data API** → Project URL copy karein\n"
                        "4. SQL Editor me hisab tables wala SQL ek baar chalana zaroori hai")

    with t1:
        with st.form("biz"):
            co = st.text_input("Business / Company ka naam", db.get_setting("company"))
            model = st.text_input("Gemini model", db.get_setting("gemini_model"),
                                  help="Default gemini-3.5-flash. Model na chale to app khud dusra model try karega.")
            if st.form_submit_button("Save", type="primary"):
                db.set_setting("company", co)
                db.set_setting("gemini_model", model.strip() or "gemini-3.5-flash")
                st.success("Save ho gaya")
    with t2:
        st.caption("Software shuru karte waqt haath me cash, bank aur UPI me kitna tha — ek baar daal dein.")
        ob = db.get_opening_balances()
        with st.form("ob"):
            vals = {m: st.number_input(m, value=float(ob.get(m, 0)), step=100.0) for m in db.MODES}
            if st.form_submit_button("Save", type="primary"):
                for m, v in vals.items():
                    db.set_opening_balance(m, v)
                st.success("Opening balance save")
    with t3:
        st.caption("Opening: + = party se lena hai, − = party ko dena hai (software shuru karne se pehle ka)")
        pdf_ = pd.DataFrame(db.list_parties(), columns=["name", "phone", "opening", "notes"])
        pdf_["Delete"] = False
        ed = st.data_editor(pdf_, num_rows="dynamic", hide_index=True, width="stretch", key="party_ed",
                            column_config={"name": "Party naam", "phone": "Mobile", "opening": st.column_config.NumberColumn(
                                "Opening ₹", format="%.2f"), "notes": "Note", "Delete": st.column_config.CheckboxColumn("🗑️")})
        if st.button("Parties save karein", type="primary"):
            for _, r in ed.iterrows():
                nm = str(r["name"] or "").strip()
                if not nm or nm == "None":
                    continue
                if r["Delete"] == True:  # noqa: E712
                    db.delete_party(nm)
                else:
                    db.upsert_party(nm, str(r["phone"] or "") if pd.notna(r["phone"]) else "",
                                    float(r["opening"]) if pd.notna(r["opening"]) else 0.0,
                                    str(r["notes"] or "") if pd.notna(r["notes"]) else "")
            st.success("Save ho gaya"); st.rerun()
    with t4:
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Kharcha heads**")
            st.write(", ".join(db.head_names("EXPENSE")))
        with c2:
            st.markdown("**Aamdani heads**")
            st.write(", ".join(db.head_names("INCOME")))
        with st.form("head"):
            c1, c2 = st.columns(2)
            nh = c1.text_input("Naya head")
            ht = c2.selectbox("Type", ["EXPENSE", "INCOME"])
            if st.form_submit_button("Add"):
                db.ensure_head(nh, ht); st.success("Add ho gaya"); st.rerun()
        dh = st.selectbox("Head hatayein", ["—"] + db.head_names())
        if st.button("Delete head") and dh != "—":
            db.delete_head(dh); st.success("Hata diya (purani entries waise hi rahengi)"); st.rerun()
    with t5:
        with st.form("pw"):
            old = st.text_input("Purana password", type="password")
            n1 = st.text_input("Naya password", type="password")
            n2 = st.text_input("Naya password dobara", type="password")
            if st.form_submit_button("Password badlein"):
                if not db.check_password(old):
                    st.error("Purana password galat hai")
                elif not n1 or n1 != n2:
                    st.error("Naya password match nahi hua")
                else:
                    db.change_password(n1); st.success("Password badal gaya")
        st.divider()
        st.caption(f"Data kahan save ho raha hai: **{db.BACKEND}**")
        if db.MODE == "sqlite":
            with open(db.DB_PATH, "rb") as f:
                st.download_button("⬇️ Poora data backup (hisab.db)", f.read(), f"hisab_backup_{today}.db")
        all_df = rp.entries_df()
        st.download_button("⬇️ Sab entries Excel me (backup)", rp.to_excel({"All Entries": all_df}), f"All_Entries_{today}.xlsx")
        st.divider()
        if st.button("🔒 Logout", width="stretch"):
            st.session_state.auth = False
            st.rerun()
