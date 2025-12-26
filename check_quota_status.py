#!/usr/bin/env python3
"""
Quick script to check if Google Search API quota has reset.
Looks for successful searches and domain discovery in recent logs.
"""

import subprocess
import sys
from datetime import datetime

def check_quota_status():
    """Check if Google Search API quota has reset by examining recent logs."""
    
    print("\n" + "="*70)
    print("🔍 Google Search API Quota Status Check")
    print("="*70)
    
    # Get recent logs
    try:
        result = subprocess.run(
            ["pm2", "logs", "leadpoet-miner", "--lines", "200", "--nostream"],
            capture_output=True,
            text=True,
            timeout=10
        )
        logs = result.stdout + result.stderr
    except Exception as e:
        print(f"❌ Error getting logs: {e}")
        return
    
    # Check for rate limit errors (quota still exhausted)
    rate_limit_count = logs.count("429") + logs.count("Rate limit") + logs.count("Too Many Requests")
    
    # Check for successful searches
    successful_searches = logs.count("scored domains") - logs.count("0 scored domains")
    domains_found = logs.count("total results") - logs.count("0 total results")
    leads_generated = logs.count("Sourced") - logs.count("Sourced 0")
    
    # Extract recent relevant log lines
    relevant_lines = []
    for line in logs.split('\n'):
        if any(keyword in line for keyword in [
            "429", "Rate limit", "scored domains", "total results", 
            "Processed.*domains", "Sourced.*leads", "Search failed"
        ]):
            relevant_lines.append(line)
    
    # Show last 10 relevant lines
    print("\n📋 Recent Activity (last 10 relevant log entries):")
    print("-" * 70)
    for line in relevant_lines[-10:]:
        # Clean up PM2 log format
        if "leadpoet |" in line:
            line = line.split("leadpoet |", 1)[-1].strip()
        if line:
            print(f"  {line[:100]}")  # Truncate long lines
    
    print("\n" + "-" * 70)
    print("📊 Status Summary:")
    print("-" * 70)
    
    # Determine status
    if rate_limit_count > 0:
        print(f"⚠️  Rate Limit Errors Found: {rate_limit_count}")
        print("   → Quota likely still exhausted")
    else:
        print("✅ No rate limit errors in recent logs")
    
    if successful_searches > 0:
        print(f"✅ Successful Domain Scoring: {successful_searches} instances")
        print("   → Quota appears to be available!")
    else:
        print("⚠️  No successful domain scoring found")
    
    if domains_found > 0:
        print(f"✅ Domains Discovered: {domains_found} instances")
    else:
        print("⚠️  No domains discovered yet")
    
    if leads_generated > 0:
        print(f"✅ Leads Generated: {leads_generated} instances")
        print("   → Quota is working and leads are being created!")
    else:
        print("⚠️  No leads generated yet")
    
    # Final verdict
    print("\n" + "="*70)
    if rate_limit_count == 0 and (successful_searches > 0 or domains_found > 0):
        print("🎉 QUOTA HAS RESET - Miner is working!")
        print("   Check 'python3 check_status.py' for detailed stats")
    elif rate_limit_count > 0:
        print("⏳ Quota still exhausted - waiting for reset")
        print("   Quota resets at midnight Pacific Time (UTC-8)")
    else:
        print("🤔 Status unclear - check logs manually")
        print("   Run: pm2 logs leadpoet-miner --lines 50")
    print("="*70 + "\n")

if __name__ == "__main__":
    check_quota_status()

