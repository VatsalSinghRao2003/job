"""Naukri.com permitted job-alert email ingestion via IMAP.

Preferred compliant integration: forward official Naukri job alert emails to a Gmail/IMAP
inbox and supply an App Password (NEVER your main email password and NEVER a Naukri password).
"""

from __future__ import annotations

import email
import imaplib
import re
from datetime import datetime, timedelta, timezone
from email.header import decode_header

from bs4 import BeautifulSoup

from ..models import CandidateProfile, RawJobListing
from .base import BaseConnector, ConnectorUnavailableError


def _decode_mime(value: str | None) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    decoded = []
    for chunk, charset in parts:
        if isinstance(chunk, bytes):
            decoded.append(chunk.decode(charset or "utf-8", errors="ignore"))
        else:
            decoded.append(str(chunk))
    return "".join(decoded)


class NaukriAlertsConnector(BaseConnector):
    source_name = "naukri"

    def fetch_jobs(self, profile: CandidateProfile) -> list[RawJobListing]:
        if not self.settings.imap_configured:
            raise ConnectorUnavailableError(
                "Naukri job-alert IMAP ingestion is not configured. Set ALERT_IMAP_HOST, "
                "ALERT_IMAP_USER, and ALERT_IMAP_PASSWORD (use a Gmail App Password) to ingest "
                "official Naukri job alerts without storing your Naukri password."
            )

        since_date = (datetime.now(timezone.utc) - timedelta(days=self.settings.alert_imap_lookback_days)).strftime(
            "%d-%b-%Y"
        )
        listings: list[RawJobListing] = []

        with imaplib.IMAP4_SSL(self.settings.alert_imap_host, self.settings.alert_imap_port) as mail:
            mail.login(self.settings.alert_imap_user, self.settings.alert_imap_password)
            mail.select(self.settings.alert_imap_folder, readonly=True)

            # Look for Naukri alert emails in lookback window
            typ, data = mail.search(None, f'(SINCE "{since_date}" FROM "naukri")')
            if typ != "OK" or not data or not data[0]:
                # Fallback search by subject in case emails were forwarded by the user
                typ, data = mail.search(None, f'(SINCE "{since_date}" SUBJECT "Naukri")')

            msg_ids = data[0].split() if typ == "OK" and data and data[0] else []
            for msg_id in msg_ids[-30:]:
                f_typ, msg_data = mail.fetch(msg_id, "(RFC822)")
                if f_typ != "OK" or not msg_data or not msg_data[0]:
                    continue
                raw_bytes = msg_data[0][1]
                if not isinstance(raw_bytes, (bytes, bytearray)):
                    continue
                msg = email.message_from_bytes(raw_bytes)
                msg_date = msg.get("Date")
                subject = _decode_mime(msg.get("Subject"))

                html_body = ""
                text_body = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        ctype = part.get_content_type()
                        payload = part.get_payload(decode=True)
                        if not payload:
                            continue
                        if ctype == "text/html":
                            html_body += payload.decode("utf-8", errors="ignore")
                        elif ctype == "text/plain":
                            text_body += payload.decode("utf-8", errors="ignore")
                else:
                    payload = msg.get_payload(decode=True)
                    if payload:
                        if msg.get_content_type() == "text/html":
                            html_body = payload.decode("utf-8", errors="ignore")
                        else:
                            text_body = payload.decode("utf-8", errors="ignore")

                listings.extend(
                    self.parse_alert_email(
                        html_body=html_body,
                        text_body=text_body,
                        email_date=msg_date,
                        subject=subject,
                    )
                )

        return listings

    def parse_alert_email(
        self,
        *,
        html_body: str = "",
        text_body: str = "",
        email_date: str | None = None,
        subject: str = "",
    ) -> list[RawJobListing]:
        """Extract job listings from a Naukri HTML or plain-text job alert email."""
        results: list[RawJobListing] = []
        seen_urls: set[str] = set()

        if html_body:
            soup = BeautifulSoup(html_body, "html.parser")
            for a in soup.find_all("a", href=True):
                href = str(a["href"]).strip()
                if "naukri.com/job-listings" not in href.lower():
                    continue
                clean_url = href.split("?")[0]
                if clean_url in seen_urls:
                    continue
                title = a.get_text(" ", strip=True)
                if not title or len(title) < 3 or title.lower() in {"apply", "view job", "apply now"}:
                    continue
                seen_urls.add(clean_url)

                # Extract surrounding card text for company, experience, salary, location
                parent_text = a.parent.get_text(" | ", strip=True) if a.parent else ""
                if len(parent_text) < 40 and a.parent and a.parent.parent:
                    parent_text = a.parent.parent.get_text(" | ", strip=True)

                exp_match = re.search(r"(\d+\s*(?:-|to|–)\s*\d+\s*(?:yrs?|years?)|\d+\+?\s*(?:yrs?|years?))", parent_text, re.I)
                sal_match = re.search(r"((?:₹|rs\.?|inr)?\s*\d+(?:\.\d+)?\s*(?:-|to|–)\s*\d+(?:\.\d+)?\s*(?:lpa|lacs?|lakhs?)|not disclosed)", parent_text, re.I)

                # Try extracting company name from segments after title
                company = "See Naukri Listing"
                segments = [s.strip() for s in parent_text.split("|") if s.strip()]
                for i, seg in enumerate(segments):
                    if title.lower() in seg.lower() and i + 1 < len(segments):
                        nxt = segments[i + 1]
                        if len(nxt) < 70 and not re.search(r"\d+\s*(?:yrs?|years?|lpa)", nxt, re.I):
                            company = nxt
                            break

                # Extract external job ID from Naukri slug (trailing numeric ID)
                id_match = re.search(r"-(\d{9,14})(?:$|\?)", href)

                results.append(
                    RawJobListing(
                        source_name="naukri",
                        title=title,
                        company=company,
                        description=parent_text[:600],
                        experience_text=exp_match.group(1) if exp_match else None,
                        salary_text=sal_match.group(1) if sal_match else None,
                        posted_at=email_date,
                        job_url=href,
                        application_url=href,
                        external_job_id=id_match.group(1) if id_match else None,
                        raw_payload={"alert_subject": subject, "ingested_via": "imap_alert"},
                    )
                )

        if not results and text_body:
            for m in re.finditer(r"https?://(?:www\.)?naukri\.com/job-listings[^\s]+", text_body):
                href = m.group(0).rstrip(".,;)")
                if href in seen_urls:
                    continue
                seen_urls.add(href)
                id_match = re.search(r"-(\d{9,14})(?:$|\?)", href)
                slug = href.split("/job-listings-")[-1].split("?")[0]
                title_guess = slug.replace("-", " ").title()[:80]
                results.append(
                    RawJobListing(
                        source_name="naukri",
                        title=title_guess or "Naukri Job Listing",
                        company="See Naukri Listing",
                        posted_at=email_date,
                        job_url=href,
                        application_url=href,
                        external_job_id=id_match.group(1) if id_match else None,
                        raw_payload={"alert_subject": subject, "ingested_via": "imap_alert_text"},
                    )
                )

        return results
