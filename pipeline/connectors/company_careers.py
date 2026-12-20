"""Official company career-page connector supporting public ATS APIs & RSS/JSON-LD."""

from __future__ import annotations

import html as html_lib
import json
import re
import xml.etree.ElementTree as ET
from typing import Any

import httpx
from bs4 import BeautifulSoup

from ..models import CandidateProfile, CompanyWatchlistItem, RawJobListing
from .base import BaseConnector, ConnectorUnavailableError

_ROLE_RELEVANCE_TERMS = (
    "java",
    "spring",
    "backend",
    "back-end",
    "back end",
    "software engineer",
    "software developer",
    "sde",
    "full stack",
    "fullstack",
    "application developer",
    "programmer analyst",
    "platform engineer",
    "microservices",
    "api",
)

_INDIA_OR_REMOTE_TERMS = (
    "india",
    "jaipur",
    "ahmedabad",
    "bengaluru",
    "bangalore",
    "pune",
    "hyderabad",
    "gurgaon",
    "gurugram",
    "noida",
    "mumbai",
    "delhi",
    "remote",
    "anywhere",
    "chennai",
    "kolkata",
    "coimbatore",
    "thiruvananthapuram",
)


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    unescaped = html_lib.unescape(raw)
    return BeautifulSoup(unescaped, "html.parser").get_text(" ", strip=True)


def _is_relevant_title(title: str, keywords: list[str]) -> bool:
    low = title.lower()
    if any(t in low for t in _ROLE_RELEVANCE_TERMS):
        return True
    return any(k.lower() in low for k in keywords if len(k) >= 4)


def _matches_india_or_remote(location: str | None) -> bool:
    if not location or not location.strip():
        return True  # Never drop unknown location
    low = location.lower()
    return any(t in low for t in _INDIA_OR_REMOTE_TERMS)


