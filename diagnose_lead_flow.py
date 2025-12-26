#!/usr/bin/env python3
"""
Diagnostic script to trace lead flow through the pipeline and identify bottlenecks.
Run this to see exactly where leads are being filtered out.
"""

import json
import asyncio
from pathlib import Path
from miner_models.lead_sorcerer_main.main_leads import get_leads, is_bootstrap_mode, ensure_bootstrap_mode
from neurons.lead_validator import validate_and_score_lead
from neurons.lead_validator_strict import validate_lead_before_submit
from neurons.duplicate_detector import filter_duplicates
from neurons.lead_quality_scorer import filter_leads_by_quality_score

async def diagnose():
    print("\n" + "=" * 80)
    print("LEADPOET LEAD FLOW DIAGNOSTIC")
    print("=" * 80)
    
    # Check bootstrap mode
    ensure_bootstrap_mode()
    is_bootstrap = is_bootstrap_mode()
    print(f"\n[Bootstrap] Bootstrap mode: {'ACTIVE' if is_bootstrap else 'INACTIVE'}")
    
    # Step 1: Generate raw leads
    print("\n[Step 1] Generating raw leads...")
    print("-" * 80)
    raw_leads = await get_leads(5, industry="logistics", region=None)
    print(f"✓ Generated {len(raw_leads)} raw leads")
    if raw_leads:
        for i, lead in enumerate(raw_leads[:3], 1):
            print(f"  {i}. {lead.get('business', '?')} - {lead.get('full_name', '?')} ({lead.get('email', '?')})")
    
    if not raw_leads:
        print("✗ No leads generated! Check API keys and network connectivity.")
        return
    
    # Step 2: Duplicate detection
    print("\n[Step 2] Duplicate detection...")
    print("-" * 80)
    unique_leads, dups = filter_duplicates(raw_leads)
    print(f"✓ Unique: {len(unique_leads)}, Duplicates: {len(dups)}")
    
    if not unique_leads:
        print("✗ All leads filtered as duplicates!")
        return
    
    # Step 3: Lead validation & scoring
    print("\n[Step 3] Lead validation & scoring...")
    print("-" * 80)
    validated = []
    for lead in unique_leads:
        is_valid, score, rejection_reason, details = validate_and_score_lead(lead)
        status = "✓" if is_valid else "✗"
        print(f"  {status} {lead.get('business', '?'):30s} - Score: {score:.3f}, Valid: {is_valid}")
        if not is_valid:
            print(f"     Reason: {rejection_reason}")
        if is_valid:
            validated.append(lead)
    
    print(f"\n✓ Passed: {len(validated)}/{len(unique_leads)}")
    if not validated:
        print("✗ No leads passed validation!")
        return
    
    # Step 4: Strict validation
    print("\n[Step 4] Pre-submission strict validation...")
    print("-" * 80)
    strict_passed = []
    for lead in validated:
        is_valid, rejection_reason, normalized = validate_lead_before_submit(lead)
        status = "✓" if is_valid else "✗"
        print(f"  {status} {lead.get('business', '?'):30s} - Valid: {is_valid}")
        if not is_valid:
            print(f"     Reason: {rejection_reason}")
        if is_valid:
            strict_passed.append(normalized)
    
    print(f"\n✓ Passed: {len(strict_passed)}/{len(validated)}")
    if not strict_passed:
        print("✗ No leads passed strict validation!")
        return
    
    # Step 5: Quality scoring
    print("\n[Step 5] Quality scoring...")
    print("-" * 80)
    min_threshold = 0.55 if is_bootstrap else 0.65
    high_priority, standard, rejected = filter_leads_by_quality_score(
        strict_passed,
        min_threshold=min_threshold,
        high_priority_threshold=0.75 if is_bootstrap else 0.80
    )
    
    print(f"✓ High priority (≥0.75): {len(high_priority)}")
    print(f"✓ Standard (≥{min_threshold}): {len(standard)}")
    print(f"✗ Rejected (<{min_threshold}): {len(rejected)}")
    
    total_passed = len(high_priority) + len(standard)
    if total_passed == 0:
        print("\n✗ No leads passed quality scoring! This is the main bottleneck.")
        if rejected:
            print("\nRejected leads details:")
            for lead in rejected[:3]:
                score = lead.get('quality_score', 0.0)
                business = lead.get('business', '?')
                breakdown = lead.get('quality_score_breakdown', {})
                print(f"  • {business:30s} - Score: {score:.3f}")
                for key, val in breakdown.items():
                    if isinstance(val, dict):
                        cat = val.get('category', '?')
                        print(f"    - {key}: {cat}")
        return
    
    # Summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Raw leads:              {len(raw_leads)}")
    print(f"After dedup:            {len(unique_leads)} ({100*len(unique_leads)//len(raw_leads)}%)")
    print(f"After validation:       {len(validated)} ({100*len(validated)//len(unique_leads)}%)")
    print(f"After strict check:     {len(strict_passed)} ({100*len(strict_passed)//len(validated)}%)")
    print(f"After quality score:    {total_passed} ({100*total_passed//len(strict_passed)}%)")
    print("\nFinal leads ready for submission:")
    for i, lead in enumerate(high_priority + standard, 1):
        print(f"  {i}. {lead.get('business', '?'):30s} - {lead.get('full_name', '?')} ({lead.get('email', '?')})")
        score = lead.get('quality_score', 0.0)
        print(f"     Score: {score:.3f}")

if __name__ == "__main__":
    asyncio.run(diagnose())
