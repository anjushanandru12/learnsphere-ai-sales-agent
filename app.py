import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path
import json, os, re, time

from agent_core import (
    load_products, load_state, save_state, ingest_leads, handle_message,
    decide_followups, build_report, reset_demo_data
)

ROOT = Path(__file__).parent
st.set_page_config(page_title="LearnSphere AI Sales Agent", page_icon="🤖", layout="wide")

PRODUCTS = load_products()
if "sales_state" not in st.session_state:
    st.session_state.sales_state = ingest_leads(load_state())
if "active_lead" not in st.session_state:
    st.session_state.active_lead = "L1"

def persist():
    save_state(st.session_state.sales_state)

st.title("🤖 LearnSphere — AI Sales Agent")
st.caption("CredResolve FDSE assignment demo | Online coding bootcamp")

with st.sidebar:
    st.header("Navigation")
    page = st.radio("Open", ["Customer chat", "Lead management", "Follow-ups", "Reports & analytics", "About the system"])
    st.divider()
    st.subheader("Demo controls")
    if st.button("Reset demo data", use_container_width=True):
        st.session_state.sales_state = reset_demo_data()
        persist()
        st.rerun()
    st.caption("Synthetic demo leads only. No real customer messages are sent.")

state = st.session_state.sales_state

if page == "Customer chat":
    st.subheader("Customer conversation")
    leads = list(state.keys())
    names = {lid: f"{state[lid]['name']} ({lid})" for lid in leads}
    selected = st.selectbox(
        "Choose a demo customer",
        leads,
        index=leads.index(st.session_state.active_lead) if st.session_state.active_lead in leads else 0,
        format_func=lambda x: names[x]
    )
    st.session_state.active_lead = selected
    lead = state[selected]

    c1, c2, c3 = st.columns(3)
    c1.metric("Lead status", lead.get("status", "new").replace("_", " ").title())
    c2.metric("Interest", lead.get("interest", "Not specified").title())
    c3.metric("Consent", "Yes" if lead.get("consent") else "No")

    if not lead.get("consent") or lead.get("opted_out"):
        st.warning("This lead has not consented to contact or has opted out. The agent will not send follow-ups.")
    if lead.get("history"):
        for item in lead["history"]:
            with st.chat_message("user" if item["role"] == "user" else "assistant"):
                st.write(item["content"])
    else:
        st.info("No conversation yet. Send a message below to start the demo.")

    prompt = st.chat_input("Ask about a course, price, discount, or comparison...")
    if prompt:
        answer = handle_message(state, selected, prompt)
        persist()
        st.rerun()

    with st.expander("Product catalogue"):
        st.dataframe(pd.DataFrame(PRODUCTS), use_container_width=True, hide_index=True)

