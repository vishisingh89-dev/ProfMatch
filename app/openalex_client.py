from __future__ import annotations

import os
import time
from typing import Any, Dict, List, Optional

import requests
from requests import RequestException

BASE_URL = "https://api.openalex.org"


class OpenAlexError(RuntimeError):
    """Raised when the OpenAlex API returns an error response."""


class OpenAlexClient:
    """Small OpenAlex API client for the faculty matching workflow.

    OpenAlex supports API-key authenticated requests via an ``api_key`` query
    parameter. Store the key in ``OPENALEX_API_KEY`` or Streamlit secrets rather
    than hard-coding it in the application.
    """

    def __init__(self, api_key: Optional[str] = None, timeout: int = 40, sleep_seconds: float = 0.12):
        self.api_key = api_key or os.getenv("OPENALEX_API_KEY")
        self.timeout = timeout
        self.sleep_seconds = sleep_seconds
        self.session = requests.Session()

    def _get(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        params = dict(params or {})
        if self.api_key:
            params["api_key"] = self.api_key

        endpoint = endpoint.lstrip("/")
        url = f"{BASE_URL}/{endpoint}"
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
        except RequestException as exc:
            raise OpenAlexError(f"Could not reach OpenAlex: {exc}") from exc
        finally:
            time.sleep(self.sleep_seconds)

        if response.status_code >= 400:
            raise OpenAlexError(f"OpenAlex request failed: {response.status_code} {response.text[:500]}")
        return response.json()

    @staticmethod
    def short_id(openalex_id: str) -> str:
        return openalex_id.rstrip("/").split("/")[-1]

    def resolve_institutions(self, name: str, per_page: int = 10) -> List[Dict[str, Any]]:
        data = self._get("institutions", {"search": name, "per_page": per_page})
        return data.get("results", [])

    def resolve_topics(self, query: str, per_page: int = 10) -> List[Dict[str, Any]]:
        data = self._get("topics", {"search": query, "per_page": per_page})
        return data.get("results", [])

    def search_works(
        self,
        institution_id: str,
        query: str,
        from_year: int = 2021,
        max_pages: int = 4,
        per_page: int = 100,
        require_abstract: bool = False,
    ) -> List[Dict[str, Any]]:
        """Search works associated with an institution and free-text research query."""
        short_inst_id = self.short_id(institution_id)
        filters = [
            f"authorships.institutions.id:{short_inst_id}",
            f"publication_year:>{from_year - 1}",
            "is_retracted:false",
        ]
        if require_abstract:
            filters.append("has_abstract:true")

        works: List[Dict[str, Any]] = []
        cursor = "*"
        for _ in range(max_pages):
            data = self._get(
                "works",
                {
                    "search": query,
                    "filter": ",".join(filters),
                    "per_page": per_page,
                    "cursor": cursor,
                    "sort": "publication_date:desc",
                },
            )
            batch = data.get("results", [])
            works.extend(batch)
            cursor = data.get("meta", {}).get("next_cursor")
            if not cursor or not batch:
                break
        return works

    def works_by_author(
        self,
        author_id: str,
        from_year: int = 2018,
        max_pages: int = 2,
        per_page: int = 100,
        query: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        short_author_id = self.short_id(author_id)
        filters = [
            f"author.id:{short_author_id}",
            f"publication_year:>{from_year - 1}",
            "is_retracted:false",
        ]
        params = {
            "filter": ",".join(filters),
            "per_page": per_page,
            "cursor": "*",
            "sort": "publication_date:desc",
        }
        if query:
            params["search"] = query

        works: List[Dict[str, Any]] = []
        cursor = "*"
        for _ in range(max_pages):
            params["cursor"] = cursor
            data = self._get("works", params)
            batch = data.get("results", [])
            works.extend(batch)
            cursor = data.get("meta", {}).get("next_cursor")
            if not cursor or not batch:
                break
        return works

    def get_author(self, author_id: str) -> Dict[str, Any]:
        return self._get(f"authors/{self.short_id(author_id)}")
