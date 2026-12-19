# Debate AI

<div align="center">

**A multi-agent AI debate platform that combines multiple model perspectives into a structured, reviewed answer.**

[Features](#features) · [Architecture](#architecture) · [Getting Started](#getting-started) · [Configuration](#configuration) · [API](#api) · [Tech Stack](#tech-stack)

</div>

---

Debate AI sends a question to multiple AI providers, runs debate rounds, synthesizes their responses, and uses a reviewer agent to check the result for bugs or inconsistencies. It includes authentication, encrypted conversation storage, projects, chat history, BYOK API keys, and a responsive browser interface.

## Features

- **Multi-agent debates** — Gemini, ChatGPT, Claude, Groq, and optional user-provided provider keys
- **Consensus answers** — combines independent responses into a final answer
- **Codex review** — checks the result for bugs with configurable retries
- **Conversation memory** — persistent sessions, history, and project organization
- **Authentication** — account registration, login, password reset, and JWT sessions
- **Bring Your Own Keys** — users can store and manage provider API keys
- **Encrypted storage** — conversation content and user keys are handled securely
- **Two frontend options** — vanilla HTML/CSS/JavaScript or Next.js/React
- **REST API** — FastAPI endpoints for the web UI and integrations

## Architecture

```text
Browser / Next.js Frontend
              |
              v
       FastAPI REST API
              |
              v
      Debate Orchestrator
       /       |       \
  Gemini   ChatGPT   Claude
       \       |       /
            Codex Review
              |
              v
      PostgreSQL + Memory
```

### Repository layout

| Path | Purpose |
|---|---|
| `backend/src/app.py` | FastAPI application, REST routes, and static frontend mounting |
| `backend/src/main.py` | Terminal-based interactive CLI |
| `backend/src/agents/` | Provider integrations |
| `backend/src/core/` | Debate orchestration, rounds, compression, and consensus |
| `backend/src/memory/` | PostgreSQL conversation store and context management |
| `backend/src/security/` | Authentication, encryption, and input sanitization |
| `frontend/` | Vanilla HTML, CSS, and JavaScript interface |
| `next-frontend/` | Optional Next.js/React interface |
| `start_web.bat` | Windows launcher for the FastAPI server and vanilla frontend |

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, Uvicorn
- **AI providers:** Google Gemini, OpenAI, Anthropic Claude, Groq
- **Database:** PostgreSQL with asyncpg
- **Security:** bcrypt, PyJWT, Fernet encryption
- **Vanilla frontend:** HTML, CSS, JavaScript
- **Next.js frontend:** Next.js 16, React 19, TypeScript, Zustand

## Getting Started

### Prerequisites

- Python 3.11 or newer
- PostgreSQL
- Node.js 18 or newer (optional, only for `next-frontend`)
- API keys for at least one supported AI provider

### 1. Clone the repository

```bat
git clone https://github.com/Ayushkp17/Debate-AI.git
cd Debate-AI
```

### 2. Create a virtual environment

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -e ./backend
```

### 3. Configure environment variables

Copy the example configuration:

```bat
copy .env.example .env
```

Set your provider keys, database URL, JWT secret, and encryption key in `.env`.

PostgreSQL example:

```env
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@127.0.0.1:5432/AI_user
```

Generate an encryption key:

```bat
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

> Never commit `.env`, provider credentials, database passwords, or encryption keys.

### 4. Start the web application

The included Windows launcher starts FastAPI and serves the vanilla frontend from the same application:

```bat
start_web.bat
```

Open:

- **Web interface:** http://127.0.0.1:8000/
- **API health check:** http://127.0.0.1:8000/health

The plain frontend is served automatically; no separate frontend server is required.

### Alternative: run with Uvicorn

```bat
.venv\Scripts\python.exe -m uvicorn backend.src.app:app --host 127.0.0.1 --port 8000 --reload
```

### Optional: run the terminal CLI

```bat
backend\run.bat
```

### Optional: run the Next.js frontend

In a separate terminal:

```bat
cd next-frontend
npm install
npm run dev
```

Open http://localhost:3000.

The Next.js development server communicates with the FastAPI backend on port `8000`.

## Configuration

| Variable | Description |
|---|---|
| `GOOGLE_API_KEY` | Google Gemini API key |
| `OPENAI_API_KEY` | OpenAI API key for ChatGPT and Codex |
| `ANTHROPIC_API_KEY` | Anthropic Claude API key |
| `GROQ_API_KEY` | Groq API key |
| `GEMINI_MODEL` | Gemini model name |
| `CHATGPT_MODEL` | ChatGPT model name |
| `CLAUDE_MODEL` | Claude model name |
| `CODEX_MODEL` | Code review model name |
| `DEBATE_ROUNDS` | Number of debate rounds, from 1 to 5 |
| `MAX_CODEX_RETRIES` | Maximum Codex review retries |
| `DATABASE_URL` | PostgreSQL connection string |
| `POSTGRES_ADMIN_URL` | PostgreSQL administrator connection used by `init_db.py` |
| `POSTGRES_DATABASE` | Database name created by `init_db.py` (default: `AI_user`) |
| `ENCRYPTION_KEY` | Fernet key used for stored data |
| `JWT_SECRET_KEY` | Secret used to sign login and reset tokens |
| `API_HOST` | API bind address |
| `API_PORT` | API port |

## API

The FastAPI server exposes endpoints for authentication, debates, sessions, projects, provider keys, and health checks.

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/auth/register` | Create an account |
| `POST` | `/auth/login` | Sign in and receive a JWT |
| `GET` | `/auth/me` | Get the current user |
| `POST` | `/ask` | Start or continue a debate |
| `GET` | `/sessions` | List chat sessions |
| `GET` | `/history/{session_id}` | Retrieve session history |
| `POST` | `/projects` | Create a project |
| `GET` | `/health` | Check server and provider availability |

Interactive API documentation is available at:

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

## Testing

Run the backend tests from the repository root:

```bat
.venv\Scripts\python.exe -m pytest backend/tests
```

## Security

- Keep API keys and database credentials outside source control
- Rotate any provider key or database password that has been exposed
- Use a unique strong `JWT_SECRET_KEY`
- Store a persistent `ENCRYPTION_KEY`; changing it may make existing encrypted data unreadable
- Run only in trusted environments unless authentication and network controls are hardened

## Contributing

Contributions are welcome.

1. Fork the repository
2. Create a feature branch
3. Make focused changes
4. Run the relevant tests
5. Open a pull request

## License

No license has been added yet. Add a `LICENSE` file before using the project in a commercial or public distribution.

---

<div align="center">

Built with FastAPI, PostgreSQL, and multiple AI providers.

</div>
