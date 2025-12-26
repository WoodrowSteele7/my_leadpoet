import requests
import csv
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

HEADERS = {"User-Agent": "LeadpoetResearchBot/1.0"}

def save_seeds_to_csv(seeds, filename="validated_seeds.csv"):
    if not seeds:
        print("No seeds to save.")
        return

    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["seed_url", "pages", "quality_score"]
        )

        writer.writeheader()

        for seed in seeds:
            writer.writerow({
                "seed_url": seed["seed_url"],
                # join list into readable string
                "pages": ";".join(seed["pages"]),
                "quality_score": seed["quality_score"]
            })

    print(f"✅ Saved {len(seeds)} seeds to {filename}")

def is_valid_business_site(url):
    parsed = urlparse(url)
    if not parsed.scheme.startswith("http"):
        return False

    blocked = ["linkedin.com", "facebook.com", "twitter.com",
               "crunchbase.com", "apollo.io", "zoominfo.com"]

    return not any(b in parsed.netloc for b in blocked)

def load_seeds_from_csv(path):
    seeds = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            row["pages"] = row["pages"].split(";")
            row["quality_score"] = float(row["quality_score"])
            seeds.append(row)
    return seeds


def extract_key_pages(base_url):
    try:
        r = requests.get(base_url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(r.text, "html.parser")

        pages = set()
        for a in soup.select("a[href]"):
            href = a["href"].lower()
            # Only include pages with APPROVED keywords (leadership, management, team, about)
            # EXCLUDE contact, careers, sales, blog, press, news (per ICP config)
            if any(k in href for k in ["leadership", "management", "team", "about"]):
                pages.add(urljoin(base_url, href))

        return list(pages)
    except Exception:
        return []


def score_seed(url, pages):
    score = 0.2 if url.startswith("https://") else 0
    score += min(len(pages) * 0.15, 0.6)
    return round(score, 2)


def build_seed(url):
    pages = extract_key_pages(url)
    score = score_seed(url, pages)

    if score < 0.5:
        return None

    return {
        "seed_url": url,
        "pages": pages,
        "quality_score": score
    }


def save_seeds_to_csv(seeds, filename="validated_seeds.csv"):
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["seed_url", "pages", "quality_score"]
        )
        writer.writeheader()
        for seed in seeds:
            writer.writerow({
                "seed_url": seed["seed_url"],
                "pages": ";".join(seed["pages"]),
                "quality_score": seed["quality_score"]
            })

    print(f"✅ Saved {len(seeds)} seeds to {filename}")


# -------- RUN --------

seed_urls = [
    "https://stripe.com",
    "https://notion.so",
    "https://shopify.com"
]

validated_seeds = []

for url in seed_urls:
    if is_valid_business_site(url):
        seed = build_seed(url)
        if seed:
            validated_seeds.append(seed)

save_seeds_to_csv(validated_seeds)
