#!/usr/bin/env python3
"""
Generate high-quality leads from a list of company domains using Firecrawl.

- Reads domains from CLI (comma-separated) or a file of domains (one per line).
- Crawls each domain via Firecrawl with minimal quota usage (limited depth/pages, caching per day).
- Extracts lead info (name, title, email, company) from page text; keeps only emails matching the domain.
- Deduplicates and validates emails.
- Outputs JSON or CSV with fields: name, email, title, company.
- Logs counts for domains crawled, leads extracted, and errors.
- Uses .env for FIRECRAWL_KEY (and optional GSE_API_KEY, GSE_CX for future use).

Note: Firecrawl endpoint/params align with public API docs. Adjust if your account requires different hosts or options.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
CACHE_PATH = Path("data/firecrawl_cache.json")
DEFAULT_MAX_PAGES = 2  # keep quota low
FIRECRAWL_ENDPOINT = "https://api.firecrawl.dev/v1/scrape"
USER_AGENT = "Leadpoet-LeadsFetcher/1.0"

# Email regex: simple but effective for validation
EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)

# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------
@dataclass
class Lead:
    name: str
    email: str
    title: str
    company: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "name": self.name,
            "email": self.email,
            "title": self.title,
            "company": self.company,
        }

# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------
def load_cache() -> Dict[str, Dict]:
    if CACHE_PATH.exists():
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            logging.warning("Cache load failed; starting fresh")
    return {}


def save_cache(cache: Dict[str, Dict]) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(cache, f)


def today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def read_domains(args: argparse.Namespace) -> List[str]:
    domains: List[str] = []
    if args.domains:
        domains.extend([d.strip() for d in args.domains.split(",") if d.strip()])
    if args.domains_file:
        with open(args.domains_file, "r", encoding="utf-8") as f:
            for line in f:
                dom = line.strip()
                if dom:
                    domains.append(dom)
    # Normalize: strip scheme/path
    clean = []
    for d in domains:
        d = re.sub(r"^https?://", "", d, flags=re.IGNORECASE)
        d = d.split("/")[0]
        if d:
            clean.append(d.lower())
    # Deduplicate
    return sorted(set(clean))


# ---------------------------------------------------------------------------
# Firecrawl client
# ---------------------------------------------------------------------------
def crawl_domain(domain: str, api_key: str, cache: Dict[str, Dict], max_pages: int) -> Optional[str]:
    """Crawl a domain with Firecrawl, using cache per day to minimize quota."""
    cache_entry = cache.get(domain)
    if cache_entry and cache_entry.get("date") == today_str():
        return cache_entry.get("text")

    url = f"https://{domain}"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "User-Agent": USER_AGENT,
        "Content-Type": "application/json",
    }
    # Firecrawl v1 API format
    payload = {
        "url": url,
        "formats": ["markdown"],
    }
    try:
        resp = requests.post(FIRECRAWL_ENDPOINT, headers=headers, json=payload, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        # Extract text from response (v1 returns data.markdown or data.content)
        result_data = data.get("data", {})
        text = result_data.get("markdown") or result_data.get("content") or data.get("markdown") or data.get("content") or ""
        # Cache result
        cache[domain] = {"date": today_str(), "text": text}
        return text
    except Exception as e:
        logging.error("Firecrawl failed for %s: %s", domain, e)
        return None


# ---------------------------------------------------------------------------
# Lead extraction
# ---------------------------------------------------------------------------
def valid_email_for_domain(email: str, domain: str) -> bool:
    if not EMAIL_RE.fullmatch(email):
        return False
    return email.lower().endswith("@" + domain.lower()) or email.lower().endswith("." + domain.lower())


def extract_leads_from_text(text: str, domain: str, company: str) -> List[Lead]:
    """Extract leads from text by finding domain-matching emails and naive names/titles nearby."""
    leads: List[Lead] = []
    for match in EMAIL_RE.finditer(text or ""):
        email = match.group(0)
        if not valid_email_for_domain(email, domain):
            continue
        # Grab nearby text to infer a name/title (very lightweight heuristic)
        start = max(0, match.start() - 80)
        snippet = text[start:match.start()]
        name = infer_name(snippet)
        title = infer_title(snippet)
        leads.append(Lead(name=name, email=email, title=title, company=company))
    return leads


def infer_name(snippet: str) -> str:
    # Heuristic: take last 4 tokens before the email and title-case them
    tokens = re.findall(r"[A-Za-z]+", snippet)
    if not tokens:
        return ""
    name_tokens = tokens[-4:]
    name = " ".join(name_tokens).strip()
    return name.title() if name else ""


def infer_title(snippet: str) -> str:
    snippet_lower = snippet.lower()
    for kw in ("chief", "ceo", "founder", "cto", "cmo", "coo", "vp", "director", "head", "manager"):
        if kw in snippet_lower:
            return kw.upper() if len(kw) <= 4 else kw.title()
    return ""


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------
def write_json(leads: List[Lead], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump([lead.to_dict() for lead in leads], f, indent=2)


def write_csv(leads: List[Lead], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["name", "email", "title", "company"])
        writer.writeheader()
        for lead in leads:
            writer.writerow(lead.to_dict())


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------
def process_domains(domains: List[str], api_key: str, max_pages: int) -> Tuple[List[Lead], Dict[str, Dict]]:
    cache = load_cache()
    all_leads: Dict[str, Lead] = {}  # dedupe by email
    crawled = 0
    errors = 0

    for domain in domains:
        text = crawl_domain(domain, api_key, cache, max_pages)
        if text is None:
            errors += 1
            continue
        crawled += 1
        company = domain
        leads = extract_leads_from_text(text, domain, company)
        for lead in leads:
            # Deduplicate by email
            all_leads[lead.email.lower()] = lead

    save_cache(cache)
    logging.info("Domains crawled: %s", crawled)
    logging.info("Leads extracted (unique emails): %s", len(all_leads))
    logging.info("Errors: %s", errors)

    return list(all_leads.values()), {"crawled": crawled, "errors": errors, "leads": len(all_leads)}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate leads from company domains via Firecrawl")
    parser.add_argument("--domains", help="Comma-separated domains (e.g., example.com,acme.com)")
    parser.add_argument("--domains-file", help="Path to file with one domain per line")
    parser.add_argument("--output", default="data/leads.json", help="Output file path (json or csv)")
    parser.add_argument("--format", choices=["json", "csv"], default="json")
    parser.add_argument("--max-pages", type=int, default=DEFAULT_MAX_PAGES, help="Max pages per domain (Firecrawl limit)")
    args = parser.parse_args(argv)

    load_dotenv()
    api_key = os.getenv("FIRECRAWL_KEY")
    if not api_key:
        print("FIRECRAWL_KEY is required in .env", file=sys.stderr)
        return 1

    domains = read_domains(args)
    if not domains:
        print("No domains provided. Use --domains or --domains-file.", file=sys.stderr)
        return 1

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.info("Starting lead generation for %d domains", len(domains))

    leads, stats = process_domains(domains, api_key, args.max_pages)

    out_path = Path(args.output)
    if args.format == "json":
        write_json(leads, out_path)
    else:
        write_csv(leads, out_path)

    logging.info("Completed. Domains: %s, Leads: %s, Errors: %s", stats["crawled"], stats["leads"], stats["errors"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
