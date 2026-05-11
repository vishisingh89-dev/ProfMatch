from __future__ import annotations

import os
from datetime import date
from typing import Any, Dict, List

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from app.matching import extract_candidates, score_candidates, similar_candidates, works_by_year_df, works_table
from app.openalex_client import OpenAlexClient, OpenAlexError

load_dotenv()

st.set_page_config(
    page_title="OpenAlex Faculty Matcher",
    page_icon="🎓",
    layout="wide",
)


def get_api_key() -> str | None:
    # Priority: Streamlit secrets, then environment variable.
    try:
        if "OPENALEX_API_KEY" in st.secrets:
            return st.secrets["OPENALEX_API_KEY"]
    except Exception:
        pass
    return os.getenv("OPENALEX_API_KEY")


@st.cache_data(show_spinner=False, ttl=24 * 60 * 60)
def cached_resolve_institutions(api_key: str | None, name: str) -> List[Dict[str, Any]]:
    return OpenAlexClient(api_key=api_key).resolve_institutions(name)


@st.cache_data(show_spinner=False, ttl=12 * 60 * 60)
def cached_search_works(api_key: str | None, institution_id: str, query: str, from_year: int, max_pages: int, require_abstract: bool):
    return OpenAlexClient(api_key=api_key).search_works(
        institution_id=institution_id,
        query=query,
        from_year=from_year,
        max_pages=max_pages,
        require_abstract=require_abstract,
    )


@st.cache_data(show_spinner=False, ttl=24 * 60 * 60)
def cached_resolve_topics(api_key: str | None, query: str):
    return OpenAlexClient(api_key=api_key).resolve_topics(query)


st.title("OpenAlex Faculty Matcher")
st.caption("Find potential graduate advisors by institution and research area using OpenAlex metadata.")

api_key = get_api_key()
if not api_key:
    st.warning(
        "No OpenAlex API key found. Add OPENALEX_API_KEY to your .env file or .streamlit/secrets.toml. "
        "The app may fail or be limited without a key."
    )

with st.sidebar:
    st.header("Search")
    institution_query = st.text_input("Institution", value="Princeton University")
    research_area = st.text_area(
        "Research area / keywords",
        value="biomolecular condensates phase separation intrinsically disordered proteins",
        height=90,
        help="Use multiple related phrases for niche fields. Example: biomolecular condensates, phase separation, IDR, RNA-binding proteins.",
    )
    from_year = st.slider("Include publications from year", 2000, date.today().year, max(2021, date.today().year - 5))
    max_pages = st.slider("Search depth", 1, 10, 4, help="Each page retrieves up to 100 OpenAlex works. Higher values are slower but more comprehensive.")
    min_matching_works = st.slider("Minimum matching works", 1, 10, 1)
    likely_pi_only = st.checkbox("Prioritize likely PIs", value=False, help="Filters to authors with last/corresponding-author signal in the matching works. This is a proxy, not a guarantee.")
    require_abstract = st.checkbox("Require abstract", value=False)
    run_search = st.button("Find faculty", type="primary")

st.markdown(
    """
    This prototype works by searching OpenAlex works affiliated with the selected institution, extracting affiliated authors,
    and ranking them by topical publication volume, recency, citation signal, and PI-like authorship signal.
    """
)

if run_search:
    if not institution_query.strip() or not research_area.strip():
        st.error("Please enter both an institution and a research area.")
        st.stop()

    try:
        with st.spinner("Resolving institution..."):
            institutions = cached_resolve_institutions(api_key, institution_query.strip())
        if not institutions:
            st.error("No institution matched your search. Try a more specific name.")
            st.stop()

        inst_options = {
            f"{i.get('display_name')} ({i.get('country_code', 'n/a')}) — {i.get('id', '').split('/')[-1]}": i
            for i in institutions
        }
        selected_label = st.selectbox("Confirm institution match", list(inst_options.keys()))
        institution = inst_options[selected_label]
        institution_id = institution["id"]

        with st.spinner("Looking up related OpenAlex topics..."):
            topics = cached_resolve_topics(api_key, research_area.strip())

        if topics:
            with st.expander("OpenAlex topics related to this query", expanded=False):
                topic_rows = []
                for t in topics[:10]:
                    topic_rows.append({
                        "Topic": t.get("display_name"),
                        "Works": t.get("works_count"),
                        "Field": (t.get("field") or {}).get("display_name"),
                        "Subfield": (t.get("subfield") or {}).get("display_name"),
                        "Domain": (t.get("domain") or {}).get("display_name"),
                    })
                st.dataframe(pd.DataFrame(topic_rows), use_container_width=True, hide_index=True)

        with st.spinner("Searching OpenAlex works and aggregating institution-affiliated authors..."):
            works = cached_search_works(api_key, institution_id, research_area.strip(), from_year, max_pages, require_abstract)

        candidates = extract_candidates(works, institution_id)
        ranked = score_candidates(candidates, from_year=from_year)
        ranked = [c for c in ranked if len(c["matching_works"]) >= min_matching_works]
        if likely_pi_only:
            ranked = [c for c in ranked if c.get("pi_proxy_count", 0) > 0]

        st.session_state["ranked"] = ranked
        st.session_state["institution"] = institution
        st.session_state["research_area"] = research_area.strip()
        st.session_state["works_count"] = len(works)

    except OpenAlexError as exc:
        st.error(str(exc))
        st.stop()
    except Exception as exc:
        st.exception(exc)
        st.stop()

