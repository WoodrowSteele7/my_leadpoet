# Miner Observability Implementation

## Overview

This document describes the comprehensive observability system implemented for the Leadpoet miner. The system provides structured logging, correlation IDs, and rejection tracking to explain validator behavior without degrading response performance.

## Features

### 1. Correlation IDs
- **Unique ID per lead**: Each lead receives a correlation ID that tracks it through its entire lifecycle
- **Request correlation**: Each validator request gets a correlation ID linking requests to responses
- **Lifecycle tracking**: Follow a lead from generation → validation → submission → acceptance/rejection

### 2. Structured Logging
- **Submissions**: Log every lead submission attempt with status (submitted, accepted, rejected)
- **Validator Requests**: Log all validator requests (AXON and HTTP) with metadata
- **Validator Responses**: Log all responses sent to validators with lead summaries
- **Rejections**: Log all rejections with reasons and source (validator, gateway, internal)

### 3. Rejection Statistics
- **By reason**: Track most common rejection reasons
- **By source**: Track rejections by validator, gateway, or internal checks
- **By date**: Track rejection trends over time
- **CLI command**: `python neurons/miner_cli.py rejections` to view statistics

### 4. Daily Summary Logs
- **Automatic generation**: Daily summaries generated at midnight UTC
- **Comprehensive metrics**: Submissions, validator interactions, rejections, quality metrics
- **CLI command**: `python neurons/miner_cli.py summary` to view summaries

### 5. Performance-Safe Design
- **Non-blocking**: All logging happens in background threads
- **Fire-and-forget**: Logging failures don't block miner operations
- **Minimal overhead**: JSONL format for efficient writes
- **No response degradation**: Validator responses remain <200ms

## Architecture

### Core Module: `neurons/miner_observability.py`

#### Key Functions

1. **Correlation ID Generation**
   - `generate_correlation_id()`: Creates unique UUID for tracking
   - `generate_lead_id()`: Creates deterministic hash from lead data

2. **Structured Logging**
   - `log_submission()`: Logs lead submission events
   - `log_validator_request()`: Logs validator requests
   - `log_validator_response()`: Logs validator responses
   - `log_rejection()`: Logs rejection events

3. **Statistics & Analysis**
   - `get_rejection_statistics()`: Get rejection stats for N days
   - `generate_daily_summary()`: Generate daily summary statistics
   - `sync_rejections_from_supabase()`: Sync rejection feedback from Supabase

### Log Files

All logs are stored in `data/observability/`:

- `submissions.jsonl`: All lead submission attempts
- `validator_requests.jsonl`: All validator requests received
- `validator_responses.jsonl`: All responses sent to validators
- `rejections.jsonl`: All rejection events
- `daily_summaries.jsonl`: Daily summary statistics

### Log Format

All logs use JSONL format (one JSON object per line):

```json
{
  "timestamp": "2024-01-15T10:30:00+00:00",
  "correlation_id": "uuid-here",
  "lead_id": "hash-here",
  "miner_hotkey": "ss58-address",
  "submission_status": "accepted",
  "lead": {
    "email": "user@example.com",
    "company": "Example Corp",
    "role": "CEO",
    "industry": "technology",
    "quality_score": 0.85
  },
  "gateway_response": {...}
}
```

## Integration Points

### 1. Lead Generation (`neurons/miner.py` → `sourcing_loop`)

**Location**: After source provenance validation

**Implementation**:
```python
from neurons.miner_observability import generate_correlation_id

# Add correlation IDs to all leads
for lead in validated_leads:
    if "correlation_id" not in lead:
        lead["correlation_id"] = generate_correlation_id()
```

### 2. Validator Requests (`neurons/miner.py` → `_forward_async`, `handle_lead_request`)

**Location**: Start of validator request handlers

**Implementation**:
```python
from neurons.miner_observability import (
    generate_correlation_id,
    log_validator_request,
    log_validator_response
)

request_id = str(uuid.uuid4())
correlation_id = generate_correlation_id()

# Log request
log_validator_request(
    request_id=request_id,
    correlation_id=correlation_id,
    validator_hotkey=validator_hotkey,
    request_type="AXON",
    num_leads_requested=synapse.num_leads,
    ...
)

# Later, log response
log_validator_response(
    request_id=request_id,
    correlation_id=correlation_id,
    ...
)
```

### 3. Lead Submissions (`neurons/miner.py` → `sourcing_loop` → gateway submission)

**Location**: Before gateway submission, after successful verification

**Implementation**:
```python
from neurons.miner_observability import log_submission

# Log submission attempt
log_submission(
    lead=lead,
    correlation_id=correlation_id,
    miner_hotkey=self.wallet.hotkey.ss58_address,
    submission_status="submitted"
)

# After gateway verification, update status
log_submission(
    lead=lead,
    correlation_id=correlation_id,
    miner_hotkey=self.wallet.hotkey.ss58_address,
    submission_status="accepted",
    gateway_response=verification_result
)
```

### 4. Rejections (`neurons/miner.py` → various rejection points)

**Location**: All rejection points (validation, quality check, duplicate check)

