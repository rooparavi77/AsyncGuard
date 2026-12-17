# TempAuth (Temporal Authorization Testing)

TempAuth is a cybersecurity research prototype for testing and analyzing temporal authorization controls—such as time-bounded access grants, token/session expiration, asynchronous revocation, and time-of-check to time-of-use (TOCTOU) or race-window behaviors—built on **FastAPI**, **Celery**, and **Redis**.

> **Current Status (Stage 1):** Project scaffolding only. Directory layout, initial dependencies, environment template, and documentation are in place; application logic has not been implemented yet.

## Project Structure

```text
TempAuth/
├── app/
│   ├── __init__.py
│   ├── models/          # Domain and persistence models
│   ├── routes/          # FastAPI route handlers
│   ├── schemas/         # Pydantic request/response schemas
│   ├── security/        # Temporal authorization and security primitives
│   ├── services/        # Core business and authorization logic
│   └── tasks/           # Celery tasks and worker setup
├── dashboard/           # Research dashboard UI/assets
├── experiments/         # Temporal authorization test scripts and experiment logs
├── tests/               # Automated test suite
├── .env.example         # Example environment configuration
├── .gitignore           # Git ignore rules
├── README.md            # Project overview and setup guide
└── requirements.txt     # Initial Python dependencies
```

## Prerequisites

- Python 3.11+
- A running **Redis** instance (local server, WSL, or Docker)

## Setup

1. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. Create your local environment file:

   ```powershell
   Copy-Item .env.example .env
   ```

4. Ensure Redis is running on the URL configured in `.env` (default: `redis://localhost:6379/0`).

## Running the Project (Once Stage 2 Entrypoints Are Added)

Because Stage 1 includes only the project skeleton and no application logic yet, the commands below apply once the FastAPI app (`app/main.py`) and Celery app (`app/tasks/celery_app.py`) are implemented in subsequent stages:

- **Start the FastAPI server:**
  ```powershell
  uvicorn app.main:app --reload
  ```
- **Start the Celery worker (in a separate terminal):**
  ```powershell
  celery -A app.tasks.celery_app worker --loglevel=info
  ```
  *(On Windows, add `--pool=solo` if needed by your Celery version.)*
- **Run tests:**
  ```powershell
  pytest
  ```
