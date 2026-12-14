"""SN Voice Hisab - voice/text se entries nikalna (Gemini AI + offline fallback)"""
import datetime as dt
import json
import re

from db import MODES

PROMPT = """You are the accounting assistant inside "SN Voice Hisab", a daily cash-book app for Indian small businesses.
The user speaks in Hindi, English, Hinglish, Marathi or Gujarati about money that CAME IN or WENT OUT today.
Extract EVERY money transaction mentioned. Reply with ONLY valid JSON in this exact shape:
{
 "transcript": "what the user said, written in Roman Hinglish",
 "entries": [
   {"type": "IN or OUT", "party": "person/firm name or empty", "head": "category", "amount": 0,
    "mode": "Cash | UPI | Bank Transfer | Cheque | Card | Other", "date": "YYYY-MM-DD",
    "reference": "UTR/cheque no if spoken", "note": "short note"}
 ]
}
Rules:
- IN  = paise aaye / mile / jama hue / received / liye / wapas aaye / collection.
- OUT = paise diye / bheje / kharch kiye / paid / bhare / payment kiya / kharida / udhaar diya.
- "Ramesh SE 5000 aaye" -> IN, party Ramesh.  "Ramesh KO 2000 diye" -> OUT, party Ramesh.
- Expenses with no person (petrol, chai, bijli bill, kiraya) -> OUT with party "" and the right head.
- If a person AND an expense category are both said ("driver Raju ko 500 petrol ke liye") -> party Raju, head Petrol/Diesel.
- mode: GPay/PhonePe/Paytm/UPI/scan -> "UPI"; NEFT/RTGS/IMPS/bank/khaate me/account me -> "Bank Transfer";
  cheque/check -> "Cheque"; card/swipe -> "Card"; nagad/cash/haath me -> "Cash". If not said -> "Cash".
- Amounts: "5 hazaar"=5000, "dedh hazaar"=1500, "dhai sau"=250, "sava lakh"=125000, "dedh lakh"=150000, "5 k"=5000.
- Today is {today}. "kal" = yesterday ({yesterday}) unless clearly future; "parso" = {day_before}. Default date = today.
- Prefer these existing party names when the spoken name matches (same spelling): {parties}
- Prefer these heads. Expense heads: {exp_heads}. Income heads: {inc_heads}.
  If none fit, use "Misc Kharcha" for OUT and "Misc Aamdani" for IN, or create a short sensible new head.
- Never invent transactions. If nothing about money is said, return "entries": [].
"""

MODE_WORDS = [
    ("UPI", ["upi", "gpay", "g pay", "google pay", "phonepe", "phone pe", "paytm", "bhim", "scan", "qr"]),
    ("Bank Transfer", ["neft", "rtgs", "imps", "bank", "transfer", "khaate", "khate", "account"]),
    ("Cheque", ["cheque", "check", "chek"]),
    ("Card", ["card", "swipe", "debit card", "credit card"]),
    ("Cash", ["cash", "nagad", "nakad", "haath"]),
]


def normalize_mode(m):
    s = str(m or "").strip().lower()
    for canon in MODES:
        if s == canon.lower():
            return canon
    for canon, words in MODE_WORDS:
        if any(w in s for w in words):
            return canon
    return "Cash"


def _num(v):
    try:
        if isinstance(v, str):
            v = v.replace(",", "").replace("₹", "").replace("rs", "").strip()
        return round(float(v), 2)
    except Exception:
        return 0.0


def normalize_entries(entries, today=None):
    today = today or dt.date.today()
    out = []
    for e in entries or []:
        amt = _num(e.get("amount", 0))
        if amt <= 0:
            continue
        t = str(e.get("type", "OUT")).upper()
        etype = "IN" if t.startswith("IN") or t in ("CREDIT", "RECEIVED", "AAYA", "JAMA") else "OUT"
        try:
            d = dt.date.fromisoformat(str(e.get("date", ""))[:10])
        except Exception:
            d = today
        out.append({
            "type": etype,
            "party": str(e.get("party") or "").strip(),
            "head": str(e.get("head") or "").strip() or ("Misc Aamdani" if etype == "IN" else "Misc Kharcha"),
            "amount": amt,
            "mode": normalize_mode(e.get("mode")),
            "date": d,
            "reference": str(e.get("reference") or "").strip(),
            "note": str(e.get("note") or "").strip(),
        })
    return out


