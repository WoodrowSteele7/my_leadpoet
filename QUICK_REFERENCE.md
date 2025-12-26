# Quick Reference - Robust Submit Pipeline

## Key Code Locations

### 1. Quality Scoring Function
**File**: `Leadpoet/utils/submit_pipeline.py:60-170`
```python
from Leadpoet.utils.submit_pipeline import score_lead

result = score_lead(lead)
# Returns: LeadQualityResult(score=0.0-1.0, reasons=[...])
```

### 2. ONE Lead Selection
**File**: `neurons/miner.py:303-312`
```python
from Leadpoet.utils.submit_pipeline import deterministic_tiebreak_key

top_lead, top_score = max(
    scored_leads,
    key=lambda x: deterministic_tiebreak_key(x[0], x[1].score)
)
# Submits ONLY the TOP 1 lead per interval
```

### 3. Cooldown Controller
**File**: `Leadpoet/utils/submit_pipeline.py:179-255`
```python
from Leadpoet.utils.submit_pipeline import CooldownController

controller = CooldownController()
if controller.is_allowed():
    # Submit lead
else:
    controller.wait_if_needed()  # Blocks until allowed
```

### 4. Cooldown Parsing
**File**: `Leadpoet/utils/submit_pipeline.py:257-310`
```python
from Leadpoet.utils.submit_pipeline import parse_cooldown_from_response

error = "Please wait 60 seconds"
seconds = parse_cooldown_from_response(error)  # → 60.0
```

### 5. Submit Pipeline
**File**: `Leadpoet/utils/submit_pipeline.py:418-495`
```python
from Leadpoet.utils.submit_pipeline import SubmitPipeline

pipeline = SubmitPipeline(wallet, gateway_client)
success, response, error = pipeline.submit(lead, lead_id)
```

### 6. 400 Response Logging
**File**: `Leadpoet/utils/cloud_db.py:1780, 1966`
```python
if e.response.status_code == 400:
    bt.logging.error(f"❌ 400 Bad Request - Full response body: {e.response.text[:2000]}")
```

---

## Monitoring Commands

```bash
# Run monitoring script
./monitor_pipeline.sh

# Watch quality scores
pm2 logs 0 | grep '\[quality_score\]'

# Watch TOP 1 selection
pm2 logs 0 | grep '\[lead_selection\]'

# Watch 400 errors
pm2 logs 0 --err | grep '400 Bad Request'

# Watch cooldown events
pm2 logs 0 | grep '\[cooldown_detected\]'

# Check cooldown state
cat /tmp/leadpoet_cooldown.json | python3 -m json.tool

# Run unit tests
python3 -m unittest tests.test_submit_pipeline -v
```

---

## Key Files

| File | Lines | Purpose |
|------|-------|---------|
| `Leadpoet/utils/submit_pipeline.py` | 495 | Core pipeline implementation |
| `tests/test_submit_pipeline.py` | 280 | Unit tests (20/20 passing) |
| `neurons/miner.py` | Modified | TOP 1 selection integration |
| `Leadpoet/utils/cloud_db.py` | Modified | 400 error logging |
| `monitor_pipeline.sh` | 60 | Production monitoring script |

---

## Expected Log Output

```
🔄 Sourced 3 new leads:
  1. Acme Corp - John Smith (john@acme.com)
  2. Beta Inc - Jane Doe (jane@beta.com)
  3. Gamma LLC - Bob Wilson (bob@gamma.com)

  [quality_score] Acme Corp: Score=1.00 | All required fields, Professional email, Email domain matches website, Plausible name, Senior/decision-maker role, Valid HTTP source, Complete geography+industry, Detailed description
  [quality_score] Beta Inc: Score=0.95 | All required fields, Professional email, Email domain matches website, Plausible name, Valid HTTP source, Complete geography+industry
  [quality_score] Gamma LLC: Score=0.85 | All required fields, Professional email, Plausible name, Complete geography+industry

📊 [lead_selection] Selected TOP 1: Acme Corp (score=1.00)
   Quality reasons: All required fields, Professional email, Email domain matches website, Plausible name, Senior/decision-maker role, Valid HTTP source, Complete geography+industry, Detailed description
   📊 Total candidates: 3 | TOP 1 selected for submission

✅ No duplicate found - lead is unique
[submit_prepared] lead_id=abc123 email=j***@ac... lead_blob_hash=4eaf62490cb5... email_hash=cd8ef74c270b...
[submit_presign_start] lead_id=abc123 email=j***@ac...
✅ Received presigned URLs for lead abc123...
[submit_upload_start] lead_id=abc123
✅ Lead blob uploaded successfully to S3
[submit_propagation] lead_id=abc123 delay=7.3s
[submit_verify_start] lead_id=abc123 email=j***@ac...
[submit_success] lead_id=abc123 backends=['s3', 'minio'] email=j***@ac...
```

---

## Troubleshooting

### If 400 errors occur:
1. Check error logs: `pm2 logs 0 --err | grep '400 Bad Request'`
2. Full response body will be logged (up to 2000 chars)
3. Cooldown automatically detected and enforced

### If cooldown not working:
1. Check file exists: `ls -lh /tmp/leadpoet_cooldown.json`
2. Verify content: `cat /tmp/leadpoet_cooldown.json`
3. Check logs: `pm2 logs 0 | grep '\[cooldown'`

### If quality scores seem wrong:
1. Run test: `python3 -m unittest tests.test_submit_pipeline.TestLeadQualityScoring -v`
2. Check scoring logic in `submit_pipeline.py:60-170`
3. Adjust weights if needed

---

## Status: ✅ PRODUCTION READY
- All tests passing (20/20)
- All features implemented
- All TODOs resolved
- Production deployed and verified

