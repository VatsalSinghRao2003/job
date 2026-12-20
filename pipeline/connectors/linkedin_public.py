"""LinkedIn public hiring-post connector (RSS/permitted feeds + manual post parser).

IMPORTANT: Does NOT automate unauthorized logged-in scraping and NEVER stores LinkedIn passwords.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import httpx
from bs4 import BeautifulSoup

from ..models import CandidateProfile, RawJobListing
from .base import BaseConnector, ConnectorUnavailableError


def parse_recruiter_post_text(
    text: str,
    post_url: str,
    *,
    poster_name: str | None = None,
    shared_at: str | None = None,
    fallback_company: str | None = None,
) -> RawJobListing:
    """Extract structured job fields from a publicly shared recruiter/employee hiring post."""
    clean = re.sub(r"\s+", " ", text).strip()

    # Detect explicit URL inside post (apply link)
    urls = re.findall(r"https?://[^\s<>\"')]+", clean)
    apply_url = next((u for u in urls if "linkedin.com" not in u.lower()), post_url)

    # Role title heuristic
    title_match = re.search(
        r"(?:hiring(?:\s+for)?|looking\s+for|opening\s+for|role\s*[:\-])\s+(?:a\s+|an\s+)?([A-Za-z0-9\+\-\(\)/ ]{4,60}?)(?:\s+(?:at|in|with|for|\||-|,|who|with\s+\d)|\n|$)",
        clean,
        re.I,
    )
    title = title_match.group(1).strip() if title_match else "Java / Software Engineer (Recruiter Post)"

    company_match = re.search(r"\bat\s+([A-Z][A-Za-z0-9&\.\- ]{1,40}?)(?:\s+in\s+|\s*\||\s*,|\s*-|$)", clean)
    company = (
        company_match.group(1).strip()
        if company_match
        else (fallback_company or "See LinkedIn Post")
    )

    exp_match = re.search(
        r"(\d+(?:\.\d+)?\s*(?:-|to|–)\s*\d+(?:\.\d+)?\s*(?:yrs?|years?)|\d+\+?\s*(?:yrs?|years?)|fresher(?:s)?)",
        clean,
        re.I,
    )
    loc_match = re.search(
        r"\b(Jaipur|Ahmedabad|Bengaluru|Bangalore|Pune|Hyderabad|Gurgaon|Gurugram|Noida|Mumbai|Remote|Hybrid)\b",
        clean,
        re.I,
    )

    return RawJobListing(
        source_name="linkedin_public",
        title=title,
        company=company,
        location=loc_match.group(1).title() if loc_match else None,
        experience_text=exp_match.group(1) if exp_match else None,
        description=clean,
        shared_at=shared_at,
        posted_at=shared_at,
        job_url=post_url,
        application_url=apply_url,
        is_recruiter_post=True,
        recruiter_name=poster_name,
        raw_payload={"source_type": "recruiter_post", "extracted_apply_url": apply_url},
    )


class LinkedInPublicConnector(BaseConnector):
    source_name = "linkedin_public"

    def fetch_jobs(self, profile: CandidateProfile) -> list[RawJobListing]:
        feeds = self.settings.linkedin_public_feeds
        if not feeds:
            raise ConnectorUnavailableError(
                "No public LinkedIn hiring-post RSS feeds configured (LINKEDIN_PUBLIC_RSS_FEEDS). "
                "Automated logged-in scraping is intentionally disabled for compliance. "
                "Use the Recruiter Posts quick-paste tool in the dashboard or add permitted public RSS feeds."
            )

        out: list[RawJobListing] = []
        with httpx.Client(
            timeout=self.settings.request_timeout,
            headers={"User-Agent": self.settings.user_agent},
            follow_redirects=True,
        ) as client:
            for feed_url in feeds:
                resp = client.get(feed_url)
                resp.raise_for_status()
                root = ET.fromstring(resp.text)
                for item in root.findall(".//item"):
                    title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    desc = BeautifulSoup(item.findtext("description") or "", "html.parser").get_text(" ", strip=True)
                    pub_date = (item.findtext("pubDate") or "").strip() or None
                    author = (item.findtext("author") or "").strip() or None
                    if not link:
                        continue
                    parsed = parse_recruiter_post_text(
                        f"{title}. {desc}",
                        link,
                        poster_name=author,
                        shared_at=pub_date,
                    )
                    out.append(parsed)
        return out
