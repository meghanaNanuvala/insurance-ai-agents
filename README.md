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

## Note on workflow iteration limits

The seven-agent pipeline needs more workflow iterations than LlamaIndex's
default (`max_iterations=20`): each agent spends roughly three iterations
(tool call, handoff, response). The notebook therefore runs with
`max_iterations=60`, keeps every agent to a single tool call, and has the
compliance agent finish with a final summary instead of handing control back.
