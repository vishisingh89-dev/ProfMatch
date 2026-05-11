# OpenAlex Faculty Matcher

A Streamlit app that helps prospective PhD students identify potential advisors by matching an institution and research-interest query to OpenAlex publication metadata.

## What it does

- Resolves a university or research institution to an OpenAlex institution record.
- Searches OpenAlex works for the student's keywords and selected institution.
- Extracts institution-affiliated authors from matching works.
- Ranks potential professors by topical publication volume, recency, citation signal, and PI-like authorship signals.
- Shows related OpenAlex topics, matching publications, top keywords/topics, publication timelines, similar profiles, and downloadable CSV results.

## Important caveat

OpenAlex identifies authors and institutional affiliations in scholarly works; it does not guarantee current faculty appointment, PhD-advisor availability, lab openings, or PI status. Treat the results as a discovery shortlist and verify candidates on department and lab websites.

## Local development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp env.example .env
streamlit run streamlit_app.py
```

Set your OpenAlex key in `.env` or `.streamlit/secrets.toml`:

```text
OPENALEX_API_KEY=your_openalex_api_key_here
```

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
