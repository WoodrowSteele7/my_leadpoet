#!/bin/bash
# Monitor LeadPoet Miner Performance and Score
# Usage: ./monitor_score.sh

echo "==================================================="
echo "LeadPoet Miner Performance Monitor"
echo "==================================================="
echo ""

# Check PM2 status
echo "📊 Miner Status:"
pm2 status | grep leadpoet-miner
echo ""

# Check recent activity
echo "📈 Recent Activity (Last 10 lines):"
tail -10 /root/leadpoet/logs/pm2-error.log | grep -E "INFO|SUCCESS|✅" | tail -5
echo ""

# Check for errors
echo "❌ Recent Errors (if any):"
tail -100 /root/leadpoet/logs/pm2-error.log | grep -E "ERROR|Failed|Payment Required" | tail -5
echo ""

# Check lead generation stats
echo "📋 Lead Generation Stats:"
if [ -f /root/leadpoet/logs/pm2-error.log ]; then
    echo "  - Successful scrapes (last 500 lines): $(tail -500 /root/leadpoet/logs/pm2-error.log | grep -c "✅ Firecrawl v2 scrape successful" 2>/dev/null || echo 0)"
    echo "  - Recent successes (last 5 min): $(tail -1000 /root/leadpoet/logs/pm2-error.log | grep "✅ Firecrawl v2 scrape successful" | tail -10 | wc -l 2>/dev/null || echo 0)"
    echo "  - Failed scrapes: $(grep -c "Failed to extract" /root/leadpoet/logs/pm2-error.log 2>/dev/null || echo 0)"
    echo "  - Payment errors: $(grep -c "Payment Required" /root/leadpoet/logs/pm2-error.log 2>/dev/null || echo 0)"
    echo ""
    echo "📅 Last 5 Successful Scrapes:"
    tail -1000 /root/leadpoet/logs/pm2-error.log | grep "✅ Firecrawl v2 scrape successful" | tail -5 | sed 's/.*successful for /  ✅ /' | sed 's/}.*//'
fi
echo ""

# Check configuration
echo "⚙️  Configuration:"
echo "  - Seed URLs: $(grep -c "https://" /root/leadpoet/miner_models/lead_sorcerer_main/icp_config.json 2>/dev/null || echo "N/A")"
echo "  - Max domains per run: $(grep "max_domains_per_run" /root/leadpoet/miner_models/lead_sorcerer_main/icp_config.json 2>/dev/null | grep -o '[0-9]*' || echo "N/A")"
echo ""

# Environment check
echo "🔑 API Keys Status:"
if [ -f /root/leadpoet/miner_models/lead_sorcerer_main/.env ]; then
    if grep -q "FIRECRAWL_KEY=fc-" /root/leadpoet/miner_models/lead_sorcerer_main/.env; then
        echo "  ✅ Firecrawl key configured"
    else
        echo "  ❌ Firecrawl key missing"
    fi
    if grep -q "OPENROUTER_KEY=sk-" /root/leadpoet/miner_models/lead_sorcerer_main/.env; then
        echo "  ✅ OpenRouter key configured"
    else
        echo "  ❌ OpenRouter key missing"
    fi
fi
echo ""

echo "==================================================="
echo "💡 Tips for High Score:"
echo "  1. Ensure Firecrawl has sufficient credits"
echo "  2. Monitor for 'Payment Required' errors"
echo "  3. Check that leads are being generated successfully"
echo "  4. Diverse seed URLs = better ICP matching = higher scores"
echo "==================================================="
