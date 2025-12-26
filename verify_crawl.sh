#!/bin/bash
# Verification Mode Test Script
# Usage: ./verify_crawl.sh <domain>

DOMAIN=${1:-"forwardair.com"}

echo "========================================================================"
echo "🔍 CRAWL VERIFICATION MODE TEST"
echo "========================================================================"
echo "Domain: $DOMAIN"
echo "Mode: VERIFY (fresh scrape, expanded URLs, relaxed filters)"
echo ""

# Enable verification mode
export LEADPOET_VERIFY_MODE=1

# Run a single crawl via the orchestrator in verify mode
# Create minimal test ICP config
cat > /tmp/verify_test_config.json << 'EOF'
{
  "name": "Verify Mode Test",
  "industry": "Logistics",
  "specific_urls": [],
  "role_priority": {
    "director": 3,
    "manager": 2
  }
}
EOF

echo "📋 ICP Config:"
cat /tmp/verify_test_config.json
echo ""
echo "========================================================================"
echo "🚀 Starting verification crawl..."
echo "========================================================================"

# Construct minimal input for crawl tool
cat > /tmp/verify_crawl_input.json << EOF
{
  "lead_records": [
    {
      "lead_id": "verify_test_001",
      "domain": "$DOMAIN",
      "provenance": {"source": "verify_mode_test"}
    }
  ],
  "icp_config": $(cat /tmp/verify_test_config.json)
}
EOF

# Run crawl tool directly with verification mode enabled
cd /root/leadpoet
python3 -c "
import asyncio
import json
import os
import sys

# Enable verify mode
os.environ['LEADPOET_VERIFY_MODE'] = '1'

# Import crawl tool
from miner_models.lead_sorcerer_main.src.crawl import CrawlTool

async def test_verify():
    with open('/tmp/verify_crawl_input.json', 'r') as f:
        payload = json.load(f)
    
    tool = CrawlTool()
    result = await tool.run(payload)
    
    # Print results
    print('\\n' + '='*72)
    print('📊 VERIFICATION RESULTS')
    print('='*72)
    
    lead_records = result.get('data', {}).get('lead_records', [])
    print(f'✅ Leads returned: {len(lead_records)}')
    
    if lead_records:
        for i, record in enumerate(lead_records[:2]):
            domain = record.get('domain', 'N/A')
            contacts = record.get('contacts', [])
            status = record.get('status', 'N/A')
            print(f'\\n📄 Record {i+1}:')
            print(f'   Domain: {domain}')
            print(f'   Status: {status}')
            print(f'   Contacts: {len(contacts)}')
            if contacts:
                for j, contact in enumerate(contacts[:3]):
                    name = contact.get('full_name', 'N/A')
                    role = contact.get('role', 'N/A')
                    email = contact.get('email', 'N/A')
                    print(f'      Contact {j+1}: {name} - {role} ({email})')
    
    metrics = result.get('metrics', {})
    print(f'\\n📈 Metrics:')
    print(f'   Count In: {metrics.get(\"count_in\", 0)}')
    print(f'   Count Out: {metrics.get(\"count_out\", 0)}')
    print(f'   Duration: {metrics.get(\"duration_ms\", 0)}ms')
    
    errors = result.get('errors', [])
    if errors:
        print(f'\\n⚠️  Errors: {len(errors)}')
        for err in errors[:3]:
            print(f'   - {err.get(\"code\")}: {err.get(\"message\", \"\")[:100]}')
    
    print('='*72)
    
    # Write full result to file
    with open('/tmp/verify_result.json', 'w') as f:
        json.dump(result, f, indent=2)
    print('\\n💾 Full result saved to: /tmp/verify_result.json')

asyncio.run(test_verify())
" 2>&1 | tee /tmp/verify_test_output.log

echo ""
echo "========================================================================"
echo "✅ Verification complete"
echo "========================================================================"
echo "Logs saved to: /tmp/verify_test_output.log"
echo "Results saved to: /tmp/verify_result.json"
echo ""
echo "📋 Quick Log Views:"
echo "  # Show contact parsing decisions:"
echo "  cat /tmp/verify_test_output.log | grep -E '(ACCEPTED|DROPPED|DUPLICATE) member'"
echo ""
echo "  # Show drop reason summary:"
echo "  cat /tmp/verify_test_output.log | grep 'Drop breakdown'"
echo ""
echo "  # Show acceptance filter diagnostics:"
echo "  cat /tmp/verify_test_output.log | grep -E '(VERIFY_MODE.*contacts but|REJECTED:)'"
echo ""
echo "  # Full verify-mode context:"
echo "  cat /tmp/verify_test_output.log | grep -E '(VERIFY|Evidence snippet|Contacts parsed|URLs:|ACCEPTED|DROPPED)'"
