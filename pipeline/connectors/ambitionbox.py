"""AmbitionBox public listing connector.

Polite public access only — never bypasses login, CAPTCHA, rate limits, or anti-bot checks.
Preserves exact Naukri application links whenever present.
"""

from __future__ import annotations

import json
import re
from urllib.parse import quote_plus, urljoin

import httpx
from bs4 import BeautifulSoup

from ..models import CandidateProfile, RawJobListing
from .base import BaseConnector, ConnectorUnavailableError


def _looks_blocked(status_code: int, text: str) -> bool:
    if status_code in {401, 403, 429, 503}:
        return True
    low = text[:4000].lower()
    return any(
        marker in low
        for marker in ["captcha", "verify you are human", "cloudflare", "access denied", "just a moment..."]
    )


class AmbitionBoxConnector(BaseConnector):
    source_name = "ambitionbox"

    def fetch_jobs(self, profile: CandidateProfile) -> list[RawJobListing]:
        queries = (profile.search_keywords or ["Java Developer"])[:2]
        listings: list[RawJobListing] = []
        blocked_reasons: list[str] = []

        headers = {
            "User-Agent": self.settings.user_agent,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-IN,en;q=0.9",
        }

        with httpx.Client(timeout=self.settings.request_timeout, headers=headers, follow_redirects=True) as client:
            for query in queries:
                slug = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")
                url = f"https://www.ambitionbox.com/jobs/{slug}-jobs?q={quote_plus(query)}"
                resp = client.get(url)
                if _looks_blocked(resp.status_code, resp.text):
                    blocked_reasons.append(f"HTTP {resp.status_code} / bot protection on {url}")
                    continue
                if resp.status_code != 200:
                    blocked_reasons.append(f"HTTP {resp.status_code} for query '{query}'")
                    continue

                parsed = self.parse_html(resp.text, base_url=url)
                listings.extend(parsed)

        if not listings and blocked_reasons:
            raise ConnectorUnavailableError(
                "AmbitionBox automated access is currently blocked or JS-gated "
                f"({blocked_reasons[0]}). Export listings as CSV or paste job URLs in the dashboard "
                "— Naukri links will be preserved."
            )

        return listings

    def parse_html(self, html_content: str, base_url: str = "https://www.ambitionbox.com") -> list[RawJobListing]:
        """Parse AmbitionBox JSON-LD JobPosting entries or public HTML cards."""
        soup = BeautifulSoup(html_content, "html.parser")
        results: list[RawJobListing] = []

        # Strategy 1: Structured JSON-LD JobPosting
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                payload = json.loads(script.string or "")
            except Exception:
                continue
            nodes = payload if isinstance(payload, list) else [payload]
            for node in nodes:
                if not isinstance(node, dict) or node.get("@type") != "JobPosting":
                    continue
                title = str(node.get("title") or "").strip()
                org = node.get("hiringOrganization") or {}
                company = str(org.get("name") if isinstance(org, dict) else org or "").strip()
                job_url = urljoin(base_url, str(node.get("url") or ""))
                if not title or not company or not job_url:
                    continue

                # Preserve exact Naukri link if referenced inside description or sameAs
                naukri_url = None
                desc_raw = str(node.get("description") or "")
                naukri_match = re.search(r"https?://(?:www\.)?naukri\.com/job-listings[^\s\"'<>]+", desc_raw)
                if naukri_match:
                    naukri_url = naukri_match.group(0)

                loc = None
                jl = node.get("jobLocation")
                if isinstance(jl, dict):
                    addr = jl.get("address") or {}
                    if isinstance(addr, dict):
                        loc = ", ".join(
                            str(p) for p in [addr.get("addressLocality"), addr.get("addressRegion")] if p
                        ) or None

                exp_text = None
                exp_req = node.get("experienceRequirements")
                if isinstance(exp_req, dict) and exp_req.get("monthsOfExperience"):
                    yrs = round(float(exp_req["monthsOfExperience"]) / 12.0, 1)
                    exp_text = f"{yrs:g}+ years"
                elif isinstance(exp_req, str):
                    exp_text = exp_req

                results.append(
                    RawJobListing(
                        source_name="ambitionbox",
                        title=title,
                        company=company,
                        location=loc,
                        experience_text=exp_text,
                        description=BeautifulSoup(desc_raw, "html.parser").get_text(" ", strip=True),
                        posted_at=node.get("datePosted"),
                        job_url=job_url,
                        application_url=naukri_url or job_url,
                        raw_payload={"has_naukri_link": bool(naukri_url), "naukri_url": naukri_url},
                    )
                )

        if results:
            return results

        # Strategy 2: Public job card DOM (if server-rendered)
        for card in soup.select("[data-testid='job-card'], .jobsInfoCardCont, article"):
            title_el = card.select_one("a.title, h2 a, a[href*='/jobs/']")
            if not title_el:
                continue
            title = title_el.get_text(" ", strip=True)
            href = title_el.get("href") or ""
            job_url = urljoin(base_url, str(href))
            company_el = card.select_one(".company, [data-testid='company-name'], .subtitle")
            company = company_el.get_text(" ", strip=True) if company_el else "Unknown Company"
            exp_el = card.select_one(".experience, [data-testid='experience']")
            sal_el = card.select_one(".salary, [data-testid='salary']")
            loc_el = card.select_one(".location, [data-testid='location']")

            # Explicitly preserve Naukri application link if present inside card
            naukri_anchor = card.select_one("a[href*='naukri.com']")
            naukri_url = str(naukri_anchor.get("href")) if naukri_anchor and naukri_anchor.get("href") else None

            if not title or not job_url:
                continue
            results.append(
                RawJobListing(
                    source_name="ambitionbox",
                    title=title,
                    company=company,
                    location=loc_el.get_text(" ", strip=True) if loc_el else None,
                    experience_text=exp_el.get_text(" ", strip=True) if exp_el else None,
                    salary_text=sal_el.get_text(" ", strip=True) if sal_el else None,
                    job_url=job_url,
                    application_url=naukri_url or job_url,
                    raw_payload={"naukri_url": naukri_url} if naukri_url else {},
                )
            )

        return results
