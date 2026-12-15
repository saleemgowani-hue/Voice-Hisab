# SN Voice Hisab — Bolkar Rozana Hisab-Kitab (Mobile)
**SN Softech Solutions** | Smart Software Solutions for Growing Businesses | 📞 9993199719

## Mobile pe chalane ke liye (ek baar setup)
1. **GitHub** par naya repo banayein (jaise `voice-hisab`) aur is folder ki saari files upload karein
   (`.streamlit` aur `.github` folder bhi).
2. **Supabase**: purana project bhi chalega — saari tables `hisab_` se shuru hoti hain, kisi aur table se takraav nahi.
   Project → **Connect** → **Session pooler** wala URI copy karein, `[YOUR-PASSWORD]` ki jagah DB password daalein.
3. **Streamlit Cloud** (share.streamlit.io) → New app → repo chunein → main file `app.py`.
   Advanced settings → **Secrets** me paste karein (Voice LR jaisa hi):
   ```
   SUPABASE_URL = "https://xxxx.supabase.co"
   SUPABASE_KEY = "sb_secret_...."
   GEMINI_API_KEY = "aapki Gemini key"
   ```
   (Chahein to iski jagah `DATABASE_URL` = Session pooler link bhi chalega.)
4. Deploy. Mobile Chrome me link kholein → ⋮ → **Add to Home screen** — app jaisa icon ban jayega.
5. Pehli baar password **1234** → Settings me badal lein. Opening balance (Cash / Bank / UPI) daal dein.
6. Keep-awake: GitHub repo → Settings → Secrets and variables → Actions → **Variables** → `APP_URL` = aapka app link.

SUPABASE_URL/KEY wale tarike me Supabase SQL Editor me `supabase_setup.sql` ek baar chalayein.
Bina `DATABASE_URL` ke app laptop par SQLite (`hisab.db`) me chalti hai.

## Features
- 🎙️ Mobile mic se bolkar entry (Gemini 3.5), WhatsApp voice note, ya likhkar — ek saath kai entries, save se pehle check/edit
- Mode: Cash, UPI, Bank Transfer, Cheque, Card, Other (+ UTR / cheque no.)
- 📊 Daily / Weekly / Monthly / Custom report — **PDF + Excel**
- 👤 Party ledger (Lena/Dena, running balance) + WhatsApp pe balance — **PDF**
- 🧾 Kharcha ledger, 💰 Cash / UPI / Bank book — **PDF**
- Dashboard par "Aaj ki report PDF" ek click me

## Offline (laptop) par chalana
1. Python 3.10+ install karein (Add Python to PATH tick karein).
2. Folder me **run.bat** par double-click karein. Pehli baar packages install honge, phir browser me software khulega.
3. Offline me data laptop par `hisab.db` file me rehta hai (Supabase ki zarurat nahi). Gemini key Settings me daalein.
   Voice samajhne ke liye internet chahiye; bina internet "Likhkar" entry chalti hai.

## Naya customer (alag data) — jaise Gyanprakash
1. `app_gyanprakash.py` jaisi file copy karein, naam aur `TABLE_PREFIX` badlein (sirf a-z, 0-9, _).
2. `supabase_setup.sql` me `hisab_` ki jagah naya prefix likh kar Supabase SQL Editor me chalayein.
3. Streamlit Cloud → Create app → same repo → Main file path: nayi file → Secrets wahi (SUPABASE_URL, SUPABASE_KEY, GEMINI_API_KEY).
