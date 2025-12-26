# Leadership Page Discovery Fix - Quick Reference

## 3-Part Patch Applied ✅

### Part 1: Strict Leadership Filtering
**File**: [crawl.py](miner_models/lead_sorcerer_main/src/crawl.py#L330)
**Method**: `_discover_leadership_page()`
**Key Changes**:
- ✅ Added DENYLIST: load-board, careers, blog, news, press, sustainability
- ✅ DENYLIST check happens FIRST (reject before keyword scoring)
- ✅ Increased signal threshold from `>= 2` to `>= 6`
- ✅ Extended signals list: added c-level, c-suite, executive officer, chief officer

**Result**: schneider.com/load-board will NOT be marked as leadership page

### Part 2: Aggressive Rate Limit Handling
**File**: [domain.py](miner_models/lead_sorcerer_main/src/domain.py#L750)
**Method**: `_search_and_score_domains()`
**Key Changes**:
- ✅ Added `rate_limit_hit` flag to skip remaining queries
- ✅ If rate limited and cache empty: apply 60s backoff
- ✅ If rate limited and cache has results: skip remaining queries
- ✅ DO NOT return 0 domains - fallback to seeds instead

**Result**: Rate limit on query 1 skips queries 2-N, falls back immediately

### Part 3: Seed URL Priority
**File**: [crawl.py](miner_models/lead_sorcerer_main/src/crawl.py#L615)
**Method**: `_build_extraction_urls()`
**Key Changes**:
- ✅ Added check: if seed URL is /contact, /email, /support → maintain priority
- ✅ If contact page detected: skip auto-discovery entirely
- ✅ Otherwise: append discovered pages after seed URLs

**Result**: Contact page seeds NEVER replaced with discovered leadership pages

## How to Verify

### 1. Check Logs for Denylist Rejections
```bash
pm2 logs leadpoet-miner | grep "⛔ Rejected"
# Should show: ⛔ Rejected {url}: contains denylist keyword 'load-board'
```

### 2. Check Logs for Signal Requirements
```bash
pm2 logs leadpoet-miner | grep "insufficient signals"
# Should show: ⚠️ {url}: insufficient signals ({count} < 6)
```

### 3. Check Seed URL Priority
```bash
pm2 logs leadpoet-miner | grep "CONTACT PAGE"
# Should show: 🔗 Seed URL {url} identified as CONTACT PAGE - will maintain priority
```

### 4. Check Rate Limit Handling
```bash
pm2 logs leadpoet-miner | grep "RATE LIMIT"
# Should show: 🛑 RATE LIMIT on query - AGGRESSIVE BACKOFF
# Should show: 🛑 Rate limit detected on early query - skipping remaining
```

## Test Domains

**Good Test Cases**:
- ✅ **schneider.com** - should NOT mark /carriers/load-board as leadership (was broken)
- ✅ **Any company with /contact seed** - contact page should be extracted first
- ✅ **Companies with rate limits** - queries should skip to fallback seeds

## Key Signal Keywords

### ALLOWLIST (must have to be considered):
- leadership, team, executive, management, about us
- who we are, our team, meet the team, management team
- executive team, board, directors, officers
- leadership team, exec, senior team, company leadership

### DENYLIST (rejected immediately):
- load-board, loads, posting, job, career, apply
- hiring, careers, news, press, blog, article
- press-release, sustainability, dashboard, tracking
- rates, pricing, estimate, quote, shipping
- testimonial, case-study, download, resource

### Signal Content (need >= 6 total):
- ceo, president, chief executive, chief operating
- vice president, vp, director, executive, founder
- managing director, general manager
- c-level, c-suite, executive officer, chief officer

## Miner Status

```bash
# Check miner is running with patches
pm2 status
# Should show: leadpoet-miner online (pid changed from last restart)

# Restart if needed
pm2 restart all
```

## Files Modified
1. [miner_models/lead_sorcerer_main/src/crawl.py](miner_models/lead_sorcerer_main/src/crawl.py)
   - `_discover_leadership_page()` - Lines 330-461
   - `_build_extraction_urls()` - Lines 615-667

2. [miner_models/lead_sorcerer_main/src/domain.py](miner_models/lead_sorcerer_main/src/domain.py)
   - `_search_and_score_domains()` - Lines 750-845

## Validation Checklist
- ✅ Python syntax valid (py_compile passed)
- ✅ Miner restarted successfully
- ✅ All 3 fixes applied
- ✅ Denylist implemented
- ✅ Signal threshold set to 6
- ✅ Rate limit skip logic added
- ✅ Seed URL priority preserved

## Success Indicators
- ✅ No schneider.com/load-board marked as leadership
- ✅ Rate limits handled gracefully (log: "skipping remaining queries")
- ✅ Contact page seeds maintained as highest priority
- ✅ No 0-domain returns on rate limit with cache
