"""Indeed permitted RSS / public feed connector.

Does not bypass CAPTCHA, Cloudflare, or access restrictions.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

import httpx
from bs4 import BeautifulSoup

from ..models import CandidateProfile, RawJobListing
from .base import BaseConnector, ConnectorUnavailableError


class IndeedConnector(BaseConnector):
    source_name = "indeed"

    def fetch_jobs(self, profile: CandidateProfile) -> list[RawJobListing]:
        feeds = self.settings.indeed_public_feeds
        if not feeds:
            raise ConnectorUnavailableError(
                "No permitted Indeed RSS/feed URLs configured (INDEED_PUBLIC_RSS_FEEDS). "
                "Direct automated scraping of Indeed search pages is blocked by bot protection; "
                "configure an alert RSS feed or import exported listings via CSV."
            )

        out: list[RawJobListing] = []
        with httpx.Client(
            timeout=self.settings.request_timeout,
            headers={"User-Agent": self.settings.user_agent},
            follow_redirects=True,
        ) as client:
            for feed_url in feeds:
                resp = client.get(feed_url)
                if resp.status_code in {401, 403, 429}:
                    raise ConnectorUnavailableError(
                        f"Indeed feed returned HTTP {resp.status_code}; skipping without bypassing restrictions."
                    )
                resp.raise_for_status()
                root = ET.fromstring(resp.text)
                for item in root.findall(".//item"):
                    raw_title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    desc = BeautifulSoup(item.findtext("description") or "", "html.parser").get_text(" ", strip=True)
                    pub_date = (item.findtext("pubDate") or "").strip() or None
                    if not raw_title or not link:
                        continue
                    # Indeed RSS titles commonly look like "Java Developer - Company - Location"
                    parts = [p.strip() for p in raw_title.split(" - ")]
                    title = parts[0]
                    company = parts[1] if len(parts) >= 2 else "See Indeed Listing"
                    location = parts[2] if len(parts) >= 3 else None

                    out.append(
                        RawJobListing(
                            source_name="indeed",
                            title=title,
                            company=company,
                            location=location,
                            description=desc,
                            posted_at=pub_date,
                            job_url=link,
                            application_url=link,
                            raw_payload={"feed_url": feed_url},
                        )
                    )
        return out
