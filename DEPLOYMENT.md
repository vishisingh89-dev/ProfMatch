# OpenAlex Faculty Matcher

A cloud-ready Streamlit prototype for helping prospective graduate students find potential faculty advisors at a selected institution based on OpenAlex publication metadata.

The app can:

- resolve an institution name to an OpenAlex institution ID
- search recent works affiliated with that institution
- extract institution-affiliated authors from matching works
- rank potential faculty/PIs by research fit, recency, publication volume, citation signal, and last/corresponding-author signal
- show publications by year, top topics, top keywords, representative publications, and similar profiles at the same institution
- export ranked results as CSV

## Important note

OpenAlex identifies authors, not formal faculty appointments or PI status. The app uses last-author and corresponding-author information as a PI-like proxy, but students should verify faculty status on department websites.

## Cloud deployment

See [`DEPLOYMENT.md`](DEPLOYMENT.md) for Streamlit Community Cloud and Render instructions.

Required secret/environment variable:

```text
OPENALEX_API_KEY=your_openalex_api_key_here
```

## Local development

```bash
python -m venv .venv
source .venv/bin/activate  # macOS/Linux
# .venv\Scripts\activate   # Windows PowerShell
pip install -r requirements.txt
streamlit run streamlit_app.py
```

For local development only, you may create a `.env` file using `.env.example`.

## Suggested searches

```text
Institution: Princeton University
Research area: biomolecular condensates phase separation intrinsically disordered proteins
```

```text
Institution: University of Pennsylvania
Research area: quantum materials topological insulators condensed matter physics
```

```text
Institution: University of Michigan
Research area: robotics human robot interaction autonomous systems
```

## Match score

The current transparent scoring model is:

```text
38% matching publication volume
32% recent publication activity
15% PI-like authorship signal, based on last/corresponding authorship
15% citation signal within the matching work set
```

This is intentionally simple and interpretable. Future versions can add embeddings, department-page enrichment, faculty title verification, student preference weighting, and multi-institution comparison.
