import os
import re
import io
import json
import math
from flask import Flask, request, jsonify, send_file
from dotenv import load_dotenv

load_dotenv()
app = Flask(__name__)

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
gemini_client = None
if GEMINI_API_KEY:
    try:
        from google import genai
        gemini_client = genai.Client(api_key=GEMINI_API_KEY)
    except Exception:
        pass

AREA_COORDS = {
    "salem": (11.6643, 78.1460),
    "coimbatore": (11.0168, 76.9558),
    "madurai": (9.9252, 78.1198),
    "trichy": (10.7905, 78.7047),
    "t. nagar": (13.0418, 80.2341),
    "t nagar": (13.0418, 80.2341),
    "porur": (13.0382, 80.1565),
    "velachery": (12.9815, 80.2180),
    "adyar": (13.0012, 80.2565),
    "anna nagar": (13.0850, 80.2101),
    "guindy": (13.0067, 80.2206),
    "kodambakkam": (13.0521, 80.2255),
}

YES_WORDS = [
    "yes", "yeah", "yep", "ok", "okay", "correct", "right", "sure", "agree",
    "sari", "saari", "ama", "aama", "aamaam", "ஆம்", "சரி", "ஆமாம்",
    "haan", "ha", "ji", "sahi", "theek", "हाँ", "जी", "सही", "ठीक",
    "avunu", "sare", "అవును", "సరే"
]

def is_yes(t):
    low = t.lower().strip()
    return any(re.search(r"\b" + re.escape(w) + r"\b", low) if w.isascii() else (w in low) for w in YES_WORDS)

