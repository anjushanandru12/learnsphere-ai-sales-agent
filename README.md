LearnSphere — AI Sales Agent

AI-powered sales agent demo for the CredResolve Forward Deployed Software Engineer (FDSE) assignment.

Live Demo: https://ttyocqxrbzq5wv7iiy6o46.streamlit.app/

GitHub Repository: https://github.com/anjushanandru12/learnsphere-ai-sales-agent

1. Project Overview

LearnSphere is a fictional online coding bootcamp. This application helps potential students explore courses, get recommendations, ask questions, and receive follow-up support.

The project uses synthetic customer data for demonstration purposes.

2. Features

Customer chat

Course recommendations

Customer intent detection

Objection handling

Consent and opt-out checks

Human escalation for discount requests

Lead management

Follow-up planning

Sales dashboard

Daily management reports

3. Technology Used

Python

Streamlit

Google Gemini 2.5 Flash (optional)

JSON

CSV

Pytest

4. System Architecture

Synthetic Leads → Consent Checks → Intent Detection → AI Response → Safety Checks → Lead Memory → Follow-up Planning → Reports

5. Project Structure

learnsphere-ai-sales-agent/

app.py

agent_core.py

requirements.txt

README.md

.env.example

.gitignore

test_agent_core.py

data/

products.json

leads.csv

6. Installation

Clone the repository:

git clone https://github.com/anjushanandru12/learnsphere-ai-sales-agent.git

Open the project folder:

cd learnsphere-ai-sales-agent

Create a virtual environment:

python -m venv .venv

Activate it on Windows:

.venv\Scripts\activate

Install dependencies:

pip install -r requirements.txt

Run the application:

streamlit run app.py

7. AI Model

The application optionally supports Google Gemini 2.5 Flash using the GEMINI_API_KEY environment variable.

If the API key is missing or the API request fails, a deterministic fallback response is used.

Never upload a real API key to GitHub.

8. Evaluation Scenarios

Python course enquiry

Undecided customer

Competitor comparison

Discount request

Returning customer

Incomplete course requirements

Customer opt-out request

9. Safety and Limitations

Only synthetic demo leads are used.

Consent and opt-out preferences are checked.

Discount requests are escalated to a human counsellor.

Maximum authorised discount is 10%.

Follow-ups are queued only.

No real WhatsApp, SMS, or email messages are sent.

No production scheduler, CRM, or payment integration is included.

This is a demonstration prototype, not a production-ready system.

10. Conclusion

LearnSphere demonstrates an AI-assisted sales workflow with customer conversations, course recommendations, lead management, follow-ups, human escalation, and reporting.
