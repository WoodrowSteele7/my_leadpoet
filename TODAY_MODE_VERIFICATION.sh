#!/bin/bash
# TODAY_MODE_VERIFICATION.sh
# Verify that all Today Mode implementations are in place

set +e  # Don't exit on first failure

echo "🔍 TODAY MODE VERIFICATION"
echo "=================================="
echo ""

PASS_COUNT=0
FAIL_COUNT=0

# Function to check if a file contains a pattern
check_pattern() {
    local file=$1
    local pattern=$2
    local description=$3
    
    if grep -q "$pattern" "$file" 2>/dev/null; then
        echo "✅ $description"
        ((PASS_COUNT++))
    else
        echo "❌ $description ($file)"
        ((FAIL_COUNT++))
    fi
}

# Function to check if a file exists
check_file() {
    local file=$1
    local description=$2
    
    if [ -f "$file" ]; then
        echo "✅ $description"
        ((PASS_COUNT++))
    else
        echo "❌ $description"
        ((FAIL_COUNT++))
    fi
}

echo "TASK 1: Strict Submission Gate in Miner"
echo "----------------------------------------"
check_pattern "neurons/miner.py" "lead_origin = lead.get.*CRAWLED" "Check for BOOTSTRAP filtering"
check_pattern "neurons/miner.py" 'if lead_origin == "BOOTSTRAP"' "Check for BOOTSTRAP check"
check_pattern "neurons/miner.py" "email_found_in_source" "Check for email ON_PAGE validation"
check_pattern "neurons/miner.py" "source_excerpt.*source_locator" "Check for person evidence validation"
check_pattern "neurons/miner.py" "\[skip_bootstrap\]" "Check for skip_bootstrap logging"
check_pattern "neurons/miner.py" "\[skip_email\]" "Check for skip_email logging"
check_pattern "neurons/miner.py" "\[skip_evidence\]" "Check for skip_evidence logging"
echo ""

echo "TASK 2: Drop Reason Logging in Sorcerer"
echo "----------------------------------------"
check_pattern "miner_models/lead_sorcerer_main/main_leads.py" "drop_reasons = {}" "Check for drop_reasons dict initialization"
check_pattern "miner_models/lead_sorcerer_main/main_leads.py" "drop_reasons\[\"conversion_failed\"\]" "Check for conversion_failed tracking"
check_pattern "miner_models/lead_sorcerer_main/main_leads.py" "drop_reasons\[\"icp_validation\"\]" "Check for icp_validation tracking"
check_pattern "miner_models/lead_sorcerer_main/main_leads.py" "drop_reasons\[\"lead_rejection_checker\"\]" "Check for lead_rejection_checker tracking"
check_pattern "miner_models/lead_sorcerer_main/main_leads.py" "Lead Sorcerer drop summary" "Check for drop summary logging"
check_pattern "miner_models/lead_sorcerer_main/main_leads.py" "sorted(drop_reasons.items()" "Check for drop breakdown sorting"
echo ""

echo "TASK 3: Source URL Selector Strategy"
echo "------------------------------------"
check_pattern "miner_models/lead_sorcerer_main/src/crawl.py" "def _check_url_for_email_indicators" "Check for email pre-check method"
check_pattern "miner_models/lead_sorcerer_main/src/crawl.py" "timeout=5.0" "Check for HEAD request timeout"
check_pattern "miner_models/lead_sorcerer_main/src/crawl.py" "timeout=8.0" "Check for GET request timeout"
check_pattern "miner_models/lead_sorcerer_main/src/crawl.py" "@" "Check for @ symbol detection"
check_pattern "miner_models/lead_sorcerer_main/src/crawl.py" "email_friendly_keywords" "Check for keyword prioritization"
check_pattern "miner_models/lead_sorcerer_main/src/crawl.py" "contact.*director.*staff.*team.*people.*leadership" "Check for email-friendly keywords list"
check_pattern "miner_models/lead_sorcerer_main/src/crawl.py" "high_priority" "Check for URL priority sorting"
echo ""

echo "TASK 4: Provenance Evidence Capture"
echo "-----------------------------------"
check_pattern "miner_models/lead_sorcerer_main/src/crawl.py" "email_source_flag = \"ON_PAGE\"" "Check for email_source ON_PAGE marking"
check_pattern "miner_models/lead_sorcerer_main/src/crawl.py" "email_found_in_source = email_in_section" "Check for email_found_in_source flag"
check_pattern "miner_models/lead_sorcerer_main/src/crawl.py" "source_excerpt" "Check for source_excerpt capture"
check_pattern "miner_models/lead_sorcerer_main/src/crawl.py" "source_locator" "Check for source_locator capture"
check_pattern "miner_models/lead_sorcerer_main/src/crawl.py" "provenance_evidence" "Check for provenance_evidence attachment"
check_pattern "Leadpoet/utils/source_provenance.py" "email_not_found" "Check for validator email requirement"
echo ""

echo "TASK 5: US Geography Enforcement"
echo "--------------------------------"
check_pattern "miner_models/lead_sorcerer_main/main_leads.py" "US_CITY_STATE_MAP" "Check for city/state map definition"
check_pattern "miner_models/lead_sorcerer_main/main_leads.py" "united states.*usa" "Check for country validation"
check_pattern "miner_models/lead_sorcerer_main/main_leads.py" "us_geography_mismatch" "Check for geography mismatch tracking"
check_pattern "miner_models/lead_sorcerer_main/main_leads.py" "US_GEOGRAPHY" "Check for geography validation logging"
echo ""

echo "Documentation Files"
echo "-------------------"
check_file "TODAY_MODE_IMPLEMENTATION_COMPLETE.md" "Check for implementation summary doc"
check_file "TODAY_MODE_QUICK_START.md" "Check for quick start guide"
echo ""

echo "=================================="
echo "VERIFICATION RESULTS"
echo "=================================="
echo "✅ Passed: $PASS_COUNT"
echo "❌ Failed: $FAIL_COUNT"
echo ""

if [ $FAIL_COUNT -eq 0 ]; then
    echo "✅ ALL TODAY MODE CHECKS PASSED!"
    echo "🎯 Ready to run and WIN TODAY!"
    exit 0
else
    echo "⚠️ Some checks failed. Review above."
    exit 1
fi
