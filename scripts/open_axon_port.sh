#!/bin/bash
# Leadpoet Miner Firewall Quick-Fix Script
# Opens port 8091 for validator connections

set -e

AXON_PORT=${AXON_PORT:-8091}

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║         LEADPOET MINER FIREWALL CONFIGURATION                  ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""
echo "Opening port $AXON_PORT for inbound TCP connections..."
echo ""

# ============================================================================
# UFW (Ubuntu/Debian)
# ============================================================================
if command -v ufw &> /dev/null; then
    echo "📍 Configuring UFW..."
    sudo ufw allow $AXON_PORT/tcp
    echo "✅ UFW rule added: allow $AXON_PORT/tcp"
    echo ""
fi

# ============================================================================
# iptables (Generic Linux)
# ============================================================================
if command -v iptables &> /dev/null; then
    echo "📍 Configuring iptables..."
    
    # Check if rule already exists
    if sudo iptables -C INPUT -p tcp --dport $AXON_PORT -j ACCEPT 2>/dev/null; then
        echo "ℹ️  iptables rule already exists"
    else
        sudo iptables -I INPUT -p tcp --dport $AXON_PORT -j ACCEPT
        echo "✅ iptables rule added: ACCEPT tcp dport $AXON_PORT"
        
        # Attempt to persist (Debian/Ubuntu)
        if command -v iptables-save &> /dev/null && [ -d /etc/iptables ]; then
            sudo iptables-save > /etc/iptables/rules.v4 2>/dev/null || true
            echo "✅ iptables rules persisted"
        fi
    fi
    echo ""
fi

# ============================================================================
# CLOUD FIREWALL REMINDER
# ============================================================================
echo "╔════════════════════════════════════════════════════════════════╗"
echo "║                    ⚠️  IMPORTANT REMINDER                      ║"
echo "╠════════════════════════════════════════════════════════════════╣"
echo "║  Local firewall configured, but you may also need to:          ║"
echo "║                                                                ║"
echo "║  🔹 AWS: Add inbound rule to Security Group                    ║"
echo "║     - Type: Custom TCP                                         ║"
echo "║     - Port: $AXON_PORT                                           ║"
echo "║     - Source: 0.0.0.0/0                                        ║"
echo "║                                                                ║"
echo "║  🔹 GCP: Add firewall rule                                     ║"
echo "║     - Target: All instances                                    ║"
echo "║     - Source IP: 0.0.0.0/0                                     ║"
echo "║     - Protocols: tcp:$AXON_PORT                                  ║"
echo "║                                                                ║"
echo "║  🔹 Azure: Add inbound security rule                           ║"
echo "║     - Service: Custom                                          ║"
echo "║     - Port: $AXON_PORT                                           ║"
echo "║     - Source: Any                                              ║"
echo "╚════════════════════════════════════════════════════════════════╝"
