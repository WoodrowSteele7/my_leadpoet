# Pre-Run Checklist - Debug Patch

## Before Running Miner

### Code Quality
- [ ] All files compile: `python3 -m py_compile miner_models/lead_sorcerer_main/src/{crawl.py,common.py,orchestrator.py}`
- [ ] No import errors
- [ ] No TODO comments in code

### Configuration
- [ ] Optional: Set cache dir via `export LEADPOET_CACHE_DIR=/tmp/leadpoet_cache`
- [ ] Or use default: `/tmp/leadpoet_cache`
- [ ] Verify /tmp is writable: `touch /tmp/test && rm /tmp/test`

### Cache Setup
- [ ] Clear old cache (optional): `rm -f /root/leadpoet/data/firecrawl_cache.json`
- [ ] Clear fallback cache (optional): `rm -rf /tmp/leadpoet_cache/`
- [ ] Create /tmp cache dir: `mkdir -p /tmp/leadpoet_cache && chmod 777 /tmp/leadpoet_cache`

### Logs Setup
- [ ] Check logs directory exists: `mkdir -p /root/leadpoet/logs`
- [ ] Clear old logs (optional): `rm -f /root/leadpoet/logs/miner.log`

---

## Run Miner

```bash
cd /root/leadpoet
python neurons/miner.py
```

---

## During Run - Monitor Progress

### Terminal 1: Run Miner
```bash
python neurons/miner.py
```

### Terminal 2: Watch Logs
```bash
# Watch all key events
tail -f logs/miner.log | grep -E "URL scoring|Precheck|SCRAPE SUCCESS|Crawl failure|Cache|skip_|Submitting"
```

### Real-Time Metrics
- Count URLs being scored: `grep -c "URL scoring" logs/miner.log`
- Count precheck decisions: `grep -c "Precheck" logs/miner.log`
- Count team members extracted: `grep -c "extracted.*team members" logs/miner.log`

---

## Expected Sequence (Good Run)

```
1. [Domain discovered] → [URLs built and scored]
   ✓ See: "🎯 URL scoring: leadership(90), team(85)"

2. [Precheck running] → [Good URLs selected for Firecrawl]
   ✓ See: "📋 Precheck ... confidence=95 ... → SCRAPE"
   ✓ See: "📋 Precheck ... confidence=5 ... → SKIP"

3. [Firecrawl running] → [Team members extracted]
   ✓ See: "✅ SCRAPE SUCCESS: example.com - extracted 3 team members"

4. [Miner filtering] → [Good leads submitted]
   ✓ See: "✅ Submitting lead: john@example.com"

5. [Validator response] → [Leads graded]
   ✓ See: "reason=ok" or specific rejection codes
```

---

## Expected Sequence (With Some Failures)

```
1. URLs scored, some bad URLs penalized
   ✓ See: "❌ URL penalized for 'sustainability'"

2. Precheck filters non-team pages
   ✓ See: "📋 Precheck ... confidence=5 ... → SKIP"

3. Some Firecrawl calls return 0 members
   ✓ See: "⚠️ SCRAPE SUCCESS BUT NO MEMBERS: ... reason=no_team_content"

4. Crawl failure breakdown shows reasons
   ✓ See: "❌ Crawl failure breakdown: no_members_extracted(2), no_team_content(1)"

5. Miner skips bad leads
   ✓ See: "[skip_bootstrap] origin=BOOTSTRAP"
   ✓ See: "[skip_email] ... inferred (not on-page)"

6. Some good leads submitted
   ✓ See: "✅ Submitting lead: jane@example.com"
```

---

## Success Criteria

After first run, check:

1. **URL Scoring Working**
   ```bash
   grep "URL scoring" logs/miner.log | head -3
   ```
   Should see team/leadership pages in top scores

2. **Precheck Running**
   ```bash
   grep "Precheck" logs/miner.log | wc -l
   ```
   Should see multiple precheck decisions

3. **Team Members Extracted**
   ```bash
   grep "extracted.*team members" logs/miner.log | grep -v "0 team"
   ```
   Should see at least 1-2 non-zero extractions

4. **Crawl Failures Logged**
   ```bash
   grep "Crawl failure breakdown" logs/miner.log
   ```
   Should see reason breakdown if any failures

5. **Cache Working**
   ```bash
   ls -lh /tmp/leadpoet_cache/ 2>/dev/null || echo "Using primary cache"
   ```
   Should exist if fallback used, or primary cache exists

6. **Strict Filtering Active**
   ```bash
   grep "\[skip_" logs/miner.log | head -3
   ```
   Should see some leads skipped (good - means strict mode works)

7. **Leads Submitted**
   ```bash
   grep "Submitting lead" logs/miner.log
   ```
   Should see at least 1-2 good leads submitted

---

## If Issues Occur

### Issue: Compilation Error
```bash
python3 -m py_compile miner_models/lead_sorcerer_main/src/crawl.py
# Shows exact line number with error
```

### Issue: No URLs Scored
```bash
grep "URL scoring" logs/miner.log
# If empty, check crawl.py _build_extraction_urls() is reached
```

### Issue: No Team Members Despite Scoring
```bash
grep "Precheck" logs/miner.log
# Check confidence levels - may be too strict
# Lower threshold from 30 to 20 in _people_presence_precheck()
```

### Issue: Cache Fallback Not Working
```bash
ls -lh /tmp/leadpoet_cache/
chmod 777 /tmp/leadpoet_cache
# Or set: export LEADPOET_CACHE_DIR=/var/cache/leadpoet
```

### Issue: BOOTSTRAP Leads Submitted
```bash
grep "lead_origin" logs/miner.log
# Check if lead_origin field set in earlier pipeline
```

---

## Post-Run Analysis

### Generate Report
```bash
# URL scoring effectiveness
echo "=== URL Scoring ===" && grep "URL scoring" logs/miner.log | head -5

# Precheck effectiveness
echo "=== Precheck ===" && grep "Precheck" logs/miner.log | tail -5

# Extraction results
echo "=== Extraction ===" && grep "SCRAPE SUCCESS" logs/miner.log | tail -5

# Failures breakdown
echo "=== Failures ===" && grep "Crawl failure breakdown" logs/miner.log

# Submitted leads
echo "=== Submitted ===" && grep "Submitting lead" logs/miner.log

# Cache status
echo "=== Cache ===" && grep -E "Cache|cache" logs/miner.log | tail -3
```

### Key Metrics
```bash
echo "Total URLs scored:"      && grep -c "URL scoring" logs/miner.log
echo "Total precheck runs:"    && grep -c "Precheck" logs/miner.log
echo "Total members extracted:" && grep "extracted.*team members" logs/miner.log | grep -v "0 team" | wc -l
echo "Total leads submitted:"   && grep -c "Submitting lead" logs/miner.log
echo "Cache fallbacks used:"    && grep -c "fallback cache path" logs/miner.log
```

---

## Final Checklist

- [ ] Code compiles without errors
- [ ] Miner starts and begins domain processing
- [ ] URLs are scored and prioritized
- [ ] Precheck runs on candidates
- [ ] At least 1 Firecrawl scrape returns > 0 team members
- [ ] Miner filters and submits good leads
- [ ] At least 1-2 leads submitted with source evidence
- [ ] Logs show clear decision-making at each step
- [ ] No crashes from cache write errors

---

**Ready?** Run: `python neurons/miner.py` 🚀
