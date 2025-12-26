#!/bin/bash
# Quick monitoring commands for the robust submit pipeline

echo "=== ROBUST SUBMIT PIPELINE MONITORING ==="
echo ""

echo "📊 Quality Score Distribution (last 100 logs):"
pm2 logs 0 --lines 100 --nostream 2>&1 | grep '\[quality_score\]' | tail -10
echo ""

echo "🎯 Lead Selection Events (last 10):"
pm2 logs 0 --lines 200 --nostream 2>&1 | grep '\[lead_selection\]' | tail -10
echo ""

echo "✅ Successful Submissions (last 10):"
pm2 logs 0 --lines 200 --nostream 2>&1 | grep '\[submit_success\]' | tail -10
echo ""

echo "❌ Failed Submissions (last 10):"
pm2 logs 0 --lines 200 --nostream 2>&1 | grep '\[submit_failed\]' | tail -10
echo ""

echo "🕐 Cooldown Events (last 10):"
pm2 logs 0 --lines 200 --nostream 2>&1 | grep '\[cooldown_detected\]\|\[cooldown_wait\]' | tail -10
echo ""

echo "💾 Cooldown Persistence State:"
if [ -f /tmp/leadpoet_cooldown.json ]; then
    cat /tmp/leadpoet_cooldown.json | python3 -m json.tool
    next_allowed=$(cat /tmp/leadpoet_cooldown.json | python3 -c "import json, sys; print(json.load(sys.stdin)['next_allowed_submit_time'])")
    now=$(date +%s)
    remaining=$(echo "$next_allowed - $now" | bc)
    echo ""
    echo "Remaining cooldown: ${remaining}s"
else
    echo "No cooldown state file found"
fi
echo ""

echo "📈 Submission Rate (last 30 minutes):"
success_count=$(pm2 logs 0 --lines 1000 --nostream 2>&1 | grep '\[submit_success\]' | wc -l)
failed_count=$(pm2 logs 0 --lines 1000 --nostream 2>&1 | grep '\[submit_failed\]' | wc -l)
total=$((success_count + failed_count))
if [ $total -gt 0 ]; then
    acceptance_rate=$(echo "scale=2; $success_count * 100 / $total" | bc)
    echo "  Successful: $success_count"
    echo "  Failed: $failed_count"
    echo "  Acceptance Rate: ${acceptance_rate}%"
else
    echo "  No submissions in recent logs"
fi
echo ""

echo "🔍 Professional vs Generic Emails (last 20 scores):"
pm2 logs 0 --lines 500 --nostream 2>&1 | grep '\[quality_score\]' | tail -20 | grep -c 'Professional email' | xargs echo "  Professional:"
pm2 logs 0 --lines 500 --nostream 2>&1 | grep '\[quality_score\]' | tail -20 | grep -c 'Generic email' | xargs echo "  Generic:"
echo ""

echo "🎓 Quality Score Distribution (last 20 leads):"
pm2 logs 0 --lines 500 --nostream 2>&1 | grep '\[quality_score\]' | tail -20 | grep -oP 'Score=\K[\d.]+' | sort -n | uniq -c
echo ""

echo "=== LIVE TAIL MODE (Ctrl+C to exit) ==="
echo "Watching for: quality scores, selections, submissions, cooldowns"
echo ""
pm2 logs 0 --lines 0 | grep -E '\[quality_score\]|\[lead_selection\]|\[submit_success\]|\[submit_failed\]|\[cooldown_detected\]' --line-buffered --color=always