class CompanyCareersConnector(BaseConnector):
    source_name = "company_careers"

    def __init__(self, settings, storage=None, watchlist: list[CompanyWatchlistItem] | None = None) -> None:
        super().__init__(settings, storage)
        self._explicit_watchlist = watchlist
        self.company_errors: dict[str, str] = {}

    def fetch_jobs(self, profile: CandidateProfile) -> list[RawJobListing]:
        watchlist = (
            self._explicit_watchlist
            if self._explicit_watchlist is not None
            else (self.storage.load_watchlist() if self.storage else [])
        )
        active = [c for c in watchlist if c.active]
        if not active:
            raise ConnectorUnavailableError("No active companies in company_watchlist.")

        collected: list[RawJobListing] = []
        self.company_errors = {}

        with httpx.Client(
            timeout=self.settings.request_timeout,
            headers={"User-Agent": self.settings.user_agent, "Accept": "application/json, text/html, application/xml"},
            follow_redirects=True,
        ) as client:
            for company in active:
                try:
                    if company.ats_type == "greenhouse":
                        items = self._fetch_greenhouse(client, company, profile)
                    elif company.ats_type == "lever":
                        items = self._fetch_lever(client, company, profile)
                    elif company.ats_type == "ashby":
                        items = self._fetch_ashby(client, company, profile)
                    elif company.ats_type == "smartrecruiters":
                        items = self._fetch_smartrecruiters(client, company, profile)
                    elif company.ats_type == "rss":
                        items = self._fetch_rss(client, company, profile)
                    elif company.ats_type == "custom_html":
                        items = self._fetch_json_ld(client, company, profile)
                    else:
                        continue
                    collected.extend(items)
                except Exception as exc:
                    self.company_errors[company.company_name] = str(exc)

        if not collected and self.company_errors and len(self.company_errors) == len(active):
            summary = "; ".join(f"{k}: {v[:80]}" for k, v in list(self.company_errors.items())[:3])
            raise RuntimeError(f"All company career boards failed: {summary}")

        return collected

    def _fetch_greenhouse(
        self, client: httpx.Client, company: CompanyWatchlistItem, profile: CandidateProfile
    ) -> list[RawJobListing]:
        board = company.ats_identifier or company.career_url.rstrip("/").split("/")[-1]
        resp = client.get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", params={"content": "true"})
        resp.raise_for_status()
        data = resp.json()
        out: list[RawJobListing] = []
        for job in data.get("jobs") or []:
            title = str(job.get("title") or "").strip()
            location = str((job.get("location") or {}).get("name") or "").strip() or None
            if not _is_relevant_title(title, profile.search_keywords):
                continue
            if not _matches_india_or_remote(location):
                continue
            abs_url = str(job.get("absolute_url") or "")
            if not abs_url:
                continue
            out.append(
                RawJobListing(
                    source_name=f"career_page:{company.company_name}",
                    title=title,
                    company=company.company_name,
                    location=location,
                    description=_strip_html(job.get("content")),
                    posted_at=job.get("updated_at") or job.get("first_published"),
                    updated_by_employer_at=job.get("updated_at"),
                    job_url=abs_url,
                    application_url=abs_url,
                    external_job_id=str(job.get("id") or ""),
                    is_official=True,
                    raw_payload={"ats": "greenhouse", "board": board},
                )
            )
        return out

    def _fetch_lever(
        self, client: httpx.Client, company: CompanyWatchlistItem, profile: CandidateProfile
    ) -> list[RawJobListing]:
        site = company.ats_identifier or company.career_url.rstrip("/").split("/")[-1]
        resp = client.get(f"https://api.lever.co/v0/postings/{site}", params={"mode": "json"})
        resp.raise_for_status()
        postings = resp.json()
        if not isinstance(postings, list):
            return []
        out: list[RawJobListing] = []
        for job in postings:
            title = str(job.get("text") or "").strip()
            cats = job.get("categories") or {}
            location = str(cats.get("location") or "").strip() or None
            if not _is_relevant_title(title, profile.search_keywords):
                continue
            if not _matches_india_or_remote(location):
                continue
            url = str(job.get("hostedUrl") or "")
            if not url:
                continue
            desc = job.get("descriptionPlain") or _strip_html(job.get("description"))
            out.append(
                RawJobListing(
                    source_name=f"career_page:{company.company_name}",
                    title=title,
                    company=company.company_name,
                    location=location,
                    description=desc,
                    posted_at=job.get("createdAt"),
                    job_url=url,
                    application_url=str(job.get("applyUrl") or url),
                    external_job_id=str(job.get("id") or ""),
                    is_official=True,
                    raw_payload={"ats": "lever", "site": site, "team": cats.get("team")},
                )
            )
        return out

    def _fetch_ashby(
        self, client: httpx.Client, company: CompanyWatchlistItem, profile: CandidateProfile
    ) -> list[RawJobListing]:
        board = company.ats_identifier or company.career_url.rstrip("/").split("/")[-1]
        resp = client.get(f"https://api.ashbyhq.com/posting-api/job-board/{board}")
        resp.raise_for_status()
        data = resp.json()
        out: list[RawJobListing] = []
        for job in data.get("jobs") or []:
            title = str(job.get("title") or "").strip()
            location = str(job.get("location") or "").strip() or None
            if job.get("isRemote") and (not location or "remote" not in location.lower()):
                location = f"{location} (Remote)" if location else "Remote"
            if not _is_relevant_title(title, profile.search_keywords):
                continue
            if not _matches_india_or_remote(location):
                continue
            url = str(job.get("jobUrl") or "")
            if not url:
                continue
            out.append(
                RawJobListing(
                    source_name=f"career_page:{company.company_name}",
                    title=title,
                    company=company.company_name,
                    location=location,
                    description=job.get("descriptionPlain") or _strip_html(job.get("descriptionHtml")),
                    posted_at=job.get("publishedAt"),
                    job_url=url,
                    application_url=str(job.get("applyUrl") or url),
                    external_job_id=str(job.get("id") or ""),
                    is_official=True,
                    raw_payload={"ats": "ashby", "board": board},
                )
            )
        return out

    def _fetch_smartrecruiters(
        self, client: httpx.Client, company: CompanyWatchlistItem, profile: CandidateProfile
    ) -> list[RawJobListing]:
        ident = company.ats_identifier or company.career_url.rstrip("/").split("/")[-1]
        resp = client.get(
            f"https://api.smartrecruiters.com/v1/companies/{ident}/postings",
            params={"limit": "100"},
        )
        resp.raise_for_status()
        data = resp.json()
        out: list[RawJobListing] = []
        for job in data.get("content") or []:
            title = str(job.get("name") or "").strip()
            loc_obj = job.get("location") or {}
            loc_parts = [loc_obj.get("city"), loc_obj.get("region"), loc_obj.get("country")]
            location = ", ".join(str(p) for p in loc_parts if p) or None
            if loc_obj.get("remote"):
                location = f"{location} (Remote)" if location else "Remote"
            if not _is_relevant_title(title, profile.search_keywords):
                continue
            if not _matches_india_or_remote(location):
                continue
            jid = str(job.get("id") or "")
            url = f"https://jobs.smartrecruiters.com/{ident}/{jid}" if jid else company.career_url
            out.append(
                RawJobListing(
                    source_name=f"career_page:{company.company_name}",
                    title=title,
                    company=company.company_name,
                    location=location,
                    posted_at=job.get("releasedDate"),
                    job_url=url,
                    application_url=url,
                    external_job_id=jid,
                    is_official=True,
                    raw_payload={"ats": "smartrecruiters", "company_id": ident},
                )
            )
        return out

    def _fetch_rss(
        self, client: httpx.Client, company: CompanyWatchlistItem, profile: CandidateProfile
    ) -> list[RawJobListing]:
        resp = client.get(company.career_url)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        out: list[RawJobListing] = []
        for item in root.findall(".//item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = _strip_html(item.findtext("description"))
            pub = (item.findtext("pubDate") or "").strip() or None
            if not title or not link:
                continue
            if not _is_relevant_title(title, profile.search_keywords):
                continue
            out.append(
                RawJobListing(
                    source_name=f"career_page:{company.company_name}",
                    title=title,
                    company=company.company_name,
                    description=desc,
                    posted_at=pub,
                    job_url=link,
                    application_url=link,
                    is_official=True,
                    raw_payload={"ats": "rss"},
                )
            )
        return out

    def _fetch_json_ld(
        self, client: httpx.Client, company: CompanyWatchlistItem, profile: CandidateProfile
    ) -> list[RawJobListing]:
        resp = client.get(company.career_url)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        out: list[RawJobListing] = []
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "")
            except Exception:
                continue
            nodes = data if isinstance(data, list) else [data]
            for node in nodes:
                if not isinstance(node, dict) or node.get("@type") != "JobPosting":
                    continue
                title = str(node.get("title") or "").strip()
                if not title or not _is_relevant_title(title, profile.search_keywords):
                    continue
                loc_val: str | None = None
                job_loc = node.get("jobLocation")
                if isinstance(job_loc, dict):
                    addr = job_loc.get("address") or {}
                    if isinstance(addr, dict):
                        loc_val = ", ".join(
                            str(x)
                            for x in [addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")]
                            if x
                        ) or None
                url = str(node.get("url") or company.career_url)
                out.append(
                    RawJobListing(
                        source_name=f"career_page:{company.company_name}",
                        title=title,
                        company=company.company_name,
                        location=loc_val,
                        description=_strip_html(node.get("description")),
                        posted_at=node.get("datePosted"),
                        job_url=url,
                        application_url=url,
                        external_job_id=str(node.get("identifier", {}).get("value", "")) if isinstance(node.get("identifier"), dict) else None,
                        is_official=True,
                        raw_payload={"ats": "json_ld"},
                    )
                )
        return out
