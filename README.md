# THE GRAND FEAST

**One Destination. Every Craving.**

A full-stack Python-powered Restaurant Website & Management System built with **FastAPI**, **Pydantic v2**, **Jinja2**, **Bootstrap 5**, and **Server-Side JSON File Storage** (strictly no database).

---

## Project Status

Currently at **Phase 1: Project Foundation and Architecture**.

- [x] Phase 1: Project Foundation and Architecture
- [ ] Phase 2: Brand and Frontend
- [ ] Phase 3: JSON Storage Engine
- [ ] Phase 4: Customer Authentication
- [ ] Phase 5: Menu and Content Management
- [ ] Phase 6: Cart and Checkout
- [ ] Phase 7: Order and Payment System
- [ ] Phase 8: Complete Admin Panel
- [ ] Phase 9: Inventory and Kitchen
- [ ] Phase 10: Delivery and Notifications
- [ ] Phase 11: Reports and Analytics
- [ ] Phase 12: Security and Complete QA
- [ ] Phase 13: Production Release

---

## Technology Stack

- **Backend:** Python 3.12+, FastAPI, Pydantic v2, Uvicorn, Jinja2, Python Multipart
- **Frontend:** HTML5, CSS3, JavaScript ES6+, Bootstrap 5, Bootstrap Icons, Jinja2 Templates
- **Storage:** Server-side JSON files with repository abstractions, file locking, atomic writes, and backup/recovery (strictly no SQL or NoSQL database)
- **Testing & Quality:** Pytest, HTTPX, Ruff

---

## Project Structure

```text
THE-GRAND-FEAST/
├── app/
│   ├── main.py                # FastAPI application factory & lifespan
│   ├── config.py              # Pydantic settings & directory initialization
│   ├── dependencies.py        # Shared FastAPI dependencies
│   ├── core/                  # Security, permissions, exceptions, middleware, logging
│   ├── storage/               # JSON storage engine & repositories (Phase 3)
│   ├── models/                # Domain models
│   ├── schemas/               # Pydantic request/response schemas
│   ├── services/              # Business logic services
│   ├── api/                   # Modular API routers (health, customer, admin, orders, etc.)
│   ├── templates/             # Jinja2 HTML templates
│   └── static/                # Public static assets (CSS, JS, images, icons, uploads)
├── data/                      # Server-side JSON storage (NEVER exposed publicly)
├── tests/                     # Automated Pytest suite
├── scripts/                   # Utility & maintenance scripts
├── requirements.txt           # Pinned Python dependencies
├── .env.example               # Environment configuration template
├── run.py                     # Uvicorn startup entrypoint
└── LICENSE
```

---

## Setup & Installation

### 1. Create and Activate Virtual Environment

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env` and update values as needed (especially `SECRET_KEY` for non-development environments):

```bash
cp .env.example .env
```

---

## Running the Application

```bash
python run.py
```

Or directly via Uvicorn:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Available endpoints in Phase 1:

- Root info: `http://127.0.0.1:8000/`
- Health check: `http://127.0.0.1:8000/health` and `http://127.0.0.1:8000/api/health`
- OpenAPI docs (debug mode): `http://127.0.0.1:8000/docs`

---

## Running Tests & Linting

```bash
pytest -v
ruff check .
```

---

## Storage & Security Notes

- **No Database:** All business records are stored in server-side JSON files under `data/`.
- **Private Data Protection:** The `data/` directory and `.env` are never mounted or exposed via public static routes.
- **Secrets:** Never commit `.env`, credentials, or private backups to version control.
