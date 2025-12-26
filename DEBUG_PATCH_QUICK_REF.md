# Quick Reference - Debug Patch Implementation

## What Changed

| Task | File | Change | Impact |
|------|------|--------|--------|
| URL Scoring | crawl.py | Weighted scoring: +20 for team/leadership, -25 for bad pages | Leadership/team pages prioritized |
| People Precheck | crawl.py | New `_people_presence_precheck()` method | Skip non-team URLs before Firecrawl |
| Schema | crawl.py | Added `source_excerpt`, `source_url`, `no_team_content` | Track where members came from |
| Logging | crawl.py + orchestrator.py | Added `crawl_fail_reason` field, breakdown logging | Clear visibility into failures |
| Cache | common.py | Fallback to `/tmp/leadpoet_cache` on PermissionError | No crashes from readonly errors |
| BOOTSTRAP | neurons/miner.py | Verified existing skip logic | Only CRAWLED leads submitted |

---

## Key Log Markers to Watch

### URL Scoring (Good Sign)
```
🎯 URL scoring: leadership(90), team(85), home(60)
```
Team pages ranked first ✅

### People Precheck (Filtering Working)
```
📋 Precheck https://example.com/team: confidence=95 (cues=4, names=5, email=yes) → SCRAPE
📋 Precheck https://example.com/news: confidence=5 (cues=0, names=1, email=no) → SKIP
```
Team pages approved, others skipped ✅

### Scrape Results (Detecting Empty Extracts)
```
✅ SCRAPE SUCCESS: example.com - extracted 3 team members
⚠️ SCRAPE SUCCESS BUT NO MEMBERS: transplace.com - reason=no_team_content, no_team_flag=true
```
Distinguishes real results from empty scrapes ✅

### Crawl Failure Reasons (Understanding Drops)
```
❌ Crawl failure breakdown: no_team_content(1), no_members_extracted(2), scrape_exception(1)
```
See exactly which leads failed and why ✅

### Cache Fallback (Non-Breaking)
```
⚠️ [Cache] Using fallback cache path: /tmp/leadpoet_cache/firecrawl_cache.json
```
Cache working even if /data is readonly ✅

### BOOTSTRAP Skip (Strict Mode Working)
```
[skip_bootstrap] origin=BOOTSTRAP
[skip_email] example.com: inferred (not on-page)
[skip_evidence] example.com: missing excerpt/locator
✅ Submitting lead: john@example.com
```
Good leads through, bad ones filtered ✅

---

## Expected Flow

```
1. Domain discovered
   ↓
2. URLs scored: leadership(top), team, home, other
   ↓
3. Top 3 URLs tested with precheck (8s timeout)
   └─ Team signals? Name patterns? Email?
     ├─ YES (confidence ≥30) → Proceed to Firecrawl
     └─ NO (confidence <30) → Skip (save API $)
   ↓
4. Firecrawl extraction
   ├─ Found team members (team_members[])
   │  ├─ With source_excerpt + source_url ✅
   │  └─ Log: "extracted N team members"
   └─ No members
      ├─ no_team_content=true? 
      │  └─ Log: "reason=no_team_content"
      └─ no_team_content=false?
         └─ Log: "reason=no_members_extracted"
   ↓
5. Miner filters
   ├─ origin=BOOTSTRAP? Skip [skip_bootstrap]
   ├─ email_found_in_source=False? Skip [skip_email]
   ├─ no source_excerpt/locator? Skip [skip_evidence]
   └─ All checks pass? Submit ✅
```

---

## Test Commands

### View URL Scoring
```bash
grep "URL scoring" logs/miner.log | tail -5
```

### View Precheck Decisions
```bash
grep "Precheck" logs/miner.log | tail -10
```

### View Crawl Failure Breakdown
```bash
grep "Crawl failure breakdown" logs/miner.log
```

### View Cache Status
```bash
grep -E "Cache|cache" logs/miner.log | tail -3
```

### View BOOTSTRAP Skips
```bash
grep "\[skip_" logs/miner.log | tail -10
```

### Count Team Members Extracted
```bash
grep -c "extracted.*team members" logs/miner.log
```

### Check Fallback Cache Files
```bash
ls -lh /tmp/leadpoet_cache/ 2>/dev/null || echo "No fallback cache used"
```

---

## Configuration

### Set Custom Cache Dir
```bash
export LEADPOET_CACHE_DIR=/var/cache/leadpoet
python neurons/miner.py
```

### Debug URL Scoring (verbose)
Most scoring logs at DEBUG level:
```python
# In crawl.py, change self.logger.debug to self.logger.info for more details
self.logger.debug(f"✅ URL scored +20 for 'leadership': {url} (total: {score})")
```

---

## Troubleshooting

### Issue: All URLs penalized, nothing scraped
**Check**: URLs matching negative keywords too much
**Solution**: Review URL scoring logic, check url_lower value

### Issue: 0 team members always extracted
**Check**: Precheck filtering too aggressively
**Solution**: Lower confidence threshold from 30 to 20 in `_people_presence_precheck()`

### Issue: Cache still writing to readonly location
**Check**: write_with_lock() exception not caught
**Solution**: Ensure /tmp/leadpoet_cache is writable: `chmod 777 /tmp`

### Issue: BOOTSTRAP leads still submitted
**Check**: lead_origin field not set in earlier pipeline
**Solution**: Verify lead_origin set in domain.py or orchestrator.py

---

## Success Metrics

✅ At least 3/5 URLs scored with leadership/team in top 2
✅ Precheck confidence > 50% for real team pages
✅ At least 1-2 non-BOOTSTRAP leads with >0 team members
✅ Crawl failure breakdown shows reason codes
✅ Cache fallback used (or primary works)
✅ Final output has source_excerpt + source_url on members

---

## Rollback (if needed)

```bash
# Clear everything and revert
git checkout HEAD -- miner_models/lead_sorcerer_main/src/
git checkout HEAD -- neurons/miner.py
rm -rf /tmp/leadpoet_cache/
```

---

**Ready to run**: `python neurons/miner.py` 🚀
