# Insurance AI Agents

Multi-agent workflows for insurance operations, built with LlamaIndex and Anthropic Claude.
The project covers three workflows: claims processing, fraud investigation, and underwriting.

## Notebooks

| # | Notebook                         | What it builds                                                                                                                                                        |
| - | -------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 | `01_claims_pipeline.ipynb`     | A seven-agent sequential claims pipeline (FNOL, parsing, coverage, fraud screening, assessment, decision) ending in a compliance guardrail that can veto the decision |
| 2 | `02_fraud_investigation.ipynb` | An adversarial fraud debate: a fraud advocate, a legitimacy advocate, and a decision agent that weighs both                                                           |
| 3 | `03_underwriting.ipynb`        | An underwriting workflow whose data-enrichment stage runs in parallel                                                                                                 |

`common.py` holds the shared Pydantic models, sample claim data, and helpers
(`log_audit`, `days_between`) used by the notebooks.

## Source code (`src/`)

- `src/claims_pipeline/`: agents, tools, and runner for the claims pipeline (`agents.py`, `tools.py`, `run.py`, plus a captured `sample_output.txt`)
- `src/fraud_investigation/`: the fraud-debate agents
- `src/underwriting/`: the parallel-enrichment underwriting runner
- `src/models.py`, `src/common.py`: shared data contracts and configuration

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then add your ANTHROPIC_API_KEY
```

Run the claims pipeline from the command line:

```bash
python -m src.claims_pipeline.run
```

Or open the notebooks in VS Code and select the `.venv` kernel.

## Demo UI (Claims Desk)

A React + TypeScript frontend (`web/`) on a FastAPI backend (`src/api/`) that shows the
claims pipeline working: each agent's step as it happens, the decision, the payout
printed line by line with the document evidence behind each line, and a human
approve / override step that is kept in the audit trail.

```bash
cd web && npm install && npm run build && cd ..   # build the frontend once
uvicorn src.api.main:app                          # then open http://localhost:8000
```

For frontend development, run `uvicorn src.api.main:app --reload` and `npm run dev`
in `web/` (Vite proxies `/api` to the backend).

Two modes:

- **Replay** (default): plays back a recorded real run, free and without an API key.
  Recordings live in `src/api/recordings/`; re-record with `python -m src.api.record`
  (calls Claude). A recording is only saved when the run reaches the scenario's
  expected decision, and the file notes how many attempts that took.
- **Live**: runs the pipeline on Claude. Set `DEMO_PASSCODE` in `.env` to enable it;
  the UI asks for the passcode, and only one live run can happen at a time.

Sample claims are in `src/claims_pipeline/scenarios.py`: a standard rear-end collision
(approved) and a single-car claim with three fraud red flags (escalated to a person).
You can also run either from the command line:
`python -m src.claims_pipeline.run fraud_flags`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests run the real pipeline logic (coverage, fraud scoring, payout math,
decisions, the compliance checks, underwriting rules) and the demo API in replay
mode. They never call Claude, so they need no API key and cost nothing.
GitHub Actions runs them, plus a type-check and build of the frontend, on every
push to `main` and every pull request.

## Note on workflow iteration limits

The seven-agent pipeline needs more workflow iterations than LlamaIndex's
default (`max_iterations=20`): each agent spends roughly three iterations
(tool call, handoff, response). The notebook therefore runs with
`max_iterations=60`, keeps every agent to a single tool call, and has the
compliance agent finish with a final summary instead of handing control back.
