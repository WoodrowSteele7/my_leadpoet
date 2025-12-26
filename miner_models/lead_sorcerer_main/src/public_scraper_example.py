"""
Example usage of PublicContentScraper

This demonstrates how to use the public content scraper to extract
only publicly accessible information from websites and format results
in a professional leadpoet_result structure saved to leadpoet_results.json.
"""

import os
import sys
from pathlib import Path
import csv
import time

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from public_scraper import PublicContentScraper


def example_sync_scrape():
    """
    Example of synchronous scraping with results formatted as leadpoet_result.

    Scrapes URLs from collected_urls.csv and saves structured results to leadpoet_results.csv.
    """
    # Initialize scraper (reads FIRECRAWL_KEY from environment)
    scraper = PublicContentScraper()

    # Load URLs from CSV
    urls = []
    try:
        with open("collected_urls.csv", "r") as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                if row.get("url"):
                    urls.append(row["url"])
    except FileNotFoundError:
        print("Error: collected_urls.csv not found. Please generate it first.")
        return

    if not urls:
        print("No URLs found in collected_urls.csv")
        return

    results_data = []  # List to hold results in leadpoet_result format

    for url in urls:
        print(f"\n{'='*60}")
        print(f"Scraping: {url}")
        print(f"{'='*60}")

        try:
            result = scraper.scrape(url)

            if result.get("skipped"):
                print(f"Skipped: {result.get('reason')}")
                # Create minimal leadpoet_result for skipped
                leadpoet_result = {
                    "entity_type": "unknown",
                    "company_name": "",
                    "website": url,
                    "description": f"Skipped: {result.get('reason', '')}",
                    "industry": "",
                    "sub_industry": "",
                    "company_type": "",
                    "ownership_type": "",
                    "hq_region": "",
                    "founded_year": "",
                    "number_of_locations": "",
                    "services": [],
                    "key_topics": [],
                    "confidence": 0.0
                }
                results_data.append(leadpoet_result)
                continue

            if result.get("error"):
                print(f"Error: {result.get('error')}")
                # Create minimal leadpoet_result for errors
                leadpoet_result = {
                    "entity_type": "unknown",
                    "company_name": "",
                    "website": url,
                    "description": f"Error: {result.get('error', '')}",
                    "industry": "",
                    "sub_industry": "",
                    "company_type": "",
                    "ownership_type": "",
                    "hq_region": "",
                    "founded_year": "",
                    "number_of_locations": "",
                    "services": [],
                    "key_topics": [],
                    "confidence": 0.0
                }
                results_data.append(leadpoet_result)
                continue

            print(f"Page Type: {result['page_type']}")
            print(f"Summary: {result['summary'][:200]}..." if result.get('summary') else "No summary")
            print(f"Key Points: {len(result.get('key_points', []))} found")
            print(f"Topics: {len(result.get('topics', []))} found")
            print(f"Services: {len(result.get('services', []))} found")
            print(f"Headings: {len(result.get('headings', []))} found")
            print(f"Sections: {len(result.get('sections', []))} found")

            # Schema enforcement passed (no personal identifiers)
            print("✅ Schema enforcement passed - no personal identifiers found")

            # Map scraper results to leadpoet_result format
            page_type = result.get("page_type")

            # Infer entity_type based on page_type for more accurate labeling
            if page_type == "company_homepage":
                entity_type = "company"
            elif page_type == "article":
                entity_type = "article"
            else:
                entity_type = "unknown"

            # Extract company_name from first heading text (not the whole dict)
            company_name = ""
            headings = result.get("headings", [])
            if headings:
                first_heading = headings[0]
                if isinstance(first_heading, dict):
                    company_name = first_heading.get("text", "") or ""
                else:
                    company_name = str(first_heading)

            # Build richer leadpoet_result with both summary and full content
            leadpoet_result = {
                "entity_type": entity_type,
                "company_name": company_name,
                "website": url,
                # Short overview
                "description": result.get("summary", "") or result.get("main_text", ""),
                # Additional structured content for more complete information
                "page_type": page_type,
                "summary": result.get("summary", ""),
                "main_text": result.get("main_text", ""),
                "headings": result.get("headings", []),
                "sections": result.get("sections", []),
                "key_points": result.get("key_points", []),
                "topics": result.get("topics", []),
                "services": result.get("services", []),
                # Placeholder business meta fields (can be enriched later)
                "industry": "",
                "sub_industry": "",
                "company_type": "",
                "ownership_type": "",
                "hq_region": "",
                "founded_year": "",
                "number_of_locations": "",
                # Confidence score for successful scrapes
                "confidence": 0.9,
            }

            results_data.append(leadpoet_result)

            # Simple throttle to reduce Firecrawl rate limit issues
            time.sleep(8)

        except AssertionError as e:
            print(f"❌ Schema enforcement failed: {e}")
            leadpoet_result = {
                "entity_type": "unknown",
                "company_name": "",
                "website": url,
                "description": f"Schema enforcement failed: {str(e)}",
                "industry": "",
                "sub_industry": "",
                "company_type": "",
                "ownership_type": "",
                "hq_region": "",
                "founded_year": "",
                "number_of_locations": "",
                "services": [],
                "key_topics": [],
                "confidence": 0.0
            }
            results_data.append(leadpoet_result)
        except Exception as e:
            # Handle rate limit errors a bit more gracefully
            error_msg = str(e)
            print(f"❌ Unexpected error while scraping {url}: {error_msg}")

            # If we hit a rate limit, wait and try once more before giving up
            if "rate limit" in error_msg.lower():
                print("Detected rate limit error from Firecrawl, waiting 65 seconds and retrying once...")
                time.sleep(65)
                try:
                    retry_result = scraper.scrape(url)

                    # Map retry_result in the same way as above
                    page_type = retry_result.get("page_type")
                    if page_type == "company_homepage":
                        entity_type = "company"
                    elif page_type == "article":
                        entity_type = "article"
                    else:
                        entity_type = "unknown"

                    company_name = ""
                    headings = retry_result.get("headings", [])
                    if headings:
                        first_heading = headings[0]
                        if isinstance(first_heading, dict):
                            company_name = first_heading.get("text", "") or ""
                        else:
                            company_name = str(first_heading)

                    leadpoet_result = {
                        "entity_type": entity_type,
                        "company_name": company_name,
                        "website": url,
                        "description": retry_result.get("summary", "") or retry_result.get("main_text", ""),
                        "page_type": page_type,
                        "summary": retry_result.get("summary", ""),
                        "main_text": retry_result.get("main_text", ""),
                        "headings": retry_result.get("headings", []),
                        "sections": retry_result.get("sections", []),
                        "key_points": retry_result.get("key_points", []),
                        "topics": retry_result.get("topics", []),
                        "services": retry_result.get("services", []),
                        "industry": "",
                        "sub_industry": "",
                        "company_type": "",
                        "ownership_type": "",
                        "hq_region": "",
                        "founded_year": "",
                        "number_of_locations": "",
                        "confidence": 0.9,
                    }

                    results_data.append(leadpoet_result)

                except Exception as retry_error:
                    print(f"❌ Retry after rate limit also failed: {retry_error}")
                    leadpoet_result = {
                        "entity_type": "unknown",
                        "company_name": "",
                        "website": url,
                        "description": f"Unexpected error after retry: {str(retry_error)}",
                        "industry": "",
                        "sub_industry": "",
                        "company_type": "",
                        "ownership_type": "",
                        "hq_region": "",
                        "founded_year": "",
                        "number_of_locations": "",
                        "services": [],
                        "key_topics": [],
                        "confidence": 0.0,
                    }
                    results_data.append(leadpoet_result)
            else:
            leadpoet_result = {
                "entity_type": "unknown",
                "company_name": "",
                "website": url,
                "description": f"Unexpected error: {str(e)}",
                "industry": "",
                "sub_industry": "",
                "company_type": "",
                "ownership_type": "",
                "hq_region": "",
                "founded_year": "",
                "number_of_locations": "",
                "services": [],
                "key_topics": [],
                    "confidence": 0.0,
            }
            results_data.append(leadpoet_result)

    # Save results to JSON
    try:
        import json
        with open("leadpoet_results.json", "w", encoding="utf-8") as jsonfile:
            json.dump(results_data, jsonfile, indent=2, ensure_ascii=False)

        print(f"\n✅ Successfully processed {len(results_data)} URLs.")
        print("Results saved to leadpoet_results.json")

    except Exception as e:
        print(f"❌ Error saving results: {e}")


if __name__ == "__main__":
    # Check for API key
    if not os.environ.get("FIRECRAWL_KEY"):
        print("❌ Error: FIRECRAWL_KEY environment variable not set")
        print("Please set it with: export FIRECRAWL_KEY='your-api-key'")
        print("Get your key from: https://firecrawl.dev")
        exit(1)
    
    example_sync_scrape()

