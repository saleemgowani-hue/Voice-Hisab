"""SN Voice Hisab - Reports (daily / weekly / monthly / ledgers) + Excel & PDF export"""
import datetime as dt
import io

import pandas as pd

from db import MODES, get_opening_balances, list_parties, sel


COLS = ["id", "edate", "etime", "etype", "party", "head", "amount", "mode", "reference", "note", "source", "created_at"]


def _df(rows):
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=COLS)
    df["edate"] = pd.to_datetime(df["edate"]).dt.date
    df["amount"] = df["amount"].astype(float)
    for c in ("party", "head", "reference", "note", "mode", "source"):
        if c in df:
            df[c] = df[c].fillna("")
    return df.sort_values(["edate", "id"]).reset_index(drop=True)


def entries_df(start=None, end=None, etype=None, party=None, head=None, mode=None, search=None, before=None):
    eq = {k: v for k, v in (("etype", etype), ("party", party), ("head", head), ("mode", mode)) if v}
    df = _df(sel("hisab_entries", eq=eq or None,
                 gte={"edate": str(start)} if start else None,
                 lte={"edate": str(end)} if end else None,
                 lt={"edate": str(before)} if before else None))
    if search and not df.empty:
        s = search.lower()
        m = (df["party"].str.lower().str.contains(s, regex=False) | df["head"].str.lower().str.contains(s, regex=False)
             | df["note"].str.lower().str.contains(s, regex=False) | df["reference"].str.lower().str.contains(s, regex=False))
        df = df[m]
    return df


def _signed(df, plus="IN"):
    return df["amount"].where(df["etype"] == plus, -df["amount"])


def fmt(v):
    try:
        v = float(v)
    except Exception:
        return v
    neg = v < 0
    v = abs(round(v, 2))
    s = f"{v:,.2f}"
    # Indian grouping 12,34,567.00
    whole, dec = s.replace(",", "").split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:]); head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts) + "," + tail
    return ("-" if neg else "") + whole + "." + dec


# ---------------- balances ----------------
def mode_balances_before(day):
    """Opening balance per mode at start of `day`."""
    ob = get_opening_balances()
    df = entries_df(before=day)
    bal = {m: float(ob.get(m, 0) or 0) for m in MODES}
    if not df.empty:
        for m, v in df.assign(net=_signed(df, "IN")).groupby("mode")["net"].sum().items():
            bal[m] = bal.get(m, 0) + float(v)
    return bal


def mode_summary(start, end):
    """Per mode: opening, aaya, diya, closing for a period."""
    opening = mode_balances_before(start)
    df = entries_df(start, end)
    rows = []
    for m in sorted(set(MODES) | set(df["mode"].unique() if not df.empty else [])):
        sub = df[df["mode"] == m] if not df.empty else df
        aaya = float(sub[sub["etype"] == "IN"]["amount"].sum()) if not sub.empty else 0.0
        diya = float(sub[sub["etype"] == "OUT"]["amount"].sum()) if not sub.empty else 0.0
        op = opening.get(m, 0.0)
        rows.append({"Mode": m, "Opening": op, "Aaya (IN)": aaya, "Diya (OUT)": diya, "Closing": op + aaya - diya})
    out = pd.DataFrame(rows)
    used = (out[["Opening", "Aaya (IN)", "Diya (OUT)"]].abs().sum(axis=1) > 0.004) | (out["Mode"] == "Cash")
    out = out[used].reset_index(drop=True)
    tot = out[["Opening", "Aaya (IN)", "Diya (OUT)", "Closing"]].sum()
    out.loc[len(out)] = {"Mode": "TOTAL", **tot.to_dict()}
    return out


