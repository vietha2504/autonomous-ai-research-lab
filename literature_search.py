"""Search scholarly work metadata through Crossref's public REST API."""

import hashlib
import html
import json
import re

from datetime import datetime, timezone

import httpx


class CrossrefSearchError(RuntimeError):
    """Raised when Crossref cannot provide a valid search response."""


class CrossrefClient:
    BASE_URL = "https://api.crossref.org/works"
    USER_AGENT = "AutonomousAIResearchLab/0.1 (scholarly metadata search)"

    def __init__(self, timeout=15.0, max_rows=20):
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        if isinstance(max_rows, bool) or not 1 <= max_rows <= 50:
            raise ValueError("max_rows must be between 1 and 50")
        self.timeout = timeout
        self.max_rows = max_rows

    @staticmethod
    def _clean_abstract(value):
        if not isinstance(value, str) or not value.strip():
            return None
        text = html.unescape(value)
        text = re.sub(r"<[^>]*>", " ", text)
        return " ".join(text.split()) or None

    @staticmethod
    def _year(item):
        for field in ("published-print", "published-online", "issued"):
            date = item.get(field)
            parts = date.get("date-parts") if isinstance(date, dict) else None
            if parts and isinstance(parts[0], list) and parts[0]:
                year = parts[0][0]
                if isinstance(year, int) and not isinstance(year, bool):
                    return year
        return None

    @staticmethod
    def _authors(item):
        authors = item.get("author")
        if not isinstance(authors, list):
            return []
        normalized = []
        for author in authors:
            if not isinstance(author, dict):
                continue
            name = author.get("name")
            if not isinstance(name, str) or not name.strip():
                given = author.get("given")
                family = author.get("family")
                parts = [part.strip() for part in (given, family)
                         if isinstance(part, str) and part.strip()]
                name = " ".join(parts) if parts else None
            if name:
                normalized.append(name)
        return normalized

    @classmethod
    def normalize_work(cls, item):
        if not isinstance(item, dict):
            return None

        title_value = item.get("title")
        title = (
            title_value[0].strip()
            if isinstance(title_value, list)
            and title_value
            and isinstance(title_value[0], str)
            and title_value[0].strip()
            else None
        )
        doi = item.get("DOI")
        if not isinstance(doi, str) or not doi.strip():
            doi = None
        else:
            doi = doi.strip()

        abstract = cls._clean_abstract(item.get("abstract"))
        identity = doi or item.get("URL") or json.dumps(
            item, sort_keys=True, ensure_ascii=False
        )
        source_id = "crossref:" + hashlib.sha256(
            str(identity).encode("utf-8")
        ).hexdigest()[:20]

        publishers = item.get("publisher")
        if not isinstance(publishers, str) or not publishers.strip():
            publishers = None

        urls = item.get("URL")
        if not isinstance(urls, str) or not urls.strip():
            urls = None

        return {
            "source_id": source_id,
            "provider": "Crossref REST API",
            "title": title,
            "authors": cls._authors(item),
            "year": cls._year(item),
            "doi": doi,
            "url": urls,
            "publisher": publishers,
            "abstract": abstract,
            "evidence_basis": "abstract" if abstract else "metadata_only",
            "evidence_access_level": "abstract_level" if abstract else "metadata_only",
            "full_text_accessed": False,
            "full_text_reviewed": False,
            "full_text_read": False,
            "source_type": item.get("type") if isinstance(item.get("type"), str) else None,
        }

    def search(self, research_question, *, rows=10):
        if not isinstance(research_question, str) or not research_question.strip():
            raise ValueError("Research question cannot be empty.")
        if isinstance(rows, bool) or not 1 <= rows <= self.max_rows:
            raise ValueError(f"rows must be between 1 and {self.max_rows}.")

        query = research_question.strip()
        searched_at = datetime.now(timezone.utc).isoformat()
        try:
            response = httpx.get(
                self.BASE_URL,
                params={
                    "query.bibliographic": query,
                    "rows": rows,
                    "select": (
                        "DOI,title,author,published,published-print,"
                        "published-online,issued,URL,publisher,abstract,type"
                    ),
                },
                headers={"User-Agent": self.USER_AGENT},
                timeout=self.timeout,
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.TimeoutException as exc:
            raise CrossrefSearchError("Crossref request timed out.") from exc
        except httpx.RequestError as exc:
            raise CrossrefSearchError(
                f"Crossref network request failed ({type(exc).__name__})."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise CrossrefSearchError(
                f"Crossref returned HTTP {exc.response.status_code}."
            ) from exc
        except ValueError as exc:
            raise CrossrefSearchError("Crossref returned invalid JSON.") from exc

        message = payload.get("message") if isinstance(payload, dict) else None
        items = message.get("items") if isinstance(message, dict) else None
        if not isinstance(items, list):
            raise CrossrefSearchError("Crossref response has no works list.")

        records = [
            normalized
            for item in items
            if (normalized := self.normalize_work(item)) is not None
        ]
        total = message.get("total-results")
        return {
            "research_question": query,
            "search_query": query,
            "searched_at": searched_at,
            "provider": "Crossref REST API",
            "endpoint": self.BASE_URL,
            "requested_rows": rows,
            "total_results_reported": total if isinstance(total, int) else None,
            "records": records,
        }
