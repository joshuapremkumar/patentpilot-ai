"""
agents/web_agent.py
-------------------
High-level patent web-browsing agent built on top of TinyFishClient.

Each source (Google Patents, WIPO, USPTO) is driven by a strictly defined
multi-step BrowserTaskConfig — explicit step-by-step instructions that mirror
real human browser interactions.  "mode": "browser" is enforced on all calls.

Output contract:
    search_all() -> dict with keys:
        {
            "google_patents": [PatentResult, ...],
            "wipo":           [PatentResult, ...],
            "uspto":          [PatentResult, ...]
        }

Each source method also returns a plain list[PatentResult] for individual use.
"""

import time
from dataclasses import dataclass, field
from typing import Any

from agents.tinyfish_client import BrowserTaskConfig, TinyFishClient
from config.settings import MAX_RESULTS_PER_SOURCE
from utils.helpers import clean_whitespace, safe_get, truncate
from utils.logger import get_logger

logger = get_logger(__name__)

# Minimum results required per source (agents will open at least this many)
MIN_RESULTS_PER_SOURCE: int = max(3, MAX_RESULTS_PER_SOURCE)

# Max steps per source — large enough to: load page, search, open N results,
# extract data, and handle pagination / cookie banners.
MAX_STEPS_PER_SOURCE: int = 50


# ── Data Model ─────────────────────────────────────────────────────────────────


@dataclass
class PatentResult:
    """Normalised patent result from any source."""

    title: str
    abstract: str
    link: str
    patent_id: str = ""
    publication_number: str = ""
    inventors: list[str] = field(default_factory=list)
    filing_date: str = ""
    publication_date: str = ""
    assignee: str = ""
    source: str = ""  # google_patents | wipo | uspto

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "abstract": self.abstract,
            "link": self.link,
            "patent_id": self.patent_id,
            "publication_number": self.publication_number,
            "inventors": self.inventors,
            "filing_date": self.filing_date,
            "publication_date": self.publication_date,
            "assignee": self.assignee,
            "source": self.source,
        }


# ── Extraction Schema ──────────────────────────────────────────────────────────

_PATENT_ITEM_SCHEMA = {
    "title": "string — full patent title",
    "abstract": "string — first 3-4 sentences of the abstract",
    "patent_id": "string — patent/application number e.g. US10234567B2",
    "publication_number": "string — publication number if different from patent_id",
    "filing_date": "string — filing or priority date in YYYY-MM-DD format if available",
    "publication_date": "string — publication date in YYYY-MM-DD format if available",
    "assignee": "string — company or individual who owns the patent",
    "inventors": "string — comma-separated list of inventor names",
    "link": "string — absolute URL to the full patent detail page",
}


def _build_extract_schema(source_key: str) -> dict[str, Any]:
    """Return extraction schema keyed by source name for strict JSON output."""
    return {
        "output_format": "json",
        source_key: [_PATENT_ITEM_SCHEMA],
    }


# ── Agent ──────────────────────────────────────────────────────────────────────


