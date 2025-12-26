#!/bin/bash
# Leadpoet Miner Startup Script for PM2
# Enhanced with axon endpoint configuration

set -e

cd /root/leadpoet
source venv/bin/activate

# ============================================================================
# AXON ENDPOINT CONFIGURATION
# ============================================================================

# Auto-detect public IP if not set
if [ -z "$AXON_IP" ]; then
    echo "🔍 Auto-detecting public IP..."
    AXON_IP=$(curl -s https://api.ipify.org || curl -s ifconfig.me || echo "")
    if [ -z "$AXON_IP" ]; then
        echo "❌ ERROR: Could not auto-detect public IP"
        echo "   Please set AXON_IP environment variable manually"
        exit 1
    fi
    echo "✅ Detected public IP: $AXON_IP"
fi

# Set default port if not specified
AXON_PORT=${AXON_PORT:-18091}

# Display configuration
echo ""
echo "╔════════════════════════════════════════════════════════════════╗"
echo "║              LEADPOET MINER AXON CONFIGURATION                 ║"
echo "╠════════════════════════════════════════════════════════════════╣"
echo "║  External IP:   $AXON_IP"
echo "║  External Port: $AXON_PORT"
echo "║  Wallet:        toffee / toffee_hotkey"
echo "║  Network:       finney (mainnet)"
echo "║  NetUID:        71"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

# ============================================================================
# LAUNCH MINER WITH EXPLICIT AXON ENDPOINT
# ============================================================================

exec python neurons/miner.py \
  --wallet_name toffee \
  --wallet_hotkey toffee_hotkey \
  --netuid 71 \
  --subtensor_network finney \
  --axon_ip "$AXON_IP" \
    --axon_port "$AXON_PORT" \
    ${ENABLE_CURATION:+--enable_curation}