def calc_distance_km(a1, a2):
    if not a1 or not a2:
        return 1.8
    s1, s2 = a1.lower().strip(), a2.lower().strip()
    if s1 == s2 or s1 in s2 or s2 in s1:
        return 0.8
    c1 = next((v for k, v in AREA_COORDS.items() if k in s1), None)
    c2 = next((v for k, v in AREA_COORDS.items() if k in s2), None)
    if not c1 or not c2:
        return 2.5
    R = 6371.0
    lat1, lon1 = math.radians(c1[0]), math.radians(c1[1])
    lat2, lon2 = math.radians(c2[0]), math.radians(c2[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2)**2
    dist = R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return max(0.5, round(dist, 1)) if dist < 25 else round(dist, 0)

JOBS_DB = [
    {"id": 101, "role": {"en": "Bakery Counter & Packing Helper", "ta": "பேக்கரி கவுண்டர் & பேக்கிங் உதவியாளர்", "hi": "बेकरी काउंटर और पैकिंग हेल्पर", "te": "బేకరీ కౌంటర్ & ప్యాకింగ్ హెల్పర్"}, "workers_needed": 2, "pay_amount": 600, "pay_type": "daily", "area": "Salem", "shop_name": "Sri Saravana Bakery", "owner_lang": "ta", "scam_flags": []},
    {"id": 102, "role": {"en": "Kirana Store & Stock Helper", "ta": "மளிகைக் கடை உதவியாளர்", "hi": "किराना स्टोर हेल्पर", "te": "కిరాణా షాప్ హెల్పర్"}, "workers_needed": 1, "pay_amount": 14500, "pay_type": "monthly", "area": "Porur", "shop_name": "Annai Supermarket", "owner_lang": "ta", "scam_flags": []},
    {"id": 103, "role": {"en": "Tea Stall & Tiffin Server", "ta": "டீ கடை & டிபன் சப்ளையர்", "hi": "चाय और टिफिन सर्वर", "te": "టీ స్టాల్ & టిఫిన్ సర్వర్"}, "workers_needed": 2, "pay_amount": 550, "pay_type": "daily", "area": "Coimbatore", "shop_name": "Kovai Tiffin Centre", "owner_lang": "ta", "scam_flags": []},
    {"id": 104, "role": {"en": "Local Grocery Delivery Helper", "ta": "மளிகை டெலிவரி உதவியாளர்", "hi": "ग्रोसरी डिलीवरी हेल्पर", "te": "గ్రోసరీ డెలివరీ హెల్పర్"}, "workers_needed": 1, "pay_amount": 16000, "pay_type": "monthly", "area": "T. Nagar", "shop_name": "Fresh Basket Mart", "owner_lang": "en", "scam_flags": []},
    {"id": 105, "role": {"en": "Supermarket Shelf Assistant", "ta": "சூப்பர் மார்க்கெட் உதவியாளர்", "hi": "सुपरमार्केट हेल्पर", "te": "సూపర్ మార్కెట్ హెల్పర్"}, "workers_needed": 2, "pay_amount": 13500, "pay_type": "monthly", "area": "Madurai", "shop_name": "Meenakshi Grand Stores", "owner_lang": "ta", "scam_flags": []},
    {"id": 106, "role": {"en": "Urgent Parcel Packer", "ta": "பார்சல் பேக்கர் (முன்பணம் ரூ.1500)", "hi": "पार्सल पैकर (₹1500 फीस)", "te": "పార్సెల్ ప్యాకర్ (₹1500 ఫీజు)"}, "workers_needed": 5, "pay_amount": 45000, "pay_type": "monthly", "area": "Guindy", "shop_name": "QuickCash Logistics (Pay Rs.1500 fee)", "owner_lang": "hi", "scam_flags": ["Demands Rs.1,500 upfront registration fee", "Unusually high pay (Rs.45,000/mo)"]}
]

WORKERS_DB = [
    {"id": 201, "name": "Karthik", "age": 24, "experience": "2 yrs bakery & billing", "skills": ["Bakery", "Packing"], "area": "Salem", "lang": "ta"},
    {"id": 202, "name": "Ramesh Kumar", "age": 29, "experience": "3 yrs kirana stock", "skills": ["Kirana", "Loading"], "area": "Porur", "lang": "hi"},
    {"id": 203, "name": "Lakshmi", "age": 21, "experience": "New (Fresher)", "skills": ["Helper", "Packing"], "area": "Coimbatore", "lang": "te"},
    {"id": 204, "name": "Suresh", "age": 34, "experience": "4 yrs hotel & tiffin", "skills": ["Eatery", "Serving"], "area": "T. Nagar", "lang": "ta"}
]

def fallback_converse(text, lang, state):
    t = text.lower().strip()
    scr = state.get("scr", "s-lang")
    step = state.get("step", 0)
    prof = dict(state.get("prof") or {})
    draft = dict(state.get("draft") or {})

    # Universal navigation / correction commands
    if any(w in t for w in ["go back", "back", "previous", "wrong", "wrongly", "mistake", "fix", "change", "pinadi", "pinnadi", "thappu", "maathu", "திரும்ப", "தப்பு", "மாத்து", "पीछे", "गलत", "बदलो", "వెనక్కి", "తప్పు"]):
        if scr == "s-worker" and step > 0:
            return {"action": "prev_step", "reply": {"en": "Okay, let's fix that. Tell me again.", "ta": "சரி, மாற்றலாம். மீண்டும் சொல்லுங்கள்.", "hi": "ठीक है, सुधारते हैं। फिर से बताइए।", "te": "సరే, మారుద్దాం. మళ్ళీ చెప్పండి."}[lang]}
        if scr in ["s-jobs", "s-apps", "s-agr"]:
            return {"action": "go", "target": "s-role", "reply": {"en": "Going back to role selection.", "ta": "முந்தைய பக்கத்திற்கு செல்கிறோம்.", "hi": "पिछले पेज पर जा रहे हैं।", "te": "వెనుక పేజీకి వెళ్తున్నాము."}[lang]}
        if scr == "s-role":
            return {"action": "open_lang", "reply": {"en": "Okay, choose your language.", "ta": "சரி, மொழியைத் தேர்ந்தெடுக்கவும்.", "hi": "ठीक है, भाषा चुनें।", "te": "సరే, భాషను ఎంచుకోండి."}[lang]}

    # Mid-conversation city correction
    for area_k in AREA_COORDS:
        if area_k in t and any(w in t for w in ["city", "area", "place", "location", "live", "change", "fix", "salem", "porur", "nagar", "madurai", "coimbatore", "trichy", "velachery", "adyar", "guindy"]):
            if scr in ["s-worker", "s-jobs"]:
                prof["area"] = area_k.title()
            elif scr == "s-owner":
                draft["area"] = area_k.title()

    if scr == "s-lang":
        for code, kws in [("ta", ["tamil", "tamizh", "தமிழ்"]), ("hi", ["hindi", "हिन्दी"]), ("te", ["telugu", "తెలుగు"]), ("en", ["english"])]:
            if any(k in t for k in kws):
                return {"action": "pick_lang", "lang_pick": code}
        if is_yes(t):
            return {"action": "confirm_lang"}

    if scr == "s-role":
        if any(w in t for w in ["owner", "shop", "hire", "post", "kadai", "கடை", "உரிமையாளர்", "दुकान", "मालिक", "షాప్", "యజమాని"]):
            return {"action": "set_role", "role": "owner"}
        if any(w in t for w in ["worker", "job", "work", "find", "velai", "வேலை", "தொழிலாளி", "काम", "वर्कर", "పని", "వర్కర్"]):
            return {"action": "set_role", "role": "worker"}

    if scr == "s-owner":
        if is_yes(t) and draft.get("area"):
            return {"action": "publish_job"}
        nums = [int(n) for n in re.findall(r"\b\d+\b", t)]
        for n in nums:
            if n >= 100:
                draft["pay_amount"] = n
                draft["pay_type"] = "monthly" if n >= 3000 else "daily"
        if any(w in t for w in ["bakery", "பேக்கரி", "बेकरी", "బేకరీ"]):
            draft["role_en"] = "Bakery Counter & Packing Helper"
        elif any(w in t for w in ["kirana", "grocery", "maligai", "மளிகை", "किराना", "కిరాణా"]):
            draft["role_en"] = "Kirana Store & Stock Helper"
        elif any(w in t for w in ["tea", "hotel", "tiffin", "டீ", "होटल", "టీ"]):
            draft["role_en"] = "Tea Stall & Tiffin Server"
        elif not draft.get("role_en"):
            draft["role_en"] = "Shop Helper"
        for a in AREA_COORDS:
            if a in t:
                draft["area"] = a.title()
        if "சேலம்" in t: draft["area"] = "Salem"
        if "போரூர்" in t: draft["area"] = "Porur"
        if "கோயம்புத்தூர்" in t: draft["area"] = "Coimbatore"
        if "மதுரை" in t: draft["area"] = "Madurai"
        missing = []
        if not draft.get("pay_amount"): missing.append("pay")
        if not draft.get("area"): missing.append("area")
        rep = {
            "en": "Please tell pay and city." if missing else f"Got it: {draft['role_en']} in {draft['area']}, Rs.{draft['pay_amount']}. Say Yes to publish.",
            "ta": "சம்பளம் மற்றும் ஊர் பெயரைச் சொல்லுங்கள்." if missing else f"சரி: {draft['area']} பகுதியில் {draft['role_en']}, ரூ.{draft['pay_amount']}. வெளியிட சரி என்று சொல்லுங்கள்.",
            "hi": "कृपया वेतन और शहर बताएं।" if missing else f"ठीक है: {draft['area']} में {draft['role_en']}, ₹{draft['pay_amount']}। पोस्ट करने के लिए हाँ बोलें।",
            "te": "దయచేసి జీతం మరియు ఊరు చెప్పండి." if missing else f"సరే: {draft['area']} లో {draft['role_en']}, ₹{draft['pay_amount']}. పోస్ట్ చేయడానికి అవును చెప్పండి."
        }[lang]
        return {"action": "update_draft", "draft": draft, "reply": rep}

    if scr == "s-worker":
        return {"action": "save_worker_step", "value": text.strip()}

    if scr == "s-jobs":
        if any(w in t for w in ["next", "skip", "other", "adutha", "அடுத்த", "अगला", "తదుపరి"]):
            return {"action": "next_job"}
        if is_yes(t) or any(w in t for w in ["apply", "want", "venum", "விண்ணப்பி", "வேண்டும்"]):
            return {"action": "apply_job"}
        if any(w in t for w in ["far", "distance", "km", "dhooram", "தூரம்", "कितनी दूर", "ఎంత దూరం"]):
            return {"action": "ask_distance"}

    if scr == "s-apps":
        if is_yes(t) or any(w in t for w in ["accept", "hire"]):
            return {"action": "accept_app"}
        if any(w in t for w in ["next", "decline", "no", "vendaam", "வேண்டாம்", "अगला", "వద్దు"]):
            return {"action": "next_app"}

    if scr == "s-agr":
        if any(w in t for w in ["shop", "owner", "kadai", "கடை", "मालिक", "యజమాని"]):
            return {"action": "agr_shop"}
        if any(w in t for w in ["work", "thozhilali", "தொழிலாளி", "वर्कर", "వర్కర్"]):
            return {"action": "agr_worker"}
        if is_yes(t):
            return {"action": "agr_next"}

    return {"action": "repeat", "reply": {"en": "I heard you. Please say that clearly or tap a button.", "ta": "புரிந்தது, தெளிவாக மீண்டும் சொல்லுங்கள்.", "hi": "समझ गया, कृपया फिर से बोलें।", "te": "అర్థమైంది, దయచేసి మళ్ళీ చెప్పండి."}[lang]}

@app.route("/api/converse", methods=["POST"])
def converse():
    body = request.get_json(force=True)
    text = body.get("transcript", "")
    lang = body.get("lang", "en")
    state = body.get("state", {})

    if gemini_client:
        try:
            prompt = f"""You are the voice assistant for Workup, a voice-first blue-collar hiring app in India.
User spoke: "{text}"
Current UI language: {lang} (en=English, ta=Tamil, hi=Hindi, te=Telugu)
Current state: {json.dumps(state)}

Understand the user's natural speech (including Tanglish like "sari", "aama", "go back", "I said wrongly fix it", "change city to Salem", etc.).
Return ONLY valid JSON with:
- "action": one of ["pick_lang","confirm_lang","set_role","update_draft","publish_job","save_worker_step","prev_step","next_job","apply_job","ask_distance","accept_app","next_app","agr_shop","agr_worker","agr_next","go","open_lang","repeat"]
- "target": screen id if action=="go" ("s-role","s-owner","s-worker","s-jobs","s-apps","s-agr")
- "lang_pick": "ta"|"hi"|"te"|"en" if action=="pick_lang"
- "role": "owner"|"worker" if action=="set_role"
- "value": extracted clean value if action=="save_worker_step"
- "prof": updated worker profile object if user corrected any profile field (name, age, exp, skills, area)
- "draft": updated job draft object if user provided/corrected job details (role_en, pay_amount, pay_type, area)
- "reply": short natural spoken reply in the user's UI language ({lang})"""
            resp = gemini_client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            raw = resp.text.strip()
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            if m:
                return jsonify(json.loads(m.group(0)))
        except Exception:
            pass

    return jsonify(fallback_converse(text, lang, state))

HTML_UI = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1.0"/>
<title>Workup — Voice-First Local Hiring</title>
<style>
*{box-sizing:border-box;margin:0;padding:0;font-family:system-ui,-apple-system,sans-serif}
body{background:#0f172a;display:flex;justify-content:center;min-height:100vh}
.shell{width:100%;max-width:440px;background:#f8fafc;color:#0f172a;min-height:100vh;display:flex;flex-direction:column;padding-bottom:105px}
.top{background:#fff;border-bottom:1px solid #e2e8f0;padding:12px 16px;display:flex;justify-content:space-between;align-items:center}
.pill{background:#f1f5f9;border:1px solid #cbd5e1;border-radius:999px;padding:7px 13px;font-weight:700;cursor:pointer;font-size:0.88rem}
.scr{display:none;padding:20px 18px;flex:1;flex-direction:column;gap:16px}
.scr.on{display:flex}
.center{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:22px}
.circle{width:172px;height:172px;border-radius:50%;background:#1d4ed8;border:10px solid #dbeafe;color:#fff;font-size:3rem;cursor:pointer;display:flex;flex-direction:column;align-items:center;justify-content:center;box-shadow:0 12px 28px rgba(29,78,216,0.35)}
.circle.listen{background:#dc2626;border-color:#fee2e2}
.circle.speak{background:#0284c7;border-color:#e0f2fe}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px;width:100%}
.tile{background:#fff;border:2px solid #cbd5e1;border-radius:16px;padding:16px;font-size:1.3rem;font-weight:800;cursor:pointer;display:flex;justify-content:space-between;align-items:center}
.card{background:#fff;border:1.5px solid #e2e8f0;border-radius:18px;padding:18px}
.btn{border:none;border-radius:14px;padding:14px;font-size:1.05rem;font-weight:800;cursor:pointer;width:100%}
.blue{background:#1d4ed8;color:#fff}.green{background:#16a34a;color:#fff}.red{background:#dc2626;color:#fff}.gray{background:#e2e8f0;color:#0f172a}
.chip{background:#f1f5f9;border:1px solid #cbd5e1;border-radius:10px;padding:6px 10px;font-weight:700;display:inline-block;margin:4px}
.dock{position:fixed;bottom:0;width:100%;max-width:440px;background:#fff;border-top:1px solid #e2e8f0;padding:10px 14px;display:flex;gap:10px;align-items:center}
.celebrate{background:linear-gradient(135deg,#16a34a,#15803d);color:#fff;border-radius:22px;padding:28px 20px;text-align:center;box-shadow:0 14px 30px rgba(22,163,74,0.35)}
</style>
</head>
<body>
<div class="shell">
  <div class="top" id="top" style="display:none">
    <b onclick="go('s-role')" style="cursor:pointer;font-size:1.2rem">🔊 Workup</b>
    <div style="display:flex;gap:6px">
      <button class="pill" onclick="openLang()">🌐 <span id="lLbl">EN</span></button>
    </div>
  </div>

  <!-- Screen 1: Voice Language Selection -->
  <div class="scr on" id="s-lang">
    <div class="center" id="hero">
      <div style="width:74px;height:74px;border-radius:20px;background:#1d4ed8;color:#fff;font-size:2.2rem;display:flex;align-items:center;justify-content:center">🔊</div>
      <h1 style="font-size:2rem;font-weight:900">Workup</h1>
      <button type="button" class="circle" onclick="startApp()">
        <span>🎙️</span>
        <span style="font-size:1rem;font-weight:800;margin-top:4px">TAP TO START</span>
      </button>
    </div>

    <div class="center" id="langBox" style="display:none">
      <div class="grid2">
        <div class="tile" onclick="pickLang('ta')"><span>தமிழ்</span><span>🔊</span></div>
        <div class="tile" onclick="pickLang('hi')"><span>हिन्दी</span><span>🔊</span></div>
        <div class="tile" onclick="pickLang('te')"><span>తెలుగు</span><span>🔊</span></div>
        <div class="tile" onclick="pickLang('en')"><span>English</span><span>🔊</span></div>
      </div>

      <div class="card" id="cBox" style="display:none;width:100%">
        <h2 id="cTitle" style="font-size:1.8rem">English</h2>
        <p id="cSub" style="margin:8px 0 14px;color:#475569;font-weight:700">English, correct?</p>
        <div class="grid2">
          <button type="button" class="btn gray" onclick="rejectLang()">↻</button>
          <button type="button" class="btn green" onclick="confirmLang()">✓</button>
        </div>
      </div>

      <button type="button" class="circle" id="mic1" onclick="listenNow()">🎙️</button>
      <div id="hear" style="font-weight:700;color:#475569">Tap mic or a language</div>
    </div>
  </div>

  <!-- Screen 2: Role Selection -->
  <div class="scr" id="s-role">
    <div class="card"><b id="rPrompt">Are you a shop owner or a worker?</b></div>
    <button type="button" class="btn blue" id="btnOwner" style="padding:26px;font-size:1.35rem" onclick="goRole('owner')">🏪 Shop Owner</button>
    <button type="button" class="btn green" id="btnWorker" style="padding:26px;font-size:1.35rem" onclick="goRole('worker')">👷 Worker</button>
    <div class="grid2">
      <button type="button" class="btn gray" id="btnApps" onclick="go('s-apps');loadApps()">👥 Applicants</button>
      <button type="button" class="btn gray" id="btnAgr" onclick="openAgr(null,null)">🤝 Agreement</button>
    </div>
  </div>

  <!-- Screen 3: Owner Post Job -->
  <div class="scr" id="s-owner">
    <div class="card">
      <b id="oPrompt">Speak role, pay, and city</b>
      <div id="oDraft" style="margin:12px 0"></div>
      <div class="grid2">
        <button type="button" class="btn green" id="btnPub" onclick="pubJob()">✓ Publish</button>
        <button type="button" class="btn gray" onclick="go('s-apps');loadApps()">👥 Applicants</button>
      </div>
    </div>
  </div>

  <!-- Screen 4: Worker Guided Profile -->
  <div class="scr" id="s-worker">
    <div class="card">
      <b id="wQ" style="font-size:1.25rem">1/5: What is your name?</b>
      <div id="wChips" style="margin:12px 0;display:flex;flex-wrap:wrap;gap:8px"></div>
      <div id="wSum"></div>
    </div>
  </div>

  <!-- Screen 5: Worker Job Matches -->
  <div class="scr" id="s-jobs"><div class="card" id="jCard"></div></div>

  <!-- Screen 6: Owner Applicants -->
  <div class="scr" id="s-apps"><div class="card" id="aCard"></div></div>

  <!-- Screen 7: Dual-Acceptance Agreement -->
  <div class="scr" id="s-agr"><div class="card" id="agrCard"></div></div>

  <!-- Screen 8: Final Hired / Worker Confirmed Celebration -->
  <div class="scr" id="s-done">
    <div class="celebrate">
      <div style="font-size:4rem;margin-bottom:10px">🎉🤝🎉</div>
      <h1 id="doneTitle" style="font-size:1.9rem;font-weight:900;margin-bottom:10px">Yay! You are hired!</h1>
      <p id="doneSub" style="font-size:1.1rem;opacity:0.95;margin-bottom:20px"></p>
      <button type="button" class="btn" style="background:#fff;color:#15803d" id="doneBtn" onclick="go('s-role')">🏠 Home</button>
    </div>
  </div>

  <!-- Persistent Bottom Dock -->
  <div class="dock" id="dock" style="display:none">
    <button type="button" class="pill" onclick="say(lastTxt,lastCode,true)" style="font-size:1.2rem">🔊</button>
    <button type="button" class="btn blue" id="mic2" onclick="listenNow()">🎙️ Speak</button>
  </div>
</div>

<script>
var L='en',pL=null,role='worker',scr='s-lang',lastTxt='',lastCode='en-IN',rec=null,step=0;
var prof={name:'Karthik',age:25,exp:'New',skills:['Helper'],area:'Salem'},draft={},jobs=[],jI=0,apps=[],aI=0,agr={s:false,w:false};

var T={
  en:{
    c:'en-IN',n:'English',q:'English, correct?',
    r:'Are you a shop owner or a worker?',
    owner:'🏪 Shop Owner',worker:'👷 Worker',apps:'👥 Applicants',agr:'🤝 Agreement',
    oPrompt:'Speak who you need, pay, and city (e.g. Bakery helper in Salem 600 daily)',
    pub:'✓ Publish',speak:'🎙️ Speak',
    qs:['What is your name?','What is your age?','Do you have experience or are you new?','What skills do you have?','Which city or area do you live in?'],
    newBtn:'🆕 I am New',noSkillBtn:'✅ No skills is OK',
    apply:'✓ Apply',next:'Next ➔',accept:'✓ Accept',decline:'✕ Decline',
    agrTitle:'🤝 Voice Agreement',shopYes:'🏪 Shopkeeper Yes',workerYes:'👷 Worker Yes',
    agrSay:'Voice agreement ready. Both Shopkeeper and Worker say Yes.',
    yayWorker:'Yay! You are hired!',yayOwner:'Yay! You got your worker!',
    home:'🏠 Back to Home'
  },
  ta:{
    c:'ta-IN',n:'தமிழ்',q:'தமிழ், சரியா?',
    r:'நீங்கள் கடை உரிமையாளரா அல்லது தொழிலாளியா?',
    owner:'🏪 கடை உரிமையாளர்',worker:'👷 தொழிலாளி',apps:'👥 விண்ணப்பதாரர்கள்',agr:'🤝 ஒப்பந்தம்',
    oPrompt:'என்ன வேலை, சம்பளம் மற்றும் ஊர் பெயரைச் சொல்லுங்கள்',
    pub:'✓ வெளியிடு',speak:'🎙️ பேசுங்கள்',
    qs:['உங்கள் பெயர் என்ன?','உங்கள் வயது என்ன?','முன் அனுபவம் உள்ளதா அல்லது புதியவரா?','உங்களுக்கு என்ன வேலை தெரியும்?','நீங்கள் எந்த ஊரில் வசிக்கிறீர்கள்?'],
    newBtn:'🆕 நான் புதியவர்',noSkillBtn:'✅ முன் அனுபவம் இல்லை',
    apply:'✓ விண்ணப்பி',next:'அடுத்தது ➔',accept:'✓ ஏற்றுக்கொள்',decline:'✕ வேண்டாம்',
    agrTitle:'🤝 குரல் ஒப்பந்தம்',shopYes:'🏪 உரிமையாளர் சரி',workerYes:'👷 தொழிலாளி சரி',
    agrSay:'ஒப்பந்தம் தயார். கடை உரிமையாளர் மற்றும் தொழிலாளி இருவரும் சரி என்று சொல்லுங்கள்.',
    yayWorker:'வாழ்த்துக்கள்! உங்களுக்கு வேலை கிடைத்துவிட்டது!',yayOwner:'வாழ்த்துக்கள்! உங்களுக்கு தொழிலாளி கிடைத்துவிட்டார்!',
    home:'🏠 முகப்பு பக்கம்'
  },
  hi:{
    c:'hi-IN',n:'हिन्दी',q:'हिन्दी, सही है?',
    r:'क्या आप दुकान मालिक हैं या वर्कर हैं?',
    owner:'🏪 दुकान मालिक',worker:'👷 वर्कर',apps:'👥 आवेदक',agr:'🤝 समझौता',
    oPrompt:'कौन सा काम, वेतन और शहर का नाम बोलें',
    pub:'✓ पोस्ट करें',speak:'🎙️ बोलें',
    qs:['आपका नाम क्या है?','आपकी उम्र क्या है?','क्या आपको अनुभव है या आप नए हैं?','आपको कौन सा काम आता है?','आप किस शहर या इलाके में रहते हैं?'],
    newBtn:'🆕 मैं नया हूँ',noSkillBtn:'✅ कोई अनुभव नहीं',
    apply:'✓ आवेदन करें',next:'अगला ➔',accept:'✓ स्वीकार करें',decline:'✕ अस्वीकार',
    agrTitle:'🤝 वॉयस समझौता',shopYes:'🏪 दुकानदार हाँ',workerYes:'👷 वर्कर हाँ',
    agrSay:'समझौता तैयार है। दुकानदार और वर्कर दोनों हाँ बोलें।',
    yayWorker:'बधाई हो! आपको काम मिल गया है!',yayOwner:'बधाई हो! आपको वर्कर मिल गया है!',
    home:'🏠 होम पर जाएं'
  },
  te:{
    c:'te-IN',n:'తెలుగు',q:'తెలుగు, సరైనదేనా?',
    r:'మీరు షాప్ యజమానా లేదా వర్కరా?',
    owner:'🏪 షాప్ యజమాని',worker:'👷 వర్కర్',apps:'👥 దరఖాస్తుదారులు',agr:'🤝 ఒప్పందం',
    oPrompt:'ఏ పని, జీతం మరియు ఊరు పేరు చెప్పండి',
    pub:'✓ పోస్ట్ చేయండి',speak:'🎙️ మాట్లాడండి',
    qs:['మీ పేరు ఏమిటి?','మీ వయస్సు ఎంత?','మీకు అనుభవం ఉందా లేదా కొత్తవారా?','మీకు ఏ పనులు వచ్చు?','మీరు ఏ ఊరు లేదా ఏరియాలో ఉంటారు?'],
    newBtn:'🆕 నేను కొత్తవాడిని',noSkillBtn:'✅ అనుభవం లేదు',
    apply:'✓ అప్లై',next:'తదుపరి ➔',accept:'✓ అంగీకరించు',decline:'✕ వద్దు',
    agrTitle:'🤝 వాయిస్ ఒప్పందం',shopYes:'🏪 యజమాని అవును',workerYes:'👷 వర్కర్ అవును',
    agrSay:'ఒప్పందం సిద్ధంగా ఉంది. యజమాని మరియు వర్కర్ ఇద్దరూ అవును అని చెప్పండి.',
    yayWorker:'శుభాకాంక్షలు! మీకు ఉద్యోగం వచ్చింది!',yayOwner:'శుభాకాంక్షలు! మీకు వర్కర్ దొరికారు!',
    home:'🏠 హోమ్'
  }
};

function applyLangTexts(){
  var m=T[L];
  document.getElementById('lLbl').innerText=m.n;
  document.getElementById('rPrompt').innerText=m.r;
  document.getElementById('btnOwner').innerText=m.owner;
  document.getElementById('btnWorker').innerText=m.worker;
  document.getElementById('btnApps').innerText=m.apps;
  document.getElementById('btnAgr').innerText=m.agr;
  document.getElementById('oPrompt').innerText=m.oPrompt;
  document.getElementById('btnPub').innerText=m.pub;
  document.getElementById('mic2').innerText=m.speak;
  document.getElementById('doneBtn').innerText=m.home;
}

function go(id){
  scr=id;
  document.querySelectorAll('.scr').forEach(function(e){e.classList.remove('on')});
  document.getElementById(id).classList.add('on');
}

function say(t,c,auto){
  lastTxt=t;lastCode=c||T[L].c;
  var m1=document.getElementById('mic1'),m2=document.getElementById('mic2');
  if(m1)m1.classList.add('speak');if(m2)m2.classList.add('speak');
  var done=function(){if(m1)m1.classList.remove('speak');if(m2)m2.classList.remove('speak');if(auto)listenNow()};
  if(lastCode.indexOf('en')===0 && 'speechSynthesis' in window){
    speechSynthesis.cancel();
    var u=new SpeechSynthesisUtterance(t);u.lang='en-IN';u.onend=done;u.onerror=done;
    speechSynthesis.speak(u);return;
  }
  var a=new Audio('/api/tts?lang='+encodeURIComponent(lastCode)+'&text='+encodeURIComponent(t));
  a.onended=done;a.onerror=done;
  a.play().catch(function(){done()});
}

function startApp(){
  document.getElementById('hero').style.display='none';
  document.getElementById('langBox').style.display='flex';
  document.getElementById('top').style.display='flex';
  say('Which language do you want? Tamil, Hindi, Telugu, or English?','en-IN',true);
}

function openLang(){
  go('s-lang');document.getElementById('hero').style.display='none';
  document.getElementById('langBox').style.display='flex';document.getElementById('dock').style.display='none';
  say('Which language do you want? Tamil, Hindi, Telugu, or English?','en-IN',true);
}

function pickLang(k){
  pL=k;document.getElementById('cBox').style.display='block';
  document.getElementById('cTitle').innerText=T[k].n;document.getElementById('cSub').innerText=T[k].q;
  say(T[k].q,T[k].c,true);
}

function rejectLang(){pL=null;document.getElementById('cBox').style.display='none';say('Which language do you want?','en-IN',true)}

function confirmLang(){
  L=pL||'en';applyLangTexts();
  document.getElementById('dock').style.display='flex';
  go('s-role');say(T[L].r,T[L].c,true);
}

function listenNow(){
  var SR=window.SpeechRecognition||window.webkitSpeechRecognition;if(!SR)return;
  if(!rec){
    rec=new SR();
    rec.onstart=function(){document.getElementById('mic1').classList.add('listen');document.getElementById('mic2').classList.add('listen');document.getElementById('hear').innerText='🎙️ Listening...'};
    rec.onend=function(){document.getElementById('mic1').classList.remove('listen');document.getElementById('mic2').classList.remove('listen')};
    rec.onresult=function(e){var t=e.results[0][0].transcript;document.getElementById('hear').innerText='🗣️ '+t;onVoice(t)};
  }
  rec.lang=(scr==='s-lang'&&!pL)?'en-IN':(scr==='s-lang'&&pL)?T[pL].c:T[L].c;
  try{rec.start()}catch(e){}
}

async function onVoice(t){
  var activeL=(scr==='s-lang'&&pL)?pL:L;
  var r=await fetch('/api/converse',{
    method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({transcript:t,lang:activeL,state:{scr:scr,step:step,prof:prof,draft:draft,role:role}})
  });
  var d=await r.json();
  if(d.prof){prof=Object.assign(prof,d.prof);renderWorkerChips()}
  if(d.draft){draft=Object.assign(draft,d.draft);renderOwnerDraft()}

  if(d.action==='pick_lang'&&d.lang_pick)return pickLang(d.lang_pick);
  if(d.action==='confirm_lang')return confirmLang();
  if(d.action==='open_lang')return openLang();
  if(d.action==='set_role'&&d.role)return goRole(d.role);
  if(d.action==='go'&&d.target){go(d.target);if(d.reply)say(d.reply,T[L].c,true);return}
  if(d.action==='prev_step'){if(step>0)step--;askStep();return}
  if(d.action==='update_draft'){if(d.reply)say(d.reply,T[L].c,true);return}
  if(d.action==='publish_job')return pubJob();
  if(d.action==='save_worker_step')return saveStep(d.value||t);
  if(d.action==='next_job')return nextJob();
  if(d.action==='apply_job')return openAgr(jobs[jI],prof);
  if(d.action==='ask_distance')return say(jobs[jI].distance_km+' km',T[L].c,true);
  if(d.action==='accept_app')return openAgr(jobs[0],apps[aI]);
  if(d.action==='next_app'){aI=(aI+1)%apps.length;return showApp()}
  if(d.action==='agr_shop'){agr.s=true;return showAgr()}
  if(d.action==='agr_worker'){agr.w=true;return showAgr()}
  if(d.action==='agr_next'){if(!agr.s)agr.s=true;else agr.w=true;return showAgr()}
  if(d.reply)say(d.reply,T[L].c,true);
}

function goRole(r){
  role=r;
  if(r==='owner'){go('s-owner');say(T[L].oPrompt,T[L].c,true)}
  else{go('s-worker');step=0;askStep()}
}

function renderOwnerDraft(){
  document.getElementById('oDraft').innerHTML='<span class="chip">'+(draft.role_en||'Helper')+'</span><span class="chip">₹'+(draft.pay_amount||0)+'</span><span class="chip">'+(draft.area||'')+'</span>';
}

async function pubJob(){
  await fetch('/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({draft:draft,owner_lang:L})});
  go('s-apps');loadApps();
}

function askStep(){
  var m=T[L];
  document.getElementById('wQ').innerText=(step+1)+'/5: '+m.qs[step];
  var c=document.getElementById('wChips');
  if(step===2)c.innerHTML='<button class="pill" onclick="saveStep(\'New\')">'+m.newBtn+'</button>';
  else if(step===3)c.innerHTML='<button class="pill" onclick="saveStep(\'No skills\')">'+m.noSkillBtn+'</button>';
  else if(step===4)c.innerHTML=['Salem','Coimbatore','Madurai','Trichy','T. Nagar','Porur','Velachery','Anna Nagar'].map(function(city){
    return '<button class="pill" onclick="saveStep(\''+city+'\')">📍 '+city+'</button>';
  }).join('');
  else c.innerHTML='';
  say(m.qs[step],m.c,true);
}

function renderWorkerChips(){
  document.getElementById('wSum').innerHTML='<span class="chip">'+prof.name+'</span><span class="chip">'+prof.age+'</span><span class="chip">'+prof.exp+'</span><span class="chip">'+prof.area+'</span>';
}

function saveStep(v){
  if(step===0)prof.name=v;
  if(step===1)prof.age=parseInt(v)||25;
  if(step===2)prof.exp=v;
  if(step===3)prof.skills=[v];
  if(step===4)prof.area=v;
  renderWorkerChips();
  if(step<4){step++;askStep()}else{loadJobs()}
}

async function loadJobs(){
  var r=await fetch('/api/jobs?area='+encodeURIComponent(prof.area));
  var d=await r.json();jobs=d.jobs;jI=0;go('s-jobs');showJob();
}

function showJob(){
  var j=jobs[jI],m=T[L];
  var rTitle=(j.role&&j.role[L])||j.role_en||'Shop Helper';
  var warn=j.scam_flags&&j.scam_flags.length?'<div style="background:#dc2626;color:#fff;padding:8px;border-radius:8px;margin-bottom:8px;font-weight:800">🚨 '+j.scam_flags[0]+'</div>':'';
  document.getElementById('jCard').innerHTML=warn+'<h3>'+rTitle+'</h3><p>'+j.shop_name+'</p><div style="margin:10px 0"><span class="chip">₹'+j.pay_amount+'/'+j.pay_type+'</span><span class="chip">📍 '+j.area+' ('+j.distance_km+' km)</span></div><div class="grid2"><button class="btn green" onclick="openAgr(jobs[jI],prof)">'+m.apply+'</button><button class="btn blue" onclick="nextJob()">'+m.next+'</button></div>';
  say((warn?'Warning! '+j.scam_flags[0]+'. ':'')+rTitle+', '+j.area+', ₹'+j.pay_amount,m.c,true);
}

function nextJob(){jI=(jI+1)%jobs.length;showJob()}

async function loadApps(){
  var r=await fetch('/api/applicants');var d=await r.json();apps=d.applicants;aI=0;showApp();
}

function showApp(){
  var w=apps[aI],m=T[L];
  document.getElementById('aCard').innerHTML='<h3>👷 '+w.name+' ('+w.age+')</h3><p>'+w.experience+' • '+w.area+' ('+w.distance_km+' km)</p><div class="grid2" style="margin-top:12px"><button class="btn green" onclick="openAgr(jobs[0],apps[aI])">'+m.accept+'</button><button class="btn red" onclick="aI=(aI+1)%apps.length;showApp()">'+m.decline+'</button></div>';
  say(w.name+', '+w.experience+', '+w.area,m.c,true);
}

function openAgr(j,w){
  agr={s:false,w:false,j:j||jobs[0],wkr:w||prof};
  go('s-agr');showAgr();
  say(T[L].agrSay,T[L].c,true);
}

function showAgr(){
  var m=T[L];
  var rTitle=(agr.j.role&&agr.j.role[L])||agr.j.role_en||'Shop Helper';
  document.getElementById('agrCard').innerHTML='<h3>'+m.agrTitle+'</h3><p>'+rTitle+' • ₹'+agr.j.pay_amount+' • '+agr.j.area+'</p><div class="grid2" style="margin:12px 0"><div class="chip">🏪 '+(agr.s?'✅':'⏳')+'</div><div class="chip">👷 '+(agr.w?'✅':'⏳')+'</div></div><div class="grid2"><button class="btn green" onclick="agr.s=true;showAgr()">'+m.shopYes+'</button><button class="btn blue" onclick="agr.w=true;showAgr()">'+m.workerYes+'</button></div>';

  if(agr.s && agr.w){
    var msg=(role==='owner')?m.yayOwner:m.yayWorker;
    document.getElementById('doneTitle').innerText=msg;
    document.getElementById('doneSub').innerText=rTitle+' • ₹'+agr.j.pay_amount+' • '+agr.j.area;
    setTimeout(function(){go('s-done');say(msg,m.c,false)},400);
  }
}

fetch('/api/jobs').then(function(r){return r.json()}).then(function(d){jobs=d.jobs});
</script>
</body>
</html>"""

@app.route("/")
def index():
    return HTML_UI

@app.route("/api/jobs", methods=["GET"])
def get_jobs():
    area = request.args.get("area", "Salem")
    out = []
    for j in JOBS_DB:
        item = dict(j)
        item["distance_km"] = calc_distance_km(area, j["area"])
        out.append(item)
    out.sort(key=lambda x: x["distance_km"])
    return jsonify({"jobs": out})

@app.route("/api/jobs", methods=["POST"])
def create_job():
    b = request.get_json(force=True)
    d = b.get("draft", {})
    r_en = d.get("role_en") or "Shop Helper"
    j = {"id": len(JOBS_DB) + 101, "role": {"en": r_en, "ta": r_en, "hi": r_en, "te": r_en}, "role_en": r_en, "workers_needed": 1, "pay_amount": d.get("pay_amount") or 600, "pay_type": d.get("pay_type") or "daily", "area": d.get("area") or "Salem", "shop_name": "My Shop", "owner_lang": b.get("owner_lang", "ta"), "scam_flags": []}
    JOBS_DB.insert(0, j)
    return jsonify({"job": j})

@app.route("/api/applicants", methods=["GET"])
def get_applicants():
    area = request.args.get("area", "Salem")
    out = []
    for w in WORKERS_DB:
        item = dict(w)
        item["distance_km"] = calc_distance_km(area, w["area"])
        out.append(item)
    return jsonify({"applicants": out})

@app.route("/api/tts")
def tts_audio():
    text = request.args.get("text", "").strip()
    lang = request.args.get("lang", "en").split("-")[0]
    if lang not in ["ta", "hi", "te", "en"]:
        lang = "en"
    if not text:
        return ("", 204)
    try:
        from gtts import gTTS
        mp3_fp = io.BytesIO()
        gTTS(text=text, lang=lang).write_to_fp(mp3_fp)
        mp3_fp.seek(0)
        return send_file(mp3_fp, mimetype="audio/mpeg")
    except Exception:
        return ("", 204)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 3000)), debug=False)