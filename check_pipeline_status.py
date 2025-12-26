#!/usr/bin/env python3
"""
Simple status check for lead pipeline configuration
"""

import os
import sys
from pathlib import Path

print("\n" + "=" * 80)
print("LEADPOET MINER STATUS CHECK")
print("=" * 80)

# Check environment
print("\n[Environment]")
print(f"  FIRECRAWL_API_KEY: {'✓' if os.environ.get('FIRECRAWL_API_KEY') else '✗ MISSING'}")
print(f"  OPENROUTER_KEY: {'✓' if os.environ.get('OPENROUTER_KEY') else '✗ MISSING'}")
print(f"  SCRAPINGDOG_API_KEY: {'✓' if os.environ.get('SCRAPINGDOG_API_KEY') else '✗ MISSING'}")

# Check bootstrap mode file
print("\n[Bootstrap Mode]")
bootstrap_file = Path("/tmp/leadpoet_bootstrap_mode.json")
if bootstrap_file.exists():
    print(f"  ✓ Bootstrap mode file exists")
    try:
        import json
        data = json.loads(bootstrap_file.read_text())
        import time
        start_ts = data.get('start_ts')
        elapsed_hours = (time.time() - start_ts) / 3600
        print(f"  ✓ Active for: {elapsed_hours:.1f} hours (max 48h)")
    except Exception as e:
        print(f"  ✗ Error reading bootstrap file: {e}")
else:
    print(f"  ✗ Bootstrap mode NOT active")
    print(f"     → This is likely why lead pool is empty!")
    print(f"     → Miner startup will activate it automatically")

# Check data directory
print("\n[Data Files]")
data_dir = Path("/root/leadpoet/data")
if data_dir.exists():
    leads_file = data_dir / "leads.json"
    verified_file = data_dir / "verified_leads.jsonl"
    print(f"  leads.json: {'✓' if leads_file.exists() else '✗'}")
    if leads_file.exists():
        import json
        try:
            leads = json.loads(leads_file.read_text())
            print(f"    → {len(leads) if isinstance(leads, list) else 'N/A'} leads in pool")
        except:
            print(f"    → Unable to read")
    print(f"  verified_leads.jsonl: {'✓' if verified_file.exists() else '✗'}")
    if verified_file.exists():
        try:
            count = sum(1 for _ in verified_file.open())
            print(f"    → {count} verified leads")
        except:
            print(f"    → Unable to read")
else:
    print(f"  ✗ Data directory missing")

# Check recent miner status
print("\n[Miner Configuration]")
print(f"  Quality score threshold: 0.65 (normal) or 0.55 (bootstrap)")
print(f"  Daily submission cap: 20 (normal) or 30 (bootstrap)")
print(f"  ICP focus: logistics, freight, 3pl, warehousing, transportation")

print("\n" + "=" * 80)
print("NEXT STEPS")
print("=" * 80)
print("""
1. Ensure all API keys are set:
   export FIRECRAWL_API_KEY="your_key"
   export OPENROUTER_KEY="your_key"
   export SCRAPINGDOG_API_KEY="your_key"

2. Start the miner:
   python neurons/miner.py --wallet_name miner --wallet_hotkey default --netuid 71 --subtensor.network finney

3. Bootstrap mode will activate automatically on first start
   → Check /tmp/leadpoet_bootstrap_mode.json

4. Monitor logs:
   grep -i "\\[Pipeline\\]\\|\\[Quality\\]\\|\\[Submission\\]" miner.log
   
5. After miner runs, check lead pool:
   python3 check_status.py
""")

print("=" * 80 + "\n")