def period_summary(start, end):
    """Returns dict of DataFrames for daily / weekly / monthly report."""
    df = entries_df(start, end)
    res = {"modes": mode_summary(start, end), "entries": df}
    if df.empty:
        res.update(daywise=pd.DataFrame(), heads_out=pd.DataFrame(), heads_in=pd.DataFrame(), parties=pd.DataFrame(),
                   total_in=0.0, total_out=0.0)
        return res
    res["total_in"] = float(df[df.etype == "IN"].amount.sum())
    res["total_out"] = float(df[df.etype == "OUT"].amount.sum())
    dw = df.pivot_table(index="edate", columns="etype", values="amount", aggfunc="sum", fill_value=0)
    for col in ("IN", "OUT"):
        if col not in dw:
            dw[col] = 0.0
    dw = dw[["IN", "OUT"]].rename(columns={"IN": "Aaya (IN)", "OUT": "Diya (OUT)"})
    dw["Net"] = dw["Aaya (IN)"] - dw["Diya (OUT)"]
    dw = dw.reset_index().rename(columns={"edate": "Date"})
    res["daywise"] = dw

    def grp(sub, key, label):
        if sub.empty:
            return pd.DataFrame(columns=[label, "Entries", "Amount"])
        g = sub.assign(**{key: sub[key].replace("", "(blank)")}).groupby(key)["amount"].agg(["count", "sum"])
        g = g.sort_values("sum", ascending=False).reset_index()
        g.columns = [label, "Entries", "Amount"]
        return g

    res["heads_out"] = grp(df[df.etype == "OUT"], "head", "Kharcha Head")
    res["heads_in"] = grp(df[df.etype == "IN"], "head", "Aamdani Head")
    pdf = df[df.party != ""]
    if not pdf.empty:
        pv = pdf.pivot_table(index="party", columns="etype", values="amount", aggfunc="sum", fill_value=0)
        for col in ("IN", "OUT"):
            if col not in pv:
                pv[col] = 0.0
        pv = pv.rename(columns={"IN": "Aaya (IN)", "OUT": "Diya (OUT)"}).reset_index().rename(columns={"party": "Party"})
        res["parties"] = pv[["Party", "Aaya (IN)", "Diya (OUT)"]]
    else:
        res["parties"] = pd.DataFrame()
    return res


# ---------------- party ledger ----------------
def party_opening(party, before=None):
    """+ve = party se LENA hai (receivable), -ve = party ko DENA hai (payable)."""
    op = 0.0
    for p in list_parties():
        if p["name"] == party:
            op = float(p["opening"] or 0)
    if before:
        df = entries_df(party=party, before=before)
        if not df.empty:
            op += float(_signed(df, "OUT").sum())
    return op


def party_ledger(party, start, end):
    opening = party_opening(party, start)
    df = entries_df(start, end, party=party)
    rows = [{"Date": start, "Particulars": "Opening Balance", "Mode": "", "Diya (Dr)": 0.0, "Aaya (Cr)": 0.0,
             "Balance": opening}]
    bal = opening
    for _, r in df.iterrows():
        dr = r["amount"] if r["etype"] == "OUT" else 0.0
        cr = r["amount"] if r["etype"] == "IN" else 0.0
        bal += dr - cr
        part = r["head"] + (f" - {r['note']}" if r["note"] else "")
        rows.append({"Date": r["edate"], "Particulars": part, "Mode": r["mode"] + (f" ({r['reference']})" if r["reference"] else ""),
                     "Diya (Dr)": dr, "Aaya (Cr)": cr, "Balance": bal})
    led = pd.DataFrame(rows)
    return led, opening, bal


def bal_label(bal):
    if abs(bal) < 0.005:
        return "Hisab barabar (Nil)"
    return f"Rs. {fmt(abs(bal))} " + ("LENA hai (party se aayega)" if bal > 0 else "DENA hai (party ko dena hai)")


def all_party_balances(as_of):
    """Ek hi query me sab parties ka balance (mobile/online par fast)"""
    df = entries_df(end=as_of)
    df = df[df["party"] != ""]
    net = {} if df.empty else df.assign(n=_signed(df, "OUT")).groupby("party")["n"].sum().to_dict()
    out = []
    for p in list_parties():
        b = float(p["opening"] or 0) + net.get(p["name"], 0.0)
        out.append({"Party": p["name"], "Phone": p["phone"] or "", "Balance": b,
                    "Status": "Lena" if b > 0.004 else ("Dena" if b < -0.004 else "Nil")})
    return pd.DataFrame(out, columns=["Party", "Phone", "Balance", "Status"])


