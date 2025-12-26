#!/usr/bin/env python3
"""Fix indentation error in crawl.py line 1239"""

import re

# Read the file
with open('/root/leadpoet/miner_models/lead_sorcerer_main/src/crawl.py', 'r') as f:
    lines = f.readlines()

# Fix line 1239 (index 1238) - remove excess indentation
# The line has too many spaces before self.logger.info
if len(lines) > 1238:
    line_1239 = lines[1238]
    # Check if it's the problematic line
    if 'FRESH SCRAPE' in line_1239:
        # Replace the incorrectly indented line with proper indentation (12 spaces, 3 levels)
        lines[1238] = '            self.logger.info(f"🌐 FRESH SCRAPE: {normalized_domain} - initiating Firecrawl extraction")\n'
        print(f"✅ Fixed line 1239 indentation")
    else:
        print(f"⚠️ Line 1239 doesn't match expected pattern: {line_1239[:50]}")
else:
    print(f"❌ File doesn't have enough lines")

# Write back
with open('/root/leadpoet/miner_models/lead_sorcerer_main/src/crawl.py', 'w') as f:
    f.writelines(lines)

print("✅ File updated")
