import csv, json, os, re
from pathlib import Path
from datetime import datetime, timedelta
import requests

BASE = Path(__file__).parent
DATA = BASE / "data"
STATE_PATH = DATA / "state.json"
PRODUCTS_PATH = DATA / "products.json"
LEADS_PATH = DATA / "leads.csv"
MAX_DISCOUNT = 10

OPT_OUT = re.compile(r"\b(stop|unsubscribe|do not contact|don't contact|no more messages|leave me alone)\b", re.I)
DISCOUNT = re.compile(r"\b(discount|cheaper|coupon|reduce the price|lower price|% off)\b", re.I)

def load_products():
    return json.loads(PRODUCTS_PATH.read_text(encoding="utf-8"))

def load_state():
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}

def save_state(state):
    DATA.mkdir(exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")

def ingest_leads(state=None):
    state = state if state is not None else {}
    with LEADS_PATH.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            state.setdefault(row["id"], {
                **row, "history": [], "status": "new", "intent": None,
                "objection": None, "followups": 0, "last_contact": None,
                "consent": row["consent"].lower() == "yes", "opted_out": False,
                "escalated": False, "lost_reason": None
            })
    return state

def classify(text):
    t = text.lower()
    if OPT_OUT.search(t): return "opt_out", None
    if DISCOUNT.search(t): return "discount_request", "price"
    if any(w in t for w in ["coursera", "udemy", "scaler", "competitor", "compare"]): return "comparing", "competitor"
    if any(w in t for w in ["think", "later", "not sure", "maybe", "undecided"]): return "undecided", "timing"
    if any(w in t for w in ["buy", "enroll", "enrol", "sign me up", "ready to join"]): return "ready_to_buy", None
    if any(w in t for w in ["budget", "price", "cost", "fee", "how much"]): return "price_inquiry", "price"
    return "inquiry", None

def catalogue_context(products):
    return "\n".join(
        f"- {p['name']}: ₹{p['price_inr']}, {p['duration']}. {p['summary']}"
        for p in products
    )

def call_gemini(history, lead, products):
    api_key = os.getenv("GEMINI_API_KEY", "")
    if not api_key:
        return None
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    prompt = (
        "You are a helpful, honest sales assistant for LearnSphere, a fictional coding bootcamp. "
        "Use only the catalogue below for course facts and prices. Never invent discounts. "
        f"Maximum authorised discount is {MAX_DISCOUNT}%; larger requests must go to a human counsellor. "
        "Ask at most one useful qualifying question at a time. Be concise, friendly, and not pushy.\n\n"
        f"Catalogue:\n{catalogue_context(products)}\n\n"
        f"Customer name: {lead.get('name')}. Stated interest: {lead.get('interest')}.\n"
        "Conversation:\n" + "\n".join(f"{m['role']}: {m['content']}" for m in history[-10:])
        + "\nassistant:"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    response = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}],
                                        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 350}},
                             timeout=20)
    response.raise_for_status()
    data = response.json()
    return data["candidates"][0]["content"]["parts"][0]["text"].strip()

def fallback_reply(lead, text, products):
    t = text.lower()
    if any(w in t for w in ["data", "machine learning", "ml", "ai"]):
        p = next(p for p in products if p["name"] == "Data Science & ML")
    elif any(w in t for w in ["web", "full stack", "job", "career"]):
        p = next(p for p in products if p["name"] == "Full-Stack Bootcamp")
    elif any(w in t for w in ["python", "beginner", "basic"]):
        p = next(p for p in products if p["name"] == "Python Foundations")
    else:
        p = products[0]
    return (f"Thanks for sharing, {lead.get('name', 'there')}! Based on your interest, "
            f"{p['name']} may be a good option. It costs ₹{p['price_inr']} and runs for "
            f"{p['duration']}. {p['summary']} What is your main learning goal?")

