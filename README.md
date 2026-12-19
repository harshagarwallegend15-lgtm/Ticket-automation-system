# AI Support Ticket Automation (Full-Stack FastAPI + Frontend)

Complete real-time support ticket automation system built on your LangChain + Groq workflow.

## Project Structure

```text
support-ticket-app/
├── api.py                   # FastAPI backend (serves API + frontend)
├── app.py                   # Original CLI batch runner (still works)
├── requirements.txt         # Combined dependencies
├── .env.example             # Copy to .env and fill keys
├── data/
│   └── support_tickets.json
├── frontend/
│   └── index.html           # 1-click web console with live 5-stage tracker
├── prompts/
│   ├── case_analysis_prompt.txt
│   ├── classification_prompt.txt
│   ├── resolution_prompt.txt
│   └── response_prompt.txt
└── src/
    ├── __init__.py
    ├── chains.py            # LangChain triage, router, resolution & response chains
    ├── email_service.py     # HTML + plain-text SMTP email sender
    ├── llm.py               # Groq LLM setup (GROQ_MODEL typo fixed)
    ├── schemas.py           # Pydantic schemas (TicketResult, etc.)
    └── workflow.py          # End-to-end process_ticket pipeline
```

## Run Locally

1. Install packages:
   ```bash
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and fill in:
   - `GROQ_API_KEY`
   - `SMTP_USER` and `SMTP_PASSWORD` (for Gmail, create a 16-character App Password at https://myaccount.google.com/apppasswords)
3. Start the server:
   ```bash
   uvicorn api:app --reload
   ```
4. Open **http://127.0.0.1:8000** (or Swagger docs at **http://127.0.0.1:8000/docs**).