def _extract_json(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if m:
            return json.loads(m.group(0))
        raise


def parse_with_gemini(api_key, model, parties, exp_heads, inc_heads, audio_bytes=None, mime_type="audio/wav", text=None):
    """Returns (transcript, entries, model_used). Raises on failure."""
    from google import genai
    from google.genai import types

    today = dt.date.today()
    prompt = (PROMPT.replace("{today}", today.isoformat())
              .replace("{yesterday}", (today - dt.timedelta(days=1)).isoformat())
              .replace("{day_before}", (today - dt.timedelta(days=2)).isoformat())
              .replace("{parties}", ", ".join(parties[:300]) or "none yet")
              .replace("{exp_heads}", ", ".join(exp_heads))
              .replace("{inc_heads}", ", ".join(inc_heads)))
    contents = [prompt]
    if audio_bytes:
        contents.append(types.Part.from_bytes(data=audio_bytes, mime_type=mime_type or "audio/wav"))
        contents.append("Above is the user's voice recording. Extract the transactions.")
    if text:
        contents.append("User said: " + text)

    client = genai.Client(api_key=api_key)
    last_err = None
    tried = []
    for m in [model, "gemini-3.5-flash", "gemini-2.5-flash"]:
        if not m or m in tried:
            continue
        tried.append(m)
        try:
            resp = client.models.generate_content(
                model=m, contents=contents,
                config=(types.GenerateContentConfig(response_mime_type="application/json") if m.startswith("gemini-3")
                        else types.GenerateContentConfig(response_mime_type="application/json", temperature=0)),
            )
            data = _extract_json(resp.text)
            return data.get("transcript", text or ""), normalize_entries(data.get("entries", []), today), m
        except Exception as ex:  # try next model
            last_err = ex
    raise RuntimeError(f"AI se jawab nahi mila: {last_err}")


# ---------------- Offline (bina internet / bina API key) simple parser ----------------
NUM_WORDS = {"sau": 100, "hazaar": 1000, "hazar": 1000, "hajar": 1000, "thousand": 1000, "k": 1000,
             "lakh": 100000, "lac": 100000, "lakhs": 100000}
FRACTION = {"dedh": 1.5, "dhai": 2.5, "dhaai": 2.5, "sava": 1.25, "saade": None, "paune": None}
IN_WORDS = ["aaya", "aaye", "aayi", "aai", "mila", "mile", "mili", "jama", "received", "receive", "liya", "liye",
            "wapas", "collection", "prapt"]
OUT_WORDS = ["diya", "diye", "di ", "bheja", "bheje", "kharch", "kharcha", "paid", "pay kiya", "payment kiya",
             "bhara", "bhare", "kharida", "kharide", "chukaya", "de diye"]


def _amount_in(seg):
    s = seg.lower().replace(",", "")
    m = re.search(r"(dedh|dhai|dhaai|sava)\s*(sau|hazaar|hazar|hajar|lakh|lac)", s)
    if m:
        return FRACTION[m.group(1)] * NUM_WORDS[m.group(2)]
    m = re.search(r"(\d+(?:\.\d+)?)\s*(sau|hazaar|hazar|hajar|thousand|k|lakh|lac|lakhs)?\b", s)
    if m:
        v = float(m.group(1))
        if m.group(2):
            v *= NUM_WORDS[m.group(2)]
        return v
    return 0


def parse_offline(text, parties, exp_heads, inc_heads):
    entries = []
    segs = re.split(r"\n|;|,|\baur\b|\band\b|\bphir\b|\btatha\b", text, flags=re.I)
    for seg in segs:
        s = seg.strip()
        if not s:
            continue
        amt = _amount_in(s)
        if amt <= 0:
            continue
        low = " " + s.lower() + " "
        is_in = any(w in low for w in IN_WORDS) or re.search(r"\bse\b", low)
        is_out = any(w in low for w in OUT_WORDS) or re.search(r"\bko\b", low)
        etype = "IN" if is_in and not (is_out and not any(w in low for w in IN_WORDS)) else "OUT"
        party = ""
        m = re.search(r"([A-Za-z][A-Za-z .]{1,40}?)\s+(se|ko)\b", s, flags=re.I)
        if m:
            cand = m.group(1).strip()
            cand = re.sub(r"^(maine|humne|aaj|kal|mujhe|mere|hamare)\s+", "", cand, flags=re.I).strip()
            for p in parties:
                if p.lower() == cand.lower() or p.lower() in low:
                    cand = p
                    break
            if not re.search(r"\d", cand):
                party = cand.title() if cand.islower() else cand
        heads = inc_heads if etype == "IN" else exp_heads
        head = ""
        for h in heads:
            key = h.split("/")[0].split("(")[0].strip().lower()
            if key and key in low:
                head = h
                break
        entries.append({"type": etype, "party": party, "head": head, "amount": amt,
                        "mode": normalize_mode(s), "date": dt.date.today().isoformat(), "note": s})
    return normalize_entries(entries)
