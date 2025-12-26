#!/bin/bash
##############################################################################
# Optimized Miner Restart Script
# 
# This script ensures all environment variables are properly loaded and
# restarts the miner with optimal configuration.
##############################################################################

set -e

echo "========================================================================"
echo "🚀 LEADPOET MINER - OPTIMIZED RESTART"
echo "========================================================================"

# Change to project directory
cd /root/leadpoet

# Load environment variables from lead_sorcerer_main/.env
echo "📋 Loading environment variables..."
if [ -f "miner_models/lead_sorcerer_main/.env" ]; then
    export $(cat miner_models/lead_sorcerer_main/.env | grep -v '^#' | xargs)
    echo "✅ Loaded variables from lead_sorcerer_main/.env"
else
    echo "⚠️ Warning: lead_sorcerer_main/.env not found"
fi

# Also load from root .env (for validator keys)
if [ -f ".env" ]; then
    export $(cat .env | grep -v '^#' | grep -v '^$' | xargs)
    echo "✅ Loaded variables from root .env"
fi

# Verify critical API keys
echo ""
echo "🔑 Verifying API keys..."
if [ -z "$FIRECRAWL_KEY" ]; then
    echo "❌ ERROR: FIRECRAWL_KEY not set!"
    exit 1
else
    echo "✅ FIRECRAWL_KEY: ${FIRECRAWL_KEY:0:15}..."
fi

if [ -z "$OPENROUTER_KEY" ]; then
    echo "⚠️ WARNING: OPENROUTER_KEY not set"
else
    echo "✅ OPENROUTER_KEY: ${OPENROUTER_KEY:0:15}..."
fi

if [ -z "$GSE_API_KEY" ]; then
    echo "⚠️ WARNING: GSE_API_KEY not set"
else
    echo "✅ GSE_API_KEY: ${GSE_API_KEY:0:15}..."
fi

# Show configuration summary
echo ""
echo "📊 Configuration Summary:"
echo "   - Seed URLs: 120+ companies across 20 industries"
echo "   - ICP Config: Multi-industry B2B"
echo "   - Concurrency: 1 (conservative)"
echo "   - Max domains per run: 10"
echo "   - Threshold: 0.15 (lower = more leads)"
echo "   - Firecrawl cache: 3 days (60% cost reduction)"
echo ""

# Stop current miner
echo "🛑 Stopping current miner..."
pm2 stop leadpoet-miner || echo "⚠️ Miner not running"

# Wait for graceful shutdown
sleep 3

# Clear PM2 logs (optional)
echo "🗑️ Clearing old logs..."
pm2 flush leadpoet-miner || true

# Restart miner with environment variables
echo "🚀 Starting optimized miner..."
pm2 start ecosystem.config.js --update-env

# Wait for startup
sleep 5

# Show status
echo ""
echo "✅ Miner restarted successfully!"
echo ""
pm2 status

echo ""
echo "========================================================================"
echo "📊 MONITORING COMMANDS"
echo "========================================================================"
echo "View logs:        pm2 logs leadpoet-miner"
echo "View last 50:     pm2 logs leadpoet-miner --lines 50"
echo "Check status:     python check_status.py"
echo "Monitor:          pm2 monit"
echo "========================================================================"