elif page == "Lead management":
    st.subheader("Lead management")
    rows = []
    for lid, lead in state.items():
        rows.append({
            "Lead ID": lid, "Name": lead.get("name"), "Interest": lead.get("interest"),
            "Channel": lead.get("channel_pref"), "Consent": lead.get("consent"),
            "Status": lead.get("status"), "Intent": lead.get("intent") or "-",
            "Objection": lead.get("objection") or "-", "Follow-ups": lead.get("followups", 0)
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.markdown("#### Add a synthetic demo lead")
    with st.form("add_lead"):
        name = st.text_input("Customer name")
        interest = st.text_input("Course interest", placeholder="Python, data science, web development...")
        channel = st.selectbox("Preferred channel", ["email", "whatsapp", "sms"])
        consent = st.checkbox("Customer has explicitly consented to follow-up")
        submitted = st.form_submit_button("Add lead")
        if submitted:
            if not name.strip():
                st.error("Enter a customer name.")
            else:
                new_id = "L" + str(max([int(k[1:]) for k in state if k.startswith("L") and k[1:].isdigit()] + [0]) + 1)
                state[new_id] = {
                    "id": new_id, "name": name.strip(), "interest": interest.strip() or "general",
                    "channel_pref": channel, "consent": consent, "opted_out": False,
                    "history": [], "status": "new", "intent": None, "objection": None,
                    "followups": 0, "last_contact": None, "escalated": False, "lost_reason": None
                }
                persist()
                st.success(f"Added {name} as {new_id}.")
                st.rerun()

elif page == "Follow-ups":
    st.subheader("Autonomous follow-up planner")
    st.write("The planner decides which consented leads are eligible for a follow-up. Messages are queued for demonstration; this app does not send WhatsApp, SMS, or email.")
    col1, col2 = st.columns(2)
    with col1:
        hours = st.number_input("Minimum hours since last contact", min_value=1, max_value=168, value=24)
    with col2:
        attempts = st.number_input("Maximum follow-up attempts", min_value=1, max_value=10, value=3)
    if st.button("Evaluate follow-ups", type="primary"):
        queue = decide_followups(state, now=datetime.now() + timedelta(days=2), min_hours=int(hours), max_attempts=int(attempts))
        st.session_state.followup_queue = queue
        persist()
    queue = st.session_state.get("followup_queue", [])
    if queue:
        st.success(f"{len(queue)} follow-up(s) queued.")
        st.dataframe(pd.DataFrame(queue), use_container_width=True, hide_index=True)
    else:
        st.info("No follow-ups queued yet. Click Evaluate follow-ups to run the policy.")
    st.caption("Policy: respect consent and opt-outs; stop after conversion/escalation; maximum attempts are configurable.")

elif page == "Reports & analytics":
    st.subheader("Sales dashboard")
    total = len(state)
    statuses = [x.get("status", "new") for x in state.values()]
    converted = statuses.count("converted")
    interested = sum(x in ("interested_undecided", "in_conversation") for x in statuses)
    escalated = statuses.count("escalated_to_human")
    a, b, c, d = st.columns(4)
    a.metric("Total leads", total)
    b.metric("Converted", converted)
    c.metric("Interested / active", interested)
    d.metric("Human escalations", escalated)

    funnel = pd.Series(statuses).value_counts().rename_axis("Status").reset_index(name="Leads")
    left, right = st.columns(2)
    with left:
        st.markdown("#### Lead status funnel")
        st.bar_chart(funnel.set_index("Status"))
    with right:
        st.markdown("#### Objections")
        objections = pd.Series([x.get("objection") or "None" for x in state.values()]).value_counts()
        st.bar_chart(objections)

    report = build_report(state)
    st.markdown("#### Daily management report")
    st.markdown(report)
    st.download_button("Download report (.md)", report, file_name=f"sales_report_{datetime.now():%Y%m%d}.md", mime="text/markdown")

elif page == "About the system":
    st.subheader("System architecture")
    st.code(
        "Synthetic leads (CSV)\\n"
        "       ↓\\n"
        "Consent & opt-out checks\\n"
        "       ↓\\n"
        "Intent / objection classification\\n"
        "       ↓\\n"
        "Gemini API (optional) + catalogue grounding\\n"
        "       ↓\\n"
        "Output guardrails & fallback response\\n"
        "       ↓\\n"
        "Persistent lead memory (JSON)\\n"
        "       ↓\\n"
        "Follow-up policy + management report",
        language="text"
    )
    st.markdown("""
**Business:** LearnSphere, a fictional online coding bootcamp.

**Target customers:** Beginners, college students, and job seekers exploring programming, full-stack development, and data science courses.

**Conversion:** A customer confirms they want to enrol or requests a counsellor callback.

**AI model:** Gemini 2.5 Flash can be enabled with `GEMINI_API_KEY`. If no key is configured or the API fails, a deterministic catalogue-based fallback keeps the demo usable.

**Safety and reliability:** The app uses synthetic leads, respects consent and opt-outs, limits authorised discounts to 10%, and escalates discount requests to a human.

**Limitations:** Follow-ups are queued only; no real messaging is sent. The demo does not include a production scheduler, payment integration, or CRM integration.
""")
    st.markdown("#### Evaluation scenarios to try")
    st.markdown("""
- Interested but undecided: “I like it but need to think.”
- Competitor comparison: “How is this different from Coursera?”
- Unauthorised discount: “Give me 40% off.”
- Returning customer: send another message in the same lead conversation.
- Incomplete requirements: “I want to learn AI.”
- Model failure: remove/disable the API key and continue using fallback.
- Opt-out: “Please stop contacting me.”
""")

persist()
