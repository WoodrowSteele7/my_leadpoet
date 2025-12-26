#!/bin/bash
# Quick verification script for fallback scraping implementation

echo "════════════════════════════════════════════════════════════════"
echo "FALLBACK SCRAPING VERIFICATION"
echo "════════════════════════════════════════════════════════════════"
echo ""

# Check that new methods exist in crawl.py
echo "1. Checking for new methods in crawl.py..."
if grep -q "async def _preflight_check_domain" /root/leadpoet/miner_models/lead_sorcerer_main/src/crawl.py; then
    echo "   ✅ _preflight_check_domain method exists"
else
    echo "   ❌ _preflight_check_domain method NOT FOUND"
    exit 1
fi

if grep -q "async def _fallback_scrape_plain_http" /root/leadpoet/miner_models/lead_sorcerer_main/src/crawl.py; then
    echo "   ✅ _fallback_scrape_plain_http method exists"
else
    echo "   ❌ _fallback_scrape_plain_http method NOT FOUND"
    exit 1
fi

# Check for preflight integration
echo ""
echo "2. Checking preflight integration..."
if grep -q "PREFLIGHT CHECK" /root/leadpoet/miner_models/lead_sorcerer_main/src/crawl.py; then
    echo "   ✅ Preflight check integrated before Firecrawl"
else
    echo "   ❌ Preflight check NOT integrated"
    exit 1
fi

# Check for fallback integration
echo ""
echo "3. Checking fallback scraping integration..."
if grep -q "FALLBACK: Connection error" /root/leadpoet/miner_models/lead_sorcerer_main/src/crawl.py; then
    echo "   ✅ Fallback scraping integrated in error handlers"
else
    echo "   ❌ Fallback scraping NOT integrated"
    exit 1
fi

# Check for new status reasons
echo ""
echo "4. Checking new status reasons..."
if grep -q "provider_load_failure" /root/leadpoet/miner_models/lead_sorcerer_main/src/crawl.py; then
    echo "   ✅ provider_load_failure status reason added"
else
    echo "   ❌ provider_load_failure status NOT added"
fi

if grep -q "preflight_skip_reason" /root/leadpoet/miner_models/lead_sorcerer_main/src/crawl.py; then
    echo "   ✅ preflight_skip_reason status reason added"
else
    echo "   ❌ preflight_skip_reason status NOT added"
fi

# Check BeautifulSoup4 is installed
echo ""
echo "5. Checking dependencies..."
if python3 -c "import bs4" 2>/dev/null; then
    echo "   ✅ BeautifulSoup4 (bs4) installed"
else
    echo "   ❌ BeautifulSoup4 NOT installed"
    exit 1
fi

if python3 -c "import httpx" 2>/dev/null; then
    echo "   ✅ httpx installed"
else
    echo "   ❌ httpx NOT installed"
    exit 1
fi

# Syntax check
echo ""
echo "6. Running Python syntax check..."
if python3 -m py_compile /root/leadpoet/miner_models/lead_sorcerer_main/src/crawl.py 2>/dev/null; then
    echo "   ✅ crawl.py has valid Python syntax"
else
    echo "   ❌ crawl.py has SYNTAX ERRORS"
    exit 1
fi

echo ""
echo "════════════════════════════════════════════════════════════════"
echo "VERIFICATION COMPLETE ✅"
echo "════════════════════════════════════════════════════════════════"
echo ""
echo "Implementation is ready. To test with a real domain:"
echo ""
echo "  # Monitor logs for fallback messages"
echo "  pm2 logs 0 --lines 50 | grep -E 'PREFLIGHT|FALLBACK|provider_load'"
echo ""
echo "  # Restart miner to apply changes"
echo "  pm2 restart 0"
echo ""
echo "Watch for these log messages:"
echo "  - ⚠️ PREFLIGHT SKIP: domain reason=..."
echo "  - 🔄 FALLBACK: Trying plain HTTP scrape for domain"
echo "  - ✅ FALLBACK SUCCESS: domain - extracted X members"
echo "  - ⚠️ PROVIDER LOAD FAILURE: domain - Firecrawl and fallback both failed"
echo ""
