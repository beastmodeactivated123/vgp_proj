# TailorStay — Value Generation Project

An AI agent that picks one pre-arrival perk for each booked guest at a small independent hotel.
The full spec is in `spec.md`.

## Run it on localhost

You need Python 3.12 (the version the project was built and tested on). The backend (FastAPI) also serves the frontend, so there is only
one thing to start.

### 1. Get the code

```bash
git clone https://github.com/beastmodeactivated123/vgp_proj.git
cd vgp_proj
```

(Or use Code → Download ZIP on GitHub and unzip it.)

### 2. Install (first time only)

From the project folder (`vgp_proj`):

**Windows (PowerShell)**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Optional: add an OpenRouter key

The coordinator agent narrates each step with an LLM through OpenRouter. Without a key it still
runs and uses a built-in fixed narrator instead. To use the LLM, copy `.env.example` to `.env` in
the project folder and fill in your key:

```
OPENROUTER_API_KEY=sk-or-v1-your-key-here
OPENROUTER_MODEL=nvidia/nemotron-3.5-lightning:free
```

### 4. Start the server

With the virtual environment active, from the `backend` folder:

```bash
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

Then open <http://localhost:8000> in your browser. Press `Ctrl+C` in the terminal to stop it.

`--reload` restarts the server when you edit code; leave it out for a demo. If port 8000 is
taken, pick another, for example `--port 8001`.

## Run the tests

From the `backend` folder, with the virtual environment active:

```bash
python -m pytest
```
