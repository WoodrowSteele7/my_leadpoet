# Hard Rejection Gate - Critical for Validator Score

## ✅ STEP 4 COMPLETE: Hard Rejection Gate Added

**Problem**: Leads with missing emails or forbidden roles (sales, support, marketing, etc.) were being submitted, causing guaranteed validator rejections and score loss.

**Solution**: Added `should_submit_lead()` function as a final gate before submission to reject leads that will definitely be rejected.

## Implementation

### Function Location
**File**: `neurons/miner.py`
**Function**: `should_submit_lead(lead: dict) -> bool`
**Location**: Lines 56-95 (before Miner class definition)

### Integration Point
**File**: `neurons/miner.py`
**Location**: Lines 810-830 (before submission attempt logging)

The gate is placed:
1. ✅ After duplicate detection
2. ✅ After cloud duplicate check
3. ✅ Before submission attempt logging
4. ✅ Before gateway presigned URL request

## Rejection Criteria

The gate rejects leads if:

1. **Missing Email**: `if not lead.get("email")`
   - Email is required for all submissions
   - Prevents guaranteed rejection

2. **Forbidden Roles**: Contains any of:
   - `sales`
   - `support`
   - `marketing`
   - `recruit`
   - `hr`
   - `talent`
   - `careers`

## Code

```python
def should_submit_lead(lead: dict) -> bool:
    """
    Hard rejection gate - final check before submission.
    
    This function prevents submission of leads that will definitely be rejected:
    - Missing email
    - Forbidden roles (sales, support, marketing, recruit, hr, talent, careers)
    
    RATIONALE: This saves validator score by preventing guaranteed rejections.
    
    Args:
        lead: Lead dictionary to check
        
    Returns:
        True if lead should be submitted, False if it should be rejected
    """
    # Reject if email is missing
    if not lead.get("email"):
        return False
    
    # Get job title (check both 'job_title' and 'role' fields)
    title = (lead.get("job_title") or lead.get("role") or "").lower()
    
    # Forbidden role keywords
    forbidden = [
        "sales",
        "support",
        "marketing",
        "recruit",
        "hr",
        "talent",
        "careers"
    ]
    
    # Reject if title contains any forbidden keyword
    if any(word in title for word in forbidden):
        return False
    
    return True
```

## Usage

```python
# In submission loop (neurons/miner.py, line ~810)
if not should_submit_lead(lead):
    rejection_reason = "Hard rejection gate: Missing email or forbidden role"
    print(f"⏭️  Skipping lead (hard rejection gate): {business_name} - {rejection_reason}")
    # Log rejection for observability
    continue

# Proceed with submission
# ... submission code ...
```

## Impact

This gate ensures:
1. **No Missing Emails**: All submitted leads have emails
2. **No Forbidden Roles**: Sales, support, marketing, HR roles are filtered out
3. **Validator Trust**: Prevents guaranteed rejections
4. **Score Protection**: Saves validator score by avoiding bad submissions

## Testing

All test cases pass:
```bash
✅ CEO with email: True
✅ Missing email: False
✅ Sales role: False
✅ Support role: False
✅ Marketing role: False
✅ HR role: False
✅ VP Operations: True
✅ Recruiter role: False
```

## Observability

Rejections are logged with:
- `rejection_source`: "hard_rejection_gate"
- `rejection_reason`: "Hard rejection gate: Missing email or forbidden role"
- Correlation ID for tracking

## Notes

- The gate checks both `job_title` and `role` fields
- Case-insensitive matching for forbidden keywords
- Rejections are logged for observability
- This is the LAST check before submission (saves API calls and score)

