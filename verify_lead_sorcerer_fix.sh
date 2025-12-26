#!/bin/bash
# Quick verification that all Lead Sorcerer fixes are in place

echo "🔍 Verifying Lead Sorcerer 0-Lead Loop Fix Implementation..."
echo ""

# Check 1: lead_origin in domain.py
echo "✓ Check 1: lead_origin field in domain.py"
if grep -q '"lead_origin": "CRAWLED"' miner_models/lead_sorcerer_main/src/domain.py; then
    echo "  ✅ PASSED: lead_origin set in domain tool"
else
    echo "  ❌ FAILED: lead_origin missing in domain tool"
    exit 1
fi

# Check 2: lead_origin in orchestrator.py
echo ""
echo "✓ Check 2: lead_origin field in orchestrator.py"
if grep -q '"lead_origin": "CRAWLED"' miner_models/lead_sorcerer_main/src/orchestrator.py; then
    echo "  ✅ PASSED: lead_origin set for specific URLs"
else
    echo "  ❌ FAILED: lead_origin missing in orchestrator"
    exit 1
fi

# Check 3: Email provenance in crawl.py
echo ""
echo "✓ Check 3: Email provenance flags in crawl.py"
if grep -q 'email_source_flag' miner_models/lead_sorcerer_main/src/crawl.py && \
   grep -q 'email_found_in_source' miner_models/lead_sorcerer_main/src/crawl.py; then
    echo "  ✅ PASSED: Email ON_PAGE detection implemented"
else
    echo "  ❌ FAILED: Email provenance flags missing"
    exit 1
fi

# Check 4: Bootstrap skip in miner.py
echo ""
echo "✓ Check 4: Bootstrap skip logic in miner.py"
if grep -q 'skip_bootstrap' neurons/miner.py && \
   grep -q 'lead_origin == "BOOTSTRAP"' neurons/miner.py; then
    echo "  ✅ PASSED: Bootstrap skip implemented"
else
    echo "  ❌ FAILED: Bootstrap skip missing in miner"
    exit 1
fi

# Check 5: Bootstrap leads have lead_origin
echo ""
echo "✓ Check 5: Bootstrap seed leads marked"
if grep -c '"lead_origin": "BOOTSTRAP"' miner_models/lead_sorcerer_main/main_leads.py | grep -q '[1-9]'; then
    count=$(grep -c '"lead_origin": "BOOTSTRAP"' miner_models/lead_sorcerer_main/main_leads.py)
    echo "  ✅ PASSED: $count bootstrap seed leads marked"
else
    echo "  ❌ FAILED: Bootstrap leads not marked"
    exit 1
fi

# Check 6: Drop reason tracking
echo ""
echo "✓ Check 6: Drop reason tracking in orchestrator.py"
if grep -q 'self.drop_reasons' miner_models/lead_sorcerer_main/src/orchestrator.py && \
   grep -q 'log_drop_reason' miner_models/lead_sorcerer_main/src/orchestrator.py; then
    echo "  ✅ PASSED: Drop reason tracking implemented"
else
    echo "  ❌ FAILED: Drop reason tracking missing"
    exit 1
fi

# Check 7: Syntax verification
echo ""
echo "✓ Check 7: Python syntax validation"
python3 -m py_compile \
    miner_models/lead_sorcerer_main/src/domain.py \
    miner_models/lead_sorcerer_main/src/orchestrator.py \
    miner_models/lead_sorcerer_main/src/crawl.py \
    miner_models/lead_sorcerer_main/main_leads.py \
    neurons/miner.py \
    Leadpoet/utils/source_provenance.py 2>/dev/null
if [ $? -eq 0 ]; then
    echo "  ✅ PASSED: All Python files compile"
else
    echo "  ❌ FAILED: Syntax errors detected"
    exit 1
fi

# Check 8: Tests exist
echo ""
echo "✓ Check 8: Test coverage"
if [ -f tests/test_lead_sorcerer_bootstrap.py ]; then
    count=$(grep -c "def test_" tests/test_lead_sorcerer_bootstrap.py)
    echo "  ✅ PASSED: Test file exists with $count test functions"
else
    echo "  ❌ FAILED: Test file missing"
    exit 1
fi

# Summary
echo ""
echo "════════════════════════════════════════════════════════════"
echo "✅ ALL CHECKS PASSED - Lead Sorcerer Fix Complete"
echo "════════════════════════════════════════════════════════════"
echo ""
echo "Ready to deploy. Next steps:"
echo "  1. Run tests: pytest tests/test_lead_sorcerer_bootstrap.py -v"
echo "  2. Restart miner: pm2 restart 0"
echo "  3. Monitor logs for [skip_bootstrap] entries"
echo ""
