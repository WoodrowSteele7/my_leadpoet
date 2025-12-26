# Strong Duplicate Detection Implementation

## Overview

This document describes the comprehensive duplicate detection system implemented to prevent:
- Duplicate emails
- Duplicate people across companies
- Duplicate companies across submissions
- Previously rejected leads being resubmitted

## Architecture

### Core Module: `neurons/duplicate_detector.py`

The duplicate detection system uses hash-based deduplication with persistent disk storage.

#### Key Components

1. **Hash Functions**
   - `compute_email_hash()`: SHA256 hash of normalized email
   - `compute_person_hash()`: SHA256 hash of email + name combination
   - `compute_company_hash()`: SHA256 hash of company name + domain combination
   - `compute_lead_hash()`: SHA256 hash of entire lead (for material change detection)

2. **Normalization Functions**
   - `normalize_email()`: Lowercase, trimmed email
   - `normalize_name()`: Lowercase, whitespace-normalized name
   - `normalize_company()`: Lowercase, suffix-stripped company name
   - `extract_domain_from_url()`: Extracts domain from URL

3. **Cache Management**
   - `_load_cache()`: Loads duplicate cache from `data/duplicate_cache.json`
   - `_save_cache()`: Saves duplicate cache to disk
   - `_load_rejected_leads()`: Loads rejected leads from `data/rejected_leads.json`
   - `_save_rejected_leads()`: Saves rejected leads to disk
   - `_cleanup_old_entries()`: Removes entries older than cooldown period

4. **Main Functions**
   - `check_duplicate(lead)`: Checks if lead is duplicate (returns bool, type, reason)
   - `filter_duplicates(leads)`: Filters duplicates from list of leads
   - `record_submission(lead)`: Records successful submission (30-day cooldown)
   - `record_rejection(lead, reason)`: Records rejected lead (never resubmit)
   - `sync_rejected_leads_from_supabase()`: Syncs rejected leads from Supabase

## Duplicate Detection Types

### 1. Email Duplicates
- **Detection**: SHA256 hash of normalized email
- **Cooldown**: 30 days
- **Storage**: `submitted_leads` in cache

### 2. Person Duplicates
- **Detection**: SHA256 hash of email + name combination
- **Purpose**: Detects same person across different companies
- **Cooldown**: 30 days
- **Storage**: `submitted_people` in cache

### 3. Company Duplicates
- **Detection**: SHA256 hash of company name + domain combination
- **Purpose**: Detects same company across different submissions
- **Cooldown**: 30 days
- **Storage**: `submitted_companies` in cache

### 4. Rejected Leads
- **Detection**: SHA256 hash of entire lead (all key fields)
- **Purpose**: Prevents resubmission of rejected leads
- **Cooldown**: Permanent (365 days, but effectively never resubmit)
- **Storage**: `rejected_leads.json`
- **Material Change**: Rejected leads can be resubmitted if materially changed (different email, company, role, or industry)

## Integration Points

### 1. Sourcing Loop (`neurons/miner.py`)

**Location**: `sourcing_loop()` method

**Implementation**:
```python
# STRONG DUPLICATE DETECTION: Filter duplicates before validation
from neurons.duplicate_detector import filter_duplicates
unique_leads, duplicate_leads = filter_duplicates(validated_leads)
```

**Behavior**:
- Filters duplicates before validation/scoring
- Logs duplicate types and reasons
- Counts duplicates as rejected leads

### 2. Gateway Submission (`neurons/miner.py`)

**Location**: `sourcing_loop()` → gateway submission section

**Implementation**:
```python
# STRONG DUPLICATE DETECTION: Check all duplicate types
from neurons.duplicate_detector import check_duplicate
is_duplicate, dup_type, dup_reason = check_duplicate(lead)
if is_duplicate:
    # Skip submission
```

**Behavior**:
- Final duplicate check before gateway submission
- Records successful submissions via `record_submission()`
- Prevents duplicate submissions within 30 days

### 3. Validator Response Handlers (`neurons/miner.py`)

**Locations**: 
- `_forward_async()` (Axon handler)
- `handle_lead_request()` (HTTP handler)