**Implementation**:
```python
from neurons.miner_observability import log_rejection

log_rejection(
    lead=lead,
    correlation_id=correlation_id,
    rejection_reason="Low quality score (0.65 < 0.70)",
    rejection_source="internal"
)
```

### 5. Daily Summary Generation (`neurons/miner.py` → `sourcing_loop`)

**Location**: Periodic check (once per day at midnight UTC)

**Implementation**:
```python
from neurons.miner_observability import generate_daily_summary

current_utc = datetime.now(timezone.utc)
if current_utc.hour == 0 and current_utc.minute < 5:
    summary = generate_daily_summary()
```

### 6. Rejection Sync (`neurons/miner.py` → `sourcing_loop`)

**Location**: Periodic sync (every 6 hours)

**Implementation**:
```python
from neurons.miner_observability import sync_rejections_from_supabase

synced_count = sync_rejections_from_supabase(self.wallet, limit=100)
```

## CLI Commands

### View Rejection Statistics

```bash
# Last 7 days (default)
python neurons/miner_cli.py rejections

# Last 30 days
python neurons/miner_cli.py rejections --days 30
```

**Output**:
```
📊 REJECTION STATISTICS (Last 7 days)
======================================================================

Total Rejections: 42

By Source:
   Internal: 25
   Validator: 15
   Gateway: 2

Top Rejection Reasons:
   1. Low quality score (0.65 < 0.70): 15
   2. Duplicate email: 10
   3. Internal validation failed: 8
   ...
```

### View Daily Summary

```bash
# Today's summary
python neurons/miner_cli.py summary

# Specific date
python neurons/miner_cli.py summary --date 2024-01-15
```

**Output**:
```
📊 DAILY SUMMARY - 2024-01-15
======================================================================

📤 Submissions:
   Total: 25
   Submitted: 25
   Accepted: 18
   Rejected: 7
   Acceptance Rate: 72.0%

🔔 Validator Interactions:
   Requests Received: 45
   Responses Sent: 45
   Avg Processing Time: 0.156s

❌ Rejections:
   Total: 7
   By Source:
      Internal: 5
      Validator: 2
   Top Reasons:
      1. Low quality score: 3
      2. Duplicate email: 2
      ...

⭐ Quality Metrics:
   Avg Quality Score: 0.782
   Submissions with Score: 25
```

## Performance Considerations

### Non-Blocking Design

All logging operations are non-blocking:
- **Background threads**: Logs written in daemon threads
- **Fire-and-forget**: Logging failures don't affect miner operations
- **Minimal overhead**: JSONL format for efficient writes

### Response Time Impact

- **Validator requests**: <1ms overhead (correlation ID generation)
- **Validator responses**: <1ms overhead (structured logging in background)
- **Lead submissions**: <1ms overhead (logging in background thread)

### Storage Considerations

- **JSONL format**: Efficient append-only writes
- **Automatic cleanup**: Old entries can be archived/deleted
- **Compression**: Logs can be compressed for long-term storage

## Usage Examples

### Track a Lead Through Its Lifecycle

1. **Find correlation ID** from submission log:
```bash
grep "user@example.com" data/observability/submissions.jsonl | jq .correlation_id
```

2. **Track through all logs**:
```bash
CORRELATION_ID="uuid-here"
grep "$CORRELATION_ID" data/observability/*.jsonl
```

3. **View full lifecycle**:
- Submission log: Initial submission attempt
- Rejection log: If rejected (with reason)
- Validator request log: If sent to validator
- Validator response log: Response sent to validator

### Analyze Rejection Trends

```bash
# Get rejection statistics
python neurons/miner_cli.py rejections --days 30

# Analyze specific rejection reason
grep "Low quality score" data/observability/rejections.jsonl | jq -r '.lead.company' | sort | uniq -c
```

### Monitor Validator Interactions

```bash
# Count validator requests by type
jq -r '.request_type' data/observability/validator_requests.jsonl | sort | uniq -c

# Average processing time
jq -r '.processing_time_seconds' data/observability/validator_responses.jsonl | awk '{sum+=$1; count++} END {print sum/count}'
```

## Future Enhancements

1. **Real-time Dashboard**: Web UI for viewing observability data
2. **Alerting**: Alerts for high rejection rates or validator issues
3. **Analytics**: ML-based analysis of rejection patterns
4. **Export**: Export logs to external monitoring systems (Prometheus, Grafana)
5. **Retention Policies**: Automatic log rotation and archival

## Troubleshooting

### Logs Not Appearing

1. Check directory exists: `ls -la data/observability/`
2. Check permissions: Ensure miner can write to `data/observability/`
3. Check for errors: `grep -i error data/observability/*.jsonl`

### High Disk Usage

1. Archive old logs: `tar -czf logs-archive.tar.gz data/observability/*.jsonl`
2. Delete old logs: `find data/observability/ -name "*.jsonl" -mtime +30 -delete`
3. Implement log rotation: Use `logrotate` or similar

### Performance Issues

1. Check log file sizes: `ls -lh data/observability/*.jsonl`
2. Monitor background threads: Check system load
3. Reduce log verbosity: Adjust logging frequency if needed