if "ranked" in st.session_state:
    ranked = st.session_state["ranked"]
    institution = st.session_state["institution"]
    research_area = st.session_state["research_area"]
    works_count = st.session_state["works_count"]

    st.subheader(f"Results for {institution.get('display_name')}")
    st.write(f"Research query: **{research_area}**")

    col1, col2, col3 = st.columns(3)
    col1.metric("Matching works scanned", works_count)
    col2.metric("Candidate authors", len(ranked))
    col3.metric("Institution", institution.get("display_name"))

    if not ranked:
        st.warning("No candidate authors found after filters. Lower the minimum matching works, broaden the search terms, or increase search depth.")
        st.stop()

    summary_rows = []
    for c in ranked:
        summary_rows.append({
            "Name": c["name"],
            "Match score": c["match_score"],
            "Matching works": len(c["matching_works"]),
            "Recent works": c["recent_matching_works"],
            "PI proxy count": c["pi_proxy_count"],
            "Citations in match set": c["citations"],
            "Top topics": "; ".join([topic for topic, _ in c.get("top_topics", [])[:3]]),
            "OpenAlex author": c["author_id"],
        })

    summary_df = pd.DataFrame(summary_rows)
    st.dataframe(summary_df, use_container_width=True, hide_index=True)

    csv = summary_df.to_csv(index=False).encode("utf-8")
    st.download_button("Download ranked faculty CSV", csv, "openalex_faculty_matches.csv", "text/csv")

    names = [f"{c['name']} — score {c['match_score']}" for c in ranked]
    selected = st.selectbox("Inspect a profile", names)
    selected_idx = names.index(selected)
    person = ranked[selected_idx]

    st.divider()
    st.header(person["name"])
    pcol1, pcol2, pcol3, pcol4 = st.columns(4)
    pcol1.metric("Match score", person["match_score"])
    pcol2.metric("Matching works", len(person["matching_works"]))
    pcol3.metric("Recent works", person["recent_matching_works"])
    pcol4.metric("Citations", person["citations"])

    st.markdown(f"**OpenAlex:** {person['author_id']}")
    if person.get("orcid"):
        st.markdown(f"**ORCID:** {person['orcid']}")

    left, right = st.columns([1, 1])
    with left:
        st.subheader("Publications by year")
        ydf = works_by_year_df(person)
        if not ydf.empty:
            chart = alt.Chart(ydf).mark_bar().encode(
                x=alt.X("year:O", title="Year"),
                y=alt.Y("works:Q", title="Matching publications"),
                tooltip=["year", "works"],
            )
            st.altair_chart(chart, use_container_width=True)
        else:
            st.info("No yearly publication data available.")

    with right:
        st.subheader("Top topics and keywords")
        topics = pd.DataFrame(person.get("top_topics", []), columns=["Topic", "Count"])
        keywords = pd.DataFrame(person.get("top_keywords", []), columns=["Keyword", "Count"])
        if not topics.empty:
            st.write("**Topics**")
            st.dataframe(topics, use_container_width=True, hide_index=True)
        if not keywords.empty:
            st.write("**Keywords**")
            st.dataframe(keywords, use_container_width=True, hide_index=True)

    st.subheader("Matching publications")
    pubs = works_table(person)
    st.dataframe(pubs, use_container_width=True, hide_index=True)

    st.subheader("Similar profiles at this institution")
    sims = similar_candidates(person, ranked, n=8)
    if sims:
        sim_rows = []
        for other, sim in sims:
            sim_rows.append({
                "Name": other["name"],
                "Similarity": round(sim, 3),
                "Match score": other["match_score"],
                "Matching works": len(other["matching_works"]),
                "Top topics": "; ".join([topic for topic, _ in other.get("top_topics", [])[:3]]),
                "OpenAlex author": other["author_id"],
            })
        st.dataframe(pd.DataFrame(sim_rows), use_container_width=True, hide_index=True)
    else:
        st.info("No similar profiles found in the current result set.")

st.divider()
st.caption(
    "Note: OpenAlex identifies authors, not faculty appointments or PIs. Treat PI status as a proxy and verify against department websites."
)
