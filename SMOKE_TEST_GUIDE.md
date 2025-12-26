# Smoke Test Mode - Quick Guide

## Usage

```bash
# Set target domain
export STRICT_SMOKE_DOMAIN=example.com

# Restart miner
pm2 restart 0

# Watch logs
pm2 logs 0 | grep SMOKE
```

## Expected Output

**SUCCESS**:
```
🧪 [SMOKE_TEST] Testing single domain: example.com
🧪 [SMOKE_TEST] Extracting from example.com...
✅ [SMOKE_SUCCESS] Extracted 1 lead: Example Corp - John Doe (john@example.com)
✅ SMOKE TEST SUCCESS: Example Corp - John Doe - john@example.com
```

**FAILURE** (No email indicators):
```
🧪 [SMOKE_TEST] Testing single domain: example.com
❌ [SMOKE_FAIL] Page lacks @ or mailto: - example.com
❌ SMOKE TEST FAILED: No email indicators on example.com
```

**FAILURE** (Email inferred):
```
🧪 [SMOKE_TEST] Testing single domain: example.com
🧪 [SMOKE_TEST] Extracting from example.com...
❌ [SMOKE_FAIL] Email not found on page (inferred)
❌ SMOKE TEST FAILED: Email 'contact@example.com' not on page (inferred)
```

## Validation

Smoke test requires:
1. ✅ Page contains '@' or 'mailto:'
2. ✅ Orchestrator extracts 1 lead
3. ✅ Lead has email field
4. ✅ Email found ON PAGE (not inferred)
5. ✅ Lead converts to valid format

## Exit Smoke Mode

```bash
unset STRICT_SMOKE_DOMAIN
pm2 restart 0
```

## Production Use

```bash
# Test known-good domain first
export STRICT_SMOKE_DOMAIN=kellerlogistics.com
pm2 restart 0
pm2 logs 0 --lines 50 | grep SMOKE

# If success, remove and run normal mode
unset STRICT_SMOKE_DOMAIN  
pm2 restart 0
```