class PatentWebAgent:
    """
    Orchestrates real multi-step TinyFish browser sessions across three patent
    databases.  Each search method builds explicit BrowserTaskConfig objects
    with step-by-step instructions instead of vague single prompts.

    All tasks run with:
        mode        = "browser"
        max_steps   = MAX_STEPS_PER_SOURCE  (≥50)
        min_results = MIN_RESULTS_PER_SOURCE (≥3 per source)
    """

    def __init__(self) -> None:
        self._client = TinyFishClient()

    # ── Public: Aggregate Search ───────────────────────────────────────────────

    def search_all(self, query: str) -> dict[str, list[PatentResult]]:
        """
        Execute multi-step browser searches across Google Patents, WIPO, and USPTO.

        Returns:
            Strict dict:
            {
                "google_patents": [...],
                "wipo":           [...],
                "uspto":          [...]
            }

        Failed sources return an empty list and log a detailed error — they do
        not abort the remaining searches.
        """
        logger.info("=" * 60)
        logger.info("[PatentWebAgent] Starting full multi-source search")
        logger.info("[PatentWebAgent] Query: '%s'", query)
        logger.info("[PatentWebAgent] Min results per source: %d", MIN_RESULTS_PER_SOURCE)
        logger.info("=" * 60)

        output: dict[str, list[PatentResult]] = {
            "google_patents": [],
            "wipo": [],
            "uspto": [],
        }

        sources = [
            ("google_patents", "Google Patents", self.search_google_patents),
            ("wipo",           "WIPO PatentScope", self.search_wipo),
            ("uspto",          "USPTO",          self.search_uspto),
        ]

        for key, label, method in sources:
            t_start = time.monotonic()
            logger.info("[PatentWebAgent] ── Starting %s search ──", label)
            try:
                results = method(query)
                elapsed = time.monotonic() - t_start
                logger.info(
                    "[PatentWebAgent] ✓ %s completed | results=%d | elapsed=%.1fs",
                    label, len(results), elapsed,
                )
                output[key] = results
            except TimeoutError as exc:
                elapsed = time.monotonic() - t_start
                logger.error(
                    "[PatentWebAgent] ✗ %s TIMED OUT after %.1fs: %s", label, elapsed, exc
                )
            except RuntimeError as exc:
                elapsed = time.monotonic() - t_start
                logger.error(
                    "[PatentWebAgent] ✗ %s FAILED after %.1fs: %s", label, elapsed, exc
                )
            except Exception as exc:  # noqa: BLE001
                elapsed = time.monotonic() - t_start
                logger.error(
                    "[PatentWebAgent] ✗ %s UNEXPECTED ERROR after %.1fs: %s",
                    label, elapsed, exc, exc_info=True,
                )

        total = sum(len(v) for v in output.values())
        logger.info(
            "[PatentWebAgent] All sources done | total_patents=%d | "
            "google=%d | wipo=%d | uspto=%d",
            total,
            len(output["google_patents"]),
            len(output["wipo"]),
            len(output["uspto"]),
        )
        return output

    # ── Public: Google Patents ─────────────────────────────────────────────────

    def search_google_patents(self, query: str) -> list[PatentResult]:
        """
        Multi-step browser session on Google Patents.

        Steps:
          1.  Open Google Patents homepage
          2.  Locate the search input and type the query
          3.  Submit the search and wait for results
          4.  Dismiss any cookie/consent overlays if present
          5–N. For each of the first MIN_RESULTS_PER_SOURCE result cards:
                a. Click the result title link
                b. Wait for the patent detail page to fully load
                c. Extract title, abstract, patent ID, filing date,
                   publication date, assignee, inventors, page URL
                d. Navigate back to results
          N+1. Return all extracted records as structured JSON
        """
        logger.info("[GooglePatents] Building browser task for query: '%s'", query)

        instructions = [
            # ── Navigation ────────────────────────────────────────────────────
            "Open the URL https://patents.google.com in the browser and wait for the page to fully load.",
            "Locate the main search input field on the Google Patents homepage.",
            f"Click the search input field, type the following query exactly: {query}",
            "Press Enter or click the Search button to submit the query.",
            "Wait for the search results page to fully load. Confirm patent result cards are visible.",
            "If a cookie consent banner or modal dialog appears, click 'Accept all' or 'I agree' to dismiss it.",

            # ── Results extraction loop ────────────────────────────────────────
            f"You must open and extract data from at least {MIN_RESULTS_PER_SOURCE} individual patent pages. "
            "Start with the first result card in the results list.",

            "Click the title link of the FIRST search result to open its patent detail page.",
            "Wait for the patent detail page to fully load (abstract section must be visible).",
            "Extract the following fields from this patent detail page: "
            "full title, complete abstract text (first 4 sentences minimum), "
            "patent number (format: US/EP/WO followed by digits, e.g. US10234567B2), "
            "publication number, filing date, publication date, assignee/owner name, "
            "inventor names (all of them), and the current browser URL.",
            "Navigate back to the search results page (use the browser back button).",
            "Wait for the search results to reload completely.",

            "Click the title link of the SECOND search result to open its patent detail page.",
            "Wait for the patent detail page to fully load.",
            "Extract: full title, abstract (first 4 sentences), patent number, publication number, "
            "filing date, publication date, assignee, inventors (all), and current URL.",
            "Navigate back to the search results page and wait for reload.",

            "Click the title link of the THIRD search result to open its patent detail page.",
            "Wait for the patent detail page to fully load.",
            "Extract: full title, abstract (first 4 sentences), patent number, publication number, "
            "filing date, publication date, assignee, inventors (all), and current URL.",
            "Navigate back to the search results page and wait for reload.",

            # ── Optional 4th and 5th results ──────────────────────────────────
            "If a 4th result is visible and you have not exceeded max_steps, "
            "click it, extract the same fields, then navigate back.",
            "If a 5th result is visible and you have not exceeded max_steps, "
            "click it, extract the same fields.",

            # ── Final output ───────────────────────────────────────────────────
            "Compile all extracted patent records and return them as a structured JSON object "
            "using the key 'google_patents'. Each record must include: title, abstract, "
            "patent_id, publication_number, filing_date, publication_date, assignee, inventors, link.",
        ]

        config = BrowserTaskConfig(
            instructions=instructions,
            start_url="https://patents.google.com",
            extract_schema=_build_extract_schema("google_patents"),
            max_steps=MAX_STEPS_PER_SOURCE,
            mode="browser",
            wait_for_network_idle=True,
            screenshot_on_error=True,
        )

        logger.info(
            "[GooglePatents] Submitting browser task | steps=%d | max_steps=%d",
            len(instructions), MAX_STEPS_PER_SOURCE,
        )

        raw = self._client.run_browser_task(config)
        results = self._parse_results(raw, source_key="google_patents", source="google_patents")

        logger.info("[GooglePatents] Parsed %d results", len(results))
        return results

    # ── Public: WIPO PatentScope ───────────────────────────────────────────────

    def search_wipo(self, query: str) -> list[PatentResult]:
        """
        Multi-step browser session on WIPO PatentScope.

        Steps:
          1.  Open WIPO PatentScope search page
          2.  Enter the query in the search bar
          3.  Submit and wait for results
          4–N. Open each of the first MIN_RESULTS_PER_SOURCE results
                and extract structured data
          N+1. Return JSON under key 'wipo'
        """
        logger.info("[WIPO] Building browser task for query: '%s'", query)

        instructions = [
            # ── Navigation ────────────────────────────────────────────────────
            "Open the URL https://patentscope.wipo.int/search/en/search.jsf and wait for the page to load.",
            "If a language/region selection dialog or cookie banner appears, close or dismiss it.",
            "Locate the search input field on the WIPO PatentScope search page.",
            f"Click the search field and type the following query: {query}",
            "Click the Search button (or press Enter) to submit the search.",
            "Wait for the search results list to appear. The results must show patent titles and application numbers.",

            # ── Results extraction loop ────────────────────────────────────────
            f"You must open and extract data from at least {MIN_RESULTS_PER_SOURCE} individual patent records.",

            "Click the title of the FIRST result in the search results list.",
            "Wait for the patent detail page to fully load (the abstract must be visible).",
            "Extract the following from this page: full invention title, abstract text (minimum 3 sentences), "
            "international application number (e.g. PCT/US2022/012345), publication number, "
            "international filing date, publication date, applicant/assignee name, "
            "inventor names (all listed), and the current page URL.",
            "Click the browser back button and wait for the results list to reload.",

            "Click the title of the SECOND result in the search results list.",
            "Wait for the patent detail page to fully load.",
            "Extract: title, abstract (3+ sentences), application number, publication number, "
            "filing date, publication date, applicant, inventors, and current URL.",
            "Click back and wait for results to reload.",

            "Click the title of the THIRD result in the search results list.",
            "Wait for the patent detail page to fully load.",
            "Extract: title, abstract, application number, publication number, "
            "filing date, publication date, applicant, inventors, and current URL.",
            "Click back and wait for results to reload.",

            "If a 4th result is visible and steps allow, click it, extract all fields, then go back.",
            "If a 5th result is visible and steps allow, click it and extract all fields.",

            # ── Final output ───────────────────────────────────────────────────
            "Compile all extracted records and return structured JSON under the key 'wipo'. "
            "Each record must include: title, abstract, patent_id (application number), "
            "publication_number, filing_date, publication_date, assignee, inventors, link.",
        ]

        config = BrowserTaskConfig(
            instructions=instructions,
            start_url="https://patentscope.wipo.int/search/en/search.jsf",
            extract_schema=_build_extract_schema("wipo"),
            max_steps=MAX_STEPS_PER_SOURCE,
            mode="browser",
            wait_for_network_idle=True,
            screenshot_on_error=True,
        )

        logger.info(
            "[WIPO] Submitting browser task | steps=%d | max_steps=%d",
            len(instructions), MAX_STEPS_PER_SOURCE,
        )

        raw = self._client.run_browser_task(config)
        results = self._parse_results(raw, source_key="wipo", source="wipo")

        logger.info("[WIPO] Parsed %d results", len(results))
        return results

    # ── Public: USPTO ──────────────────────────────────────────────────────────

    def search_uspto(self, query: str) -> list[PatentResult]:
        """
        Multi-step browser session on USPTO Patent Public Search (PPUBS).

        Steps:
          1.  Open USPTO PPUBS homepage
          2.  Enter query in the Quick Search input
          3.  Submit and wait for result list
          4–N. Open each of the first MIN_RESULTS_PER_SOURCE results and extract data
          N+1. Return JSON under key 'uspto'
        """
        logger.info("[USPTO] Building browser task for query: '%s'", query)

        instructions = [
            # ── Navigation ────────────────────────────────────────────────────
            "Open the URL https://ppubs.uspto.gov/pubwebapp/external.html and wait for the page to fully load.",
            "If a welcome/terms-of-service modal appears, click 'I Agree' or 'Accept' to proceed.",
            "Locate the 'Quick Search' or main search input field on the USPTO Patent Public Search page.",
            f"Click the search input field and type the following query: {query}",
            "Click the Search button or press Enter to execute the search.",
            "Wait for the search results table or list to appear. "
            "Confirm that patent titles and document numbers are visible.",
            "If results appear empty, try clicking 'All Patents' or switching to 'Patents' tab before retrying.",

            # ── Results extraction loop ────────────────────────────────────────
            f"You must open and extract data from at least {MIN_RESULTS_PER_SOURCE} individual patent documents.",

            "Click the title or document number link of the FIRST result to open the full patent document.",
            "Wait for the patent document page to fully load (title and abstract section must be visible).",
            "Extract from this page: full patent title, abstract text (first 4 sentences), "
            "patent number (e.g. US1234567B2), publication/document number, "
            "filing date, issue/publication date, assignee/owner, "
            "inventor names (all listed on the page), and the full current page URL.",
            "Click the browser back button and wait for the search results to reload.",

            "Click the title or document number link of the SECOND result.",
            "Wait for the document page to fully load.",
            "Extract: title, abstract (4 sentences), patent number, publication number, "
            "filing date, publication date, assignee, inventors, and current URL.",
            "Click back and wait for results to reload.",

            "Click the title or document number link of the THIRD result.",
            "Wait for the document page to fully load.",
            "Extract: title, abstract (4 sentences), patent number, publication number, "
            "filing date, publication date, assignee, inventors, and current URL.",
            "Click back and wait for results to reload.",

            "If a 4th result is visible and steps allow, click it, extract all fields, then go back.",
            "If a 5th result is visible and steps allow, click it and extract all fields.",

            # ── Final output ───────────────────────────────────────────────────
            "Compile all extracted patent records and return structured JSON under the key 'uspto'. "
            "Each record must include: title, abstract, patent_id, publication_number, "
            "filing_date, publication_date, assignee, inventors, link.",
        ]

        config = BrowserTaskConfig(
            instructions=instructions,
            start_url="https://ppubs.uspto.gov/pubwebapp/external.html",
            extract_schema=_build_extract_schema("uspto"),
            max_steps=MAX_STEPS_PER_SOURCE,
            mode="browser",
            wait_for_network_idle=True,
            screenshot_on_error=True,
        )

        logger.info(
            "[USPTO] Submitting browser task | steps=%d | max_steps=%d",
            len(instructions), MAX_STEPS_PER_SOURCE,
        )

        raw = self._client.run_browser_task(config)
        results = self._parse_results(raw, source_key="uspto", source="uspto")

        logger.info("[USPTO] Parsed %d results", len(results))
        return results

    # ── Private: Normalisation ─────────────────────────────────────────────────

    def _parse_results(
        self,
        raw: dict[str, Any],
        source_key: str,
        source: str,
    ) -> list[PatentResult]:
        """
        Normalise raw TinyFish structured output into PatentResult objects.

        TinyFish returns the extract_schema keys at the top level of the result
        dict.  We read the list under `source_key` and map fields defensively.
        """
        # TinyFish may nest results under the schema key or under "data" / "result"
        items: list[dict] = (
            safe_get(raw, source_key, default=None)
            or safe_get(raw, "data", source_key, default=None)
            or safe_get(raw, "result", source_key, default=None)
            or []
        )

        if not isinstance(items, list):
            logger.warning(
                "[%s] Unexpected result format (expected list, got %s). Raw keys: %s",
                source, type(items).__name__, list(raw.keys()),
            )
            return []

        if not items:
            logger.warning(
                "[%s] TinyFish returned an empty list under key '%s'. Raw: %s",
                source, source_key, str(raw)[:300],
            )
            return []

        results: list[PatentResult] = []

        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                logger.warning("[%s] Item #%d is not a dict: %s", source, idx, item)
                continue

            # Normalise inventors: accept string or list
            inventors_raw = item.get("inventors", "")
            if isinstance(inventors_raw, list):
                inventors = [str(i).strip() for i in inventors_raw if str(i).strip()]
            elif isinstance(inventors_raw, str):
                inventors = [i.strip() for i in inventors_raw.split(",") if i.strip()]
            else:
                inventors = []

            title = clean_whitespace(item.get("title") or "Untitled")
            abstract = truncate(clean_whitespace(item.get("abstract") or ""), 600)
            link = (item.get("link") or item.get("url") or "").strip()
            patent_id = (item.get("patent_id") or item.get("application_number") or "").strip()
            publication_number = (item.get("publication_number") or "").strip()
            filing_date = (item.get("filing_date") or "").strip()
            publication_date = (item.get("publication_date") or "").strip()
            assignee = clean_whitespace(item.get("assignee") or "")

            logger.debug(
                "[%s] Parsed item #%d | patent_id=%s | title=%s…",
                source, idx, patent_id, title[:50],
            )

            results.append(
                PatentResult(
                    title=title,
                    abstract=abstract,
                    link=link,
                    patent_id=patent_id,
                    publication_number=publication_number,
                    inventors=inventors,
                    filing_date=filing_date,
                    publication_date=publication_date,
                    assignee=assignee,
                    source=source,
                )
            )

        logger.info(
            "[%s] _parse_results: %d/%d items successfully parsed",
            source, len(results), len(items),
        )
        return results
