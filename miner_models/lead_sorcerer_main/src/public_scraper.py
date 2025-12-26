"""
Public Content Scraper

Scrapes only publicly accessible information from websites, excluding:
- Personal identifiers
- Invented data
- Non-content-focused data

Extracts only:
- Main text
- Headings
- Sections

Never extracts:
- Footer contact blocks
- Team pages
- Author bios (unless article-author name only)

Removes:
- Navigation
- Cookie banners
- Social links
- Contact sections
"""

import os
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from firecrawl import Firecrawl


class PublicContentScraper:
    """Scraper for publicly accessible content only."""

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the public content scraper.

        Args:
            api_key: Firecrawl API key. If not provided, reads from FIRECRAWL_KEY env var.
        """
        self.api_key = api_key or os.environ.get("FIRECRAWL_KEY")
        if not self.api_key:
            raise ValueError("FIRECRAWL_KEY environment variable is required")
        
        self.firecrawl_client = Firecrawl(api_key=self.api_key)
        
        # Patterns to detect excluded content
        self.excluded_patterns = [
            r"contact\s+us",
            r"get\s+in\s+touch",
            r"reach\s+out",
            r"email\s*:",
            r"phone\s*:",
            r"tel\s*:",
            r"@\w+\.\w+",  # Email pattern
            r"\d{3}[-.\s]?\d{3}[-.\s]?\d{4}",  # Phone pattern
            r"team\s+page",
            r"our\s+team",
            r"meet\s+the\s+team",
            r"author\s+bio",
            r"about\s+the\s+author",
        ]
        
        # Compile regex patterns for efficiency
        self.excluded_regex = [re.compile(pattern, re.IGNORECASE) for pattern in self.excluded_patterns]

    def is_homepage(self, url: str) -> bool:
        """
        Determine if URL is a homepage.

        Args:
            url: URL to check

        Returns:
            True if URL is homepage, False otherwise
        """
        parsed = urlparse(url)
        path = parsed.path.strip("/")
        return not path or path == "index.html" or path == "index"

    def determine_page_type(self, url: str) -> str:
        """
        Determine the type of page based on URL.

        Args:
            url: URL to analyze

        Returns:
            Page type: "article", "company_homepage", or "generic_page"
        """
        if "/blog/" in url or "/article/" in url or "/post/" in url or "/news/" in url:
            return "article"
        elif self.is_homepage(url):
            return "company_homepage"
        else:
            return "generic_page"

    def _contains_excluded_content(self, text: str) -> bool:
        """
        Check if text contains excluded content patterns.

        Args:
            text: Text to check

        Returns:
            True if excluded content found, False otherwise
        """
        text_lower = text.lower()
        for pattern in self.excluded_regex:
            if pattern.search(text):
                return True
        return False

    def _clean_content(self, content: str) -> str:
        """
        Clean content by removing navigation, cookie banners, social links, contact sections.

        Args:
            content: Raw content to clean

        Returns:
            Cleaned content
        """
        lines = content.split("\n")
        cleaned_lines = []
        
        skip_section = False
        skip_count = 0
        
        for line in lines:
            line_stripped = line.strip()
            
            # Skip empty lines
            if not line_stripped:
                continue
            
            # Skip navigation indicators
            if any(keyword in line_stripped.lower() for keyword in [
                "navigation", "nav", "menu", "skip to", "cookie", "accept cookies",
                "privacy policy", "terms of service", "social media", "follow us",
                "share on", "like us on", "connect with", "contact us", "get in touch"
            ]):
                skip_section = True
                skip_count = 0
                continue
            
            # Skip contact sections (multiple lines)
            if self._contains_excluded_content(line_stripped):
                skip_section = True
                skip_count = 0
                continue
            
            # If we're in a skip section, continue skipping until we hit a heading
            if skip_section:
                # Reset on major heading (starts with #)
                if line_stripped.startswith("#"):
                    skip_section = False
                    skip_count = 0
                else:
                    skip_count += 1
                    # Stop skipping after 3 lines (likely moved past contact block)
                    if skip_count > 3:
                        skip_section = False
                        skip_count = 0
                    continue
            
            cleaned_lines.append(line)
        
        return "\n".join(cleaned_lines)

    def _extract_main_content(self, markdown_content: str, page_type: str) -> Dict[str, Any]:
        """
        Extract main text, headings, and sections from markdown content.

        Args:
            markdown_content: Markdown content from Firecrawl
            page_type: Type of page (article, company_homepage, generic_page)

        Returns:
            Dictionary with main_text, headings, and sections
        """
        lines = markdown_content.split("\n")
        
        main_text = []
        headings = []
        sections = []
        
        current_section = None
        current_content = []
        author_name_only = None  # For articles, store author name only
        
        for line in lines:
            line_stripped = line.strip()
            
            if not line_stripped:
                continue
            
            # For articles, extract author name only (not full bio)
            if page_type == "article":
                if "author" in line_stripped.lower() or "by " in line_stripped.lower():
                    # Extract just the name, not the bio
                    # Pattern: "By John Doe" or "Author: Jane Smith"
                    name_match = re.search(r"(?:by|author)[:\s]+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)", line_stripped, re.IGNORECASE)
                    if name_match:
                        author_name_only = name_match.group(1).strip()
                    continue  # Skip the full author line
            
            # Detect headings (markdown format)
            if line_stripped.startswith("#"):
                # Save previous section if exists
                if current_section and current_content:
                    sections.append({
                        "heading": current_section,
                        "content": "\n".join(current_content).strip()
                    })
                
                # Extract heading level and text
                heading_level = len(line_stripped) - len(line_stripped.lstrip("#"))
                heading_text = line_stripped.lstrip("#").strip()
                
                # Skip excluded section headings
                if self._contains_excluded_content(heading_text):
                    current_section = None
                    current_content = []
                    continue
                
                headings.append({
                    "level": heading_level,
                    "text": heading_text
                })
                
                current_section = heading_text
                current_content = []
            
            # Regular content
            else:
                # Skip excluded content
                if self._contains_excluded_content(line_stripped):
                    continue
                
                # Skip if it's clearly navigation or social (short lines with nav keywords)
                nav_keywords = ["home", "about", "services", "products", "blog", "contact"]
                social_keywords = ["facebook", "twitter", "linkedin", "instagram", "youtube", "share", "follow"]
                
                is_nav = any(keyword in line_stripped.lower() for keyword in nav_keywords) and len(line_stripped) < 50
                is_social = any(keyword in line_stripped.lower() for keyword in social_keywords) and len(line_stripped) < 100
                
                if is_nav or is_social:
                    continue
                
                main_text.append(line_stripped)
                if current_section:
                    current_content.append(line_stripped)
        
        # Save last section
        if current_section and current_content:
            sections.append({
                "heading": current_section,
                "content": "\n".join(current_content).strip()
            })
        
        result = {
            "main_text": "\n".join(main_text),
            "headings": headings,
            "sections": sections
        }
        
        # Add author name only for articles
        if page_type == "article" and author_name_only:
            result["author_name"] = author_name_only
        
        return result

    def _transform_content(self, extracted_content: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform raw text into structured format: summary, key points, topics, services.

        Args:
            extracted_content: Extracted content with main_text, headings, sections

        Returns:
            Transformed content with summary, key_points, topics, services
        """
        main_text = extracted_content.get("main_text", "")
        sections = extracted_content.get("sections", [])
        
        # Generate summary (first 200 words or first paragraph)
        summary = ""
        words = main_text.split()
        if words:
            summary = " ".join(words[:200])
            if len(words) > 200:
                summary += "..."
        
        # Extract key points from headings and first sentences of sections
        key_points = []
        for section in sections[:10]:  # Limit to 10 key points
            heading = section.get("heading", "")
            if heading:
                key_points.append(heading)
        
        # Extract topics from headings (H1, H2)
        topics = []
        for heading in extracted_content.get("headings", []):
            if heading.get("level", 0) <= 2:
                topics.append(heading.get("text", ""))
        
        # Extract services (look for service-related sections)
        services = []
        service_keywords = ["service", "solution", "offering", "product", "capability"]
        for section in sections:
            heading_lower = section.get("heading", "").lower()
            if any(keyword in heading_lower for keyword in service_keywords):
                # Extract first sentence or short description
                content = section.get("content", "")
                if content:
                    first_sentence = content.split(".")[0]
                    if first_sentence:
                        services.append(first_sentence.strip())
        
        return {
            "summary": summary,
            "key_points": key_points[:10],  # Limit to 10
            "topics": topics[:15],  # Limit to 15
            "services": services[:10]  # Limit to 10
        }

    def _enforce_schema(self, response: Dict[str, Any]) -> None:
        """
        Enforce schema by asserting no email, phone, or contact in response.

        Args:
            response: Response dictionary to check

        Raises:
            AssertionError: If email, phone, or contact found in response
        """
        # Convert response to string for checking, but exclude URL field
        response_copy = {k: v for k, v in response.items() if k != "url"}
        response_str = str(response_copy).lower()
        
        # Check for email patterns (but allow in URLs if any remain)
        email_pattern = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
        if re.search(email_pattern, response_str):
            raise AssertionError("Email found in response")
        
        # Check for phone patterns
        phone_pattern = r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b"
        if re.search(phone_pattern, response_str):
            raise AssertionError("Phone number found in response")
        
        # Check for contact keywords in context (not just the word "contact" in "contact us" sections)
        # We check for patterns that indicate contact information blocks
        contact_patterns = [
            r"contact\s+us",
            r"email\s*:",
            r"phone\s*:",
            r"tel\s*:",
            r"reach\s+out",
            r"get\s+in\s+touch",
        ]
        for pattern in contact_patterns:
            if re.search(pattern, response_str, re.IGNORECASE):
                raise AssertionError(f"Contact information pattern ('{pattern}') found in response")

    def scrape(self, url: str, max_content_length: int = 50000) -> Dict[str, Any]:
        """
        Scrape publicly accessible content from a URL.

        Args:
            url: URL to scrape
            max_content_length: Maximum content length to extract (default: 50000)

        Returns:
            Dictionary with scraped and processed content

        Raises:
            AssertionError: If schema enforcement fails (email/phone/contact found)
        """
        # Determine page type
        page_type = self.determine_page_type(url)
        
        # Skip team pages and contact pages
        url_lower = url.lower()
        if "/team" in url_lower or "/contact" in url_lower or "/people" in url_lower:
            return {
                "url": url,
                "page_type": page_type,
                "skipped": True,
                "reason": "Team or contact page excluded"
            }
        
        # Use Firecrawl with best practices
        # Single-page fetch, reader/markdown mode, cache, max content length
        scrape_params = {
            "url": url,
            "formats": ["markdown"],  # Use markdown/reader mode (best practice)
            "only_main_content": True,  # Focus on main content only
            "wait_for": 3000,  # 3-second wait for JavaScript content
            "max_age": 86400,  # 1 day cache (best practice: cache responses)
            "block_ads": True,  # Cleaner content
            "remove_base64_images": True,  # Smaller response size
        }
        
        # Scrape single page
        response = self.firecrawl_client.scrape(**scrape_params)
        
        # Extract markdown content
        markdown_content = ""
        if hasattr(response, "markdown") and response.markdown:
            markdown_content = response.markdown
        elif hasattr(response, "content") and response.content:
            markdown_content = response.content
        elif isinstance(response, dict) and "markdown" in response:
            markdown_content = response["markdown"]
        elif isinstance(response, dict) and "content" in response:
            markdown_content = response["content"]
        else:
            return {
                "url": url,
                "page_type": page_type,
                "error": "No content extracted from page"
            }
        
        # Limit content length
        if len(markdown_content) > max_content_length:
            markdown_content = markdown_content[:max_content_length]
        
        # Clean content
        cleaned_content = self._clean_content(markdown_content)
        
        # Extract main content (text, headings, sections)
        extracted_content = self._extract_main_content(cleaned_content, page_type)
        
        # Transform content
        transformed_content = self._transform_content(extracted_content)
        
        # Build final response
        result = {
            "url": url,
            "page_type": page_type,
            "main_text": extracted_content["main_text"],
            "headings": extracted_content["headings"],
            "sections": extracted_content["sections"],
            "summary": transformed_content["summary"],
            "key_points": transformed_content["key_points"],
            "topics": transformed_content["topics"],
            "services": transformed_content["services"],
        }
        
        # Add author name only for articles (if extracted)
        if "author_name" in extracted_content:
            result["author_name"] = extracted_content["author_name"]
        
        # Enforce schema (CRITICAL) - must be last step before returning
        self._enforce_schema(result)
        
        return result

