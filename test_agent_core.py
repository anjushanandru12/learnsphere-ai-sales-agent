import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_core import classify, ingest_leads, handle_message, decide_followups

def test_opt_out_classification():
    assert classify("Please stop contacting me")[0] == "opt_out"

def test_discount_classification():
    assert classify("Can I get 40% discount?")[0] == "discount_request"

def test_opt_out_is_honoured():
    state = ingest_leads({})
    reply = handle_message(state, "L1", "Please stop contacting me")
    assert state["L1"]["opted_out"] is True
    assert state["L1"]["consent"] is False
    assert "not contact" in reply.lower()

def test_discount_escalates():
    state = ingest_leads({})
    handle_message(state, "L3", "Give me 40% discount")
    assert state["L3"]["status"] == "escalated_to_human"

def test_no_consent_not_followed_up():
    state = ingest_leads({})
    queue = decide_followups(state)
    assert all(item["lead"] != "L7" for item in queue)