# ---------------- expense ledger ----------------
def expense_ledger(start, end, head=None):
    df = entries_df(start, end, etype="OUT", head=head)
    if df.empty:
        return df
    out = df[["edate", "head", "party", "amount", "mode", "reference", "note"]].copy()
    out.columns = ["Date", "Kharcha Head", "Party", "Amount", "Mode", "Ref", "Note"]
    return out


# ---------------- cash / bank book ----------------
def mode_book(mode, start, end):
    opening = mode_balances_before(start).get(mode, 0.0)
    df = entries_df(start, end, mode=mode)
    rows = [{"Date": start, "Particulars": "Opening Balance", "Aaya (IN)": 0.0, "Diya (OUT)": 0.0, "Balance": opening}]
    bal = opening
    for _, r in df.iterrows():
        i = r["amount"] if r["etype"] == "IN" else 0.0
        o = r["amount"] if r["etype"] == "OUT" else 0.0
        bal += i - o
        part = " | ".join(x for x in [r["party"], r["head"], r["note"]] if x)
        rows.append({"Date": r["edate"], "Particulars": part, "Aaya (IN)": i, "Diya (OUT)": o, "Balance": bal})
    return pd.DataFrame(rows), opening, bal


# ---------------- export ----------------
def to_excel(sheets: dict) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in sheets.items():
            if df is None or (hasattr(df, "empty") and df.empty):
                pd.DataFrame({"Info": ["Koi entry nahi"]}).to_excel(xw, sheet_name=name[:31], index=False)
            else:
                df.to_excel(xw, sheet_name=name[:31], index=False)
            ws = xw.sheets[name[:31]]
            for col in ws.columns:
                width = max(len(str(c.value or "")) for c in col) + 2
                ws.column_dimensions[col[0].column_letter].width = min(max(width, 10), 45)
    return buf.getvalue()


def to_pdf(company, title, subtitle, sections) -> bytes:
    """sections: list of (heading, DataFrame) or (heading, str)"""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm,
                            bottomMargin=12 * mm, title=title)
    ss = getSampleStyleSheet()
    h_co = ParagraphStyle("co", parent=ss["Title"], textColor=colors.HexColor("#E8710A"), fontSize=18, spaceAfter=2)
    h_t = ParagraphStyle("t", parent=ss["Heading2"], textColor=colors.HexColor("#1A4FA0"), spaceAfter=2)
    small = ParagraphStyle("s", parent=ss["Normal"], fontSize=8.5, leading=10)
    story = [Paragraph(company, h_co), Paragraph(title, h_t), Paragraph(subtitle, ss["Normal"]), Spacer(1, 6)]
    for heading, df in sections:
        story.append(Paragraph(f"<b>{heading}</b>", ss["Heading4"]))
        if isinstance(df, str):
            story.append(Paragraph(df, ss["Normal"]))
            continue
        if df is None or df.empty:
            story.append(Paragraph("Koi entry nahi", ss["Normal"]))
            continue
        data = [[Paragraph(f"<b>{c}</b>", small) for c in df.columns]]
        for _, r in df.iterrows():
            row = []
            for c in df.columns:
                v = r[c]
                if isinstance(v, (int, float)) and c not in ("Entries", "id"):
                    row.append(Paragraph(f"<para alignment='right'>{fmt(v)}</para>", small))
                else:
                    row.append(Paragraph(str(v if v is not None else ""), small))
            data.append(row)
        t = Table(data, repeatRows=1)
        st = [("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
              ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCE8FA")),
              ("VALIGN", (0, 0), (-1, -1), "TOP")]
        if str(df.iloc[-1, 0]).upper() == "TOTAL":
            st.append(("BACKGROUND", (0, len(data) - 1), (-1, len(data) - 1), colors.HexColor("#FFF1E0")))
        t.setStyle(TableStyle(st))
        story += [t, Spacer(1, 8)]
    story.append(Spacer(1, 10))
    story.append(Paragraph(f"Generated by SN Voice Hisab on {dt.datetime.now():%d-%m-%Y %I:%M %p}", small))
    doc.build(story)
    return buf.getvalue()