**Implementation**:
```python
# STRONG DUPLICATE DETECTION: Filter duplicates before returning to validator
from neurons.duplicate_detector import filter_duplicates
unique_leads, duplicate_leads = filter_duplicates(top_leads)
```

**Behavior**:
- Filters duplicates from validator responses
- Ensures validators never receive duplicate leads
- Applies to both cached leads and fallback leads

### 4. Rejected Leads Sync (`neurons/miner.py`)

**Location**: `sourcing_loop()` → periodic sync task

**Implementation**:
```python
# Periodic sync of rejected leads from Supabase (every 6 hours)
from neurons.duplicate_detector import sync_rejected_leads_from_supabase
synced_count = sync_rejected_leads_from_supabase(self.wallet, limit=100)
```

**Behavior**:
- Syncs rejected leads from Supabase `rejection_feedback` table
- Runs every 6 hours
- Also runs on miner startup
- Records rejections in local cache to prevent resubmission

## Cooldown Periods

### Submission Cooldown: 30 Days
- No lead is resubmitted within 30 days of previous submission
- Applies to email, person, and company duplicates
- Cache entries older than 30 days are automatically cleaned up

### Rejection Cooldown: Permanent (365 days)
- Rejected leads are never resubmitted unless materially changed
- Material change = different email, company, role, or industry
- Effectively permanent (365 days is just for cache cleanup)

## Cache Structure

### `data/duplicate_cache.json`
```json
{
  "submitted_leads": {
    "email_hash": "2024-01-15T10:30:00+00:00"
  },
  "submitted_people": {
    "person_hash": "2024-01-15T10:30:00+00:00"
  },
  "submitted_companies": {
    "company_hash": "2024-01-15T10:30:00+00:00"
  }
}
```

### `data/rejected_leads.json`
```json
{
  "lead_hash": {
    "rejected_at": "2024-01-15T10:30:00+00:00",
    "rejection_reason": "Invalid email format; Name-email mismatch",
    "email": "normalized@example.com",
    "company": "Example Corp"
  }
}
```

## Thread Safety

All cache operations are protected by `threading.RLock()`:
- `_cache_lock`: Protects cache read/write operations
- Ensures thread-safe concurrent access
- Prevents race conditions in multi-threaded miner

## Validator-Safe Guarantees

1. **No Duplicate Emails**: Same email never submitted twice within 30 days
2. **No Duplicate People**: Same person (email + name) never submitted across companies
3. **No Duplicate Companies**: Same company never submitted multiple times
4. **No Rejected Resubmissions**: Rejected leads never resubmitted unless materially changed
5. **Persistent Storage**: Cache survives miner restarts
6. **Network-Wide Check**: Also checks Supabase `transparency_log` for network-wide duplicates

## Performance Considerations

- **Hash-based Lookup**: O(1) duplicate detection
- **Disk I/O**: Cached in memory, flushed to disk periodically
- **Cleanup**: Old entries automatically removed (prevents cache bloat)
- **Background Sync**: Rejected leads synced every 6 hours (non-blocking)

## Testing

To test duplicate detection:

```python
from neurons.duplicate_detector import check_duplicate, record_submission, get_cache_stats

# Check duplicate
lead = {"email": "test@example.com", "full_name": "John Doe", "business": "Example Corp"}
is_dup, dup_type, reason = check_duplicate(lead)
print(f"Duplicate: {is_dup}, Type: {dup_type}, Reason: {reason}")

# Record submission
record_submission(lead)

# Check stats
stats = get_cache_stats()
print(stats)
```

## Monitoring

Cache statistics available via `get_cache_stats()`:
- `submitted_emails`: Number of unique emails submitted
- `submitted_people`: Number of unique people submitted
- `submitted_companies`: Number of unique companies submitted
- `rejected_leads`: Number of rejected leads tracked

## Future Enhancements

1. **SQLite Backend**: Replace JSON files with SQLite for better performance
2. **Distributed Cache**: Share cache across miner instances
3. **Bloom Filters**: Use probabilistic data structures for faster lookups
4. **Material Change Detection**: Improve algorithm for detecting material changes
5. **Rejection Reason Analysis**: Learn from rejection patterns to improve lead quality