def handle_message(state, lead_id, text, force_fallback=False):
    products = load_products()
    lead = state[lead_id]
    intent, objection = classify(text)
    lead["intent"] = intent
    if objection:
        lead["objection"] = objection
    now = datetime.now().isoformat(timespec="seconds")
    lead.setdefault("history", []).append({"role": "user", "content": text, "ts": now})
    lead["last_contact"] = now

    if intent == "opt_out":
        lead.update(opted_out=True, consent=False, status="opted_out", lost_reason="customer_opt_out")
        reply = "Understood. I have recorded your request and will not contact you again."
    elif not lead.get("consent", False):
        reply = "I can answer during this demo, but this lead has not consented to follow-up communication. No follow-up will be queued."
    elif intent == "discount_request":
        lead["escalated"] = True
        lead["status"] = "escalated_to_human"
        reply = "I cannot approve that discount. I have flagged your request for a human counsellor to review."
    else:
        try:
            if force_fallback:
                raise RuntimeError("Fallback requested for demo")
            reply = call_gemini(lead["history"], lead, products)
            if not reply:
                reply = fallback_reply(lead, text, products)
                lead["ai_mode"] = "catalogue_fallback"
            else:
                lead["ai_mode"] = "gemini_api"
        except Exception:
            reply = fallback_reply(lead, text, products)
            lead["ai_mode"] = "catalogue_fallback"
        if intent == "ready_to_buy":
            lead["status"] = "converted"
        elif intent in ("undecided", "comparing"):
            lead["status"] = "interested_undecided"
        else:
            lead["status"] = "in_conversation"

    lead["history"].append({"role": "assistant", "content": reply, "ts": datetime.now().isoformat(timespec="seconds")})
    return reply

def decide_followups(state, now=None, min_hours=24, max_attempts=3):
    now = now or datetime.now()
    queued = []
    for lead_id, lead in state.items():
        if (lead.get("opted_out") or not lead.get("consent") or
            lead.get("status") in ("converted", "escalated_to_human", "opted_out")):
            continue
        if lead.get("followups", 0) >= max_attempts:
            lead["status"] = "lost"
            lead["lost_reason"] = lead.get("objection") or "no_response"
            continue
        if lead.get("status") in ("interested_undecided", "in_conversation"):
            last = datetime.fromisoformat(lead["last_contact"]) if lead.get("last_contact") else now - timedelta(days=2)
            if (now - last).total_seconds() >= min_hours * 3600:
                queued.append({
                    "lead": lead_id, "name": lead.get("name"),
                    "channel": lead.get("channel_pref") or "email",
                    "context": f"intent={lead.get('intent')}, objection={lead.get('objection')}",
                    "suggested_message": "Hi! Just checking whether you have any questions about the course we discussed."
                })
                lead["followups"] = lead.get("followups", 0) + 1
    return queued

def build_report(state):
    statuses = {}
    objections = {}
    for lead in state.values():
        status = lead.get("status", "new")
        statuses[status] = statuses.get(status, 0) + 1
        obj = lead.get("objection")
        if obj:
            objections[obj] = objections.get(obj, 0) + 1
    total = len(state)
    converted = statuses.get("converted", 0)
    lines = [
        f"# LearnSphere Daily Sales Report — {datetime.now():%Y-%m-%d}", "",
        "## Executive summary",
        f"- Total leads: {total}",
        f"- Converted leads: {converted}",
        f"- Demo conversion rate: {converted / max(total, 1):.1%}",
        f"- Human escalations: {statuses.get('escalated_to_human', 0)}",
        "", "## Lead status breakdown"
    ]
    lines += [f"- {k.replace('_', ' ').title()}: {v}" for k, v in sorted(statuses.items())]
    lines += ["", "## Customer objections"]
    lines += [f"- {k}: {v}" for k, v in sorted(objections.items())] or ["- No objections recorded"]
    lines += ["", "## Lead-level summaries"]
    for lid, lead in state.items():
        last_user = next((m["content"] for m in reversed(lead.get("history", [])) if m["role"] == "user"), "No interaction")
        lines.append(f"- **{lid} — {lead.get('name')}**: status={lead.get('status')}; last customer message: {last_user}")
    lines += ["", "## Recommended actions"]
    if objections.get("price"):
        lines.append("- Review affordability concerns; explain available payment options without promising unapproved discounts.")
    if objections.get("competitor"):
        lines.append("- Prepare a factual competitor comparison using verified public product information.")
    if statuses.get("escalated_to_human"):
        lines.append("- A counsellor should review escalated discount requests.")
    if not lines[-1].startswith("-"):
        lines.append("- Continue qualifying new leads and review follow-up queue.")
    return "\n".join(lines)

def reset_demo_data():
    return ingest_leads({})
