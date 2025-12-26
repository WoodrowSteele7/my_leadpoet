"""
Miner Observability System

Provides structured logging, correlation IDs, and rejection tracking
to explain validator behavior without degrading response performance.

Features:
- Correlation ID per lead (tracks lead through entire lifecycle)
- Structured logs for submissions, validator requests/responses
- Rejection statistics and tracking
- Daily summary logs
- Non-blocking async logging (doesn't slow down responses)
"""

import json
import os
import uuid
import hashlib
import threading
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
import bittensor as bt
from Leadpoet.utils.utils_lead_extraction import get_email, get_company


# Data directory
DATA_DIR = Path("data/observability")
SUBMISSIONS_LOG = DATA_DIR / "submissions.jsonl"
VALIDATOR_REQUESTS_LOG = DATA_DIR / "validator_requests.jsonl"
VALIDATOR_RESPONSES_LOG = DATA_DIR / "validator_responses.jsonl"
REJECTIONS_LOG = DATA_DIR / "rejections.jsonl"
DAILY_SUMMARY_LOG = DATA_DIR / "daily_summaries.jsonl"

# Thread-safe lock for file operations
_log_lock = threading.RLock()


def ensure_observability_dir():
    """Ensure observability directory exists"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def generate_correlation_id() -> str:
    """Generate unique correlation ID for tracking a lead through its lifecycle"""
    return str(uuid.uuid4())


def generate_lead_id(lead: Dict) -> str:
    """Generate deterministic lead ID from lead data"""
    email = get_email(lead)
    company = get_company(lead)
    timestamp = lead.get("submission_timestamp", datetime.now(timezone.utc).isoformat())
    
    # Create deterministic hash
    key = f"{email}|{company}|{timestamp}"
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def log_submission(
    lead: Dict,
    correlation_id: str,
    miner_hotkey: str,
    submission_status: str = "submitted",  # "submitted", "accepted", "rejected"
    gateway_response: Optional[Dict] = None,
    timestamp: Optional[str] = None
):
    """
    Log structured submission event (non-blocking).
    
    Args:
        lead: Lead dictionary
        correlation_id: Unique correlation ID for this lead
        miner_hotkey: Miner's hotkey
        submission_status: "submitted", "accepted", or "rejected"
        gateway_response: Gateway response dict (if available)
        timestamp: ISO timestamp (defaults to now)
    """
    ensure_observability_dir()
    
    if timestamp is None:
        timestamp = datetime.now(timezone.utc).isoformat()
    
    lead_id = generate_lead_id(lead)
    email = get_email(lead)
    company = get_company(lead)
    
    entry = {
        "timestamp": timestamp,
        "correlation_id": correlation_id,
        "lead_id": lead_id,
        "miner_hotkey": miner_hotkey,
        "submission_status": submission_status,
        "lead": {
            "email": email[:50] if email else "",  # Truncate for privacy
            "company": company[:100] if company else "",
            "role": lead.get("role", "")[:50],
            "industry": lead.get("industry", "")[:50],
            "quality_score": lead.get("quality_score", 0.0),
            "validation_score": lead.get("validation_score", 0.0),
        },
        "gateway_response": gateway_response or {}
    }
    
    # Non-blocking write (fire-and-forget)
    def _write():
        try:
            with _log_lock:
                with open(SUBMISSIONS_LOG, "a") as f:
                    f.write(json.dumps(entry) + "\n")
        except Exception as e:
            bt.logging.debug(f"Failed to log submission: {e}")
    
    # Write in background thread (non-blocking)
    threading.Thread(target=_write, daemon=True).start()


def log_validator_request(
    request_id: str,
    correlation_id: str,
    validator_hotkey: str,
    request_type: str,  # "AXON" or "HTTP"
    num_leads_requested: int,
    business_desc: str = "",
    industry: str = "",
    region: str = "",
    timestamp: Optional[str] = None
):
    """
    Log structured validator request (non-blocking).
    
    Args:
        request_id: Unique request ID
        correlation_id: Correlation ID for this request
        validator_hotkey: Validator's hotkey
        request_type: "AXON" or "HTTP"
        num_leads_requested: Number of leads requested
        business_desc: Business description
        industry: Industry filter
        region: Region filter
        timestamp: ISO timestamp (defaults to now)
    """
    ensure_observability_dir()
    
    if timestamp is None:
        timestamp = datetime.now(timezone.utc).isoformat()
    
    entry = {
        "timestamp": timestamp,
        "request_id": request_id,
        "correlation_id": correlation_id,
        "validator_hotkey": validator_hotkey,
        "request_type": request_type,
        "num_leads_requested": num_leads_requested,
        "business_desc": business_desc[:200] if business_desc else "",
        "industry": industry[:50] if industry else "",
        "region": region[:50] if region else ""
    }
    
    # Non-blocking write
    def _write():
        try:
            with _log_lock:
                with open(VALIDATOR_REQUESTS_LOG, "a") as f:
                    f.write(json.dumps(entry) + "\n")
        except Exception as e:
            bt.logging.debug(f"Failed to log validator request: {e}")
    
    threading.Thread(target=_write, daemon=True).start()


def log_validator_response(
    request_id: str,
    correlation_id: str,
    validator_hotkey: str,
    request_type: str,
    num_leads_requested: int,
    num_leads_returned: int,
    leads: List[Dict],
    processing_time: float = 0.0,
    status: str = "success",
    error: Optional[str] = None,
    timestamp: Optional[str] = None
):
    """
    Log structured validator response (non-blocking).
    
    Args:
        request_id: Request ID (matches validator request)
        correlation_id: Correlation ID (matches validator request)
        validator_hotkey: Validator's hotkey
        request_type: "AXON" or "HTTP"
        num_leads_requested: Number of leads requested
        num_leads_returned: Number of leads returned
        leads: List of lead dictionaries returned
        processing_time: Processing time in seconds
        status: "success" or "error"
        error: Error message (if status is "error")
        timestamp: ISO timestamp (defaults to now)
    """
    ensure_observability_dir()
    
    if timestamp is None:
        timestamp = datetime.now(timezone.utc).isoformat()
    
    # Create summary of leads (with correlation IDs)
    leads_summary = []
    for lead in leads[:20]:  # Limit to first 20
        lead_correlation_id = lead.get("correlation_id", "")
        leads_summary.append({
            "correlation_id": lead_correlation_id,
            "lead_id": generate_lead_id(lead),
            "email": get_email(lead)[:30] if get_email(lead) else "",
            "company": get_company(lead)[:50] if get_company(lead) else "",
            "quality_score": lead.get("quality_score", 0.0),
        })
    
    entry = {
        "timestamp": timestamp,
        "request_id": request_id,
        "correlation_id": correlation_id,
        "validator_hotkey": validator_hotkey,
        "request_type": request_type,
        "num_leads_requested": num_leads_requested,
        "num_leads_returned": num_leads_returned,
        "processing_time_seconds": processing_time,
        "status": status,
        "error": error,
        "leads": leads_summary
    }
    
    # Non-blocking write
    def _write():
        try:
            with _log_lock:
                with open(VALIDATOR_RESPONSES_LOG, "a") as f:
                    f.write(json.dumps(entry) + "\n")
        except Exception as e:
            bt.logging.debug(f"Failed to log validator response: {e}")
    
    threading.Thread(target=_write, daemon=True).start()


def log_rejection(
    lead: Dict,
    correlation_id: str,
    rejection_reason: str,
    rejection_source: str = "validator",  # "validator", "gateway", "internal"
    validator_hotkey: Optional[str] = None,
    timestamp: Optional[str] = None
):
    """
    Log structured rejection event (non-blocking).
    
    Args:
        lead: Lead dictionary
        correlation_id: Correlation ID for this lead
        rejection_reason: Human-readable rejection reason
        rejection_source: "validator", "gateway", or "internal"
        validator_hotkey: Validator hotkey (if rejected by validator)
        timestamp: ISO timestamp (defaults to now)
    """
    ensure_observability_dir()
    
    if timestamp is None:
        timestamp = datetime.now(timezone.utc).isoformat()
    
    lead_id = generate_lead_id(lead)
    email = get_email(lead)
    company = get_company(lead)
    
    entry = {
        "timestamp": timestamp,
        "correlation_id": correlation_id,
        "lead_id": lead_id,
        "rejection_source": rejection_source,
        "rejection_reason": rejection_reason[:500],  # Truncate long reasons
        "validator_hotkey": validator_hotkey or "",
        "lead": {
            "email": email[:50] if email else "",
            "company": company[:100] if company else "",
            "role": lead.get("role", "")[:50],
            "industry": lead.get("industry", "")[:50],
            "quality_score": lead.get("quality_score", 0.0),
        }
    }
    
    # Non-blocking write
    def _write():
        try:
            with _log_lock:
                with open(REJECTIONS_LOG, "a") as f:
                    f.write(json.dumps(entry) + "\n")
        except Exception as e:
            bt.logging.debug(f"Failed to log rejection: {e}")
    
    threading.Thread(target=_write, daemon=True).start()


def sync_rejections_from_supabase(wallet, limit: int = 100):
    """
    Sync rejection feedback from Supabase and log to observability system.
    
    This is called periodically to update rejection logs with validator feedback.
    
    Args:
        wallet: Bittensor wallet
        limit: Maximum number of rejection records to sync
        
    Returns:
        int: Number of rejections synced
    """
    try:
        from Leadpoet.utils.cloud_db import get_rejection_feedback
        
        feedback_records = get_rejection_feedback(wallet, limit=limit)
        
        if not feedback_records:
            return 0
        
        synced_count = 0
        
        for record in feedback_records:
            lead_snapshot = record.get("lead_snapshot", {})
            if not lead_snapshot:
                continue
            
            # Generate correlation ID from lead snapshot
            correlation_id = generate_correlation_id()
            
            # Extract rejection reason
            rejection_summary = record.get("rejection_summary", {})
            common_failures = rejection_summary.get("common_failures", [])
            
            if common_failures:
                reasons = [f"{f.get('check_name', '')}: {f.get('message', '')}" for f in common_failures[:3]]
                rejection_reason = "; ".join(reasons)
            else:
                rejection_reason = "Rejected by validators"
            
            # Log rejection
            log_rejection(
                lead=lead_snapshot,
                correlation_id=correlation_id,
                rejection_reason=rejection_reason,
                rejection_source="validator",
                validator_hotkey=None,  # Could extract from record if available
                timestamp=record.get("consensus_timestamp")
            )
            
            synced_count += 1
        
        return synced_count
        
    except Exception as e:
        bt.logging.debug(f"Failed to sync rejections from Supabase: {e}")
        return 0


def generate_daily_summary(date: Optional[str] = None) -> Dict:
    """
    Generate daily summary statistics.
    
    Args:
        date: Date string (YYYY-MM-DD), defaults to today
        
    Returns:
        Dict with daily statistics
    """
    ensure_observability_dir()
    
    if date is None:
        date = datetime.now(timezone.utc).date().isoformat()
    
    # Parse date
    try:
        target_date = datetime.fromisoformat(date).date()
    except Exception:
        target_date = datetime.now(timezone.utc).date()
    
    # Read all logs for this date
    submissions = []
    requests = []
    responses = []
    rejections = []
    
    # Read submissions
    if SUBMISSIONS_LOG.exists():
        try:
            with open(SUBMISSIONS_LOG, "r") as f:
                for line in f:
                    if line.strip():
                        entry = json.loads(line)
                        entry_date = datetime.fromisoformat(entry["timestamp"].replace('Z', '+00:00')).date()
                        if entry_date == target_date:
                            submissions.append(entry)
        except Exception:
            pass
    
    # Read validator requests
    if VALIDATOR_REQUESTS_LOG.exists():
        try:
            with open(VALIDATOR_REQUESTS_LOG, "r") as f:
                for line in f:
                    if line.strip():
                        entry = json.loads(line)
                        entry_date = datetime.fromisoformat(entry["timestamp"].replace('Z', '+00:00')).date()
                        if entry_date == target_date:
                            requests.append(entry)
        except Exception:
            pass
    
    # Read validator responses
    if VALIDATOR_RESPONSES_LOG.exists():
        try:
            with open(VALIDATOR_RESPONSES_LOG, "r") as f:
                for line in f:
                    if line.strip():
                        entry = json.loads(line)
                        entry_date = datetime.fromisoformat(entry["timestamp"].replace('Z', '+00:00')).date()
                        if entry_date == target_date:
                            responses.append(entry)
        except Exception:
            pass
    
    # Read rejections
    if REJECTIONS_LOG.exists():
        try:
            with open(REJECTIONS_LOG, "r") as f:
                for line in f:
                    if line.strip():
                        entry = json.loads(line)
                        entry_date = datetime.fromisoformat(entry["timestamp"].replace('Z', '+00:00')).date()
                        if entry_date == target_date:
                            rejections.append(entry)
        except Exception:
            pass
    
    # Calculate statistics
    submitted_count = len([s for s in submissions if s.get("submission_status") == "submitted"])
    accepted_count = len([s for s in submissions if s.get("submission_status") == "accepted"])
    rejected_count = len([s for s in submissions if s.get("submission_status") == "rejected"])
    
    validator_requests_count = len(requests)
    validator_responses_count = len(responses)
    
    # Rejection reasons breakdown
    rejection_reasons = defaultdict(int)
    for rejection in rejections:
        reason = rejection.get("rejection_reason", "Unknown")
        # Extract first part of reason (before semicolon)
        reason_key = reason.split(";")[0].strip()
        rejection_reasons[reason_key] += 1
    
    # Average processing time
    avg_processing_time = 0.0
    if responses:
        times = [r.get("processing_time_seconds", 0.0) for r in responses]
        avg_processing_time = sum(times) / len(times) if times else 0.0
    
    # Average quality score
    avg_quality_score = 0.0
    quality_scores = []
    for submission in submissions:
        score = submission.get("lead", {}).get("quality_score", 0.0)
        if score > 0:
            quality_scores.append(score)
    if quality_scores:
        avg_quality_score = sum(quality_scores) / len(quality_scores)
    
    summary = {
        "date": date,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "submissions": {
            "total": len(submissions),
            "submitted": submitted_count,
            "accepted": accepted_count,
            "rejected": rejected_count,
            "acceptance_rate": accepted_count / submitted_count if submitted_count > 0 else 0.0
        },
        "validator_interactions": {
            "requests_received": validator_requests_count,
            "responses_sent": validator_responses_count,
            "avg_processing_time_seconds": avg_processing_time
        },
        "rejections": {
            "total": len(rejections),
            "by_reason": dict(rejection_reasons),
            "by_source": {
                "validator": len([r for r in rejections if r.get("rejection_source") == "validator"]),
                "gateway": len([r for r in rejections if r.get("rejection_source") == "gateway"]),
                "internal": len([r for r in rejections if r.get("rejection_source") == "internal"])
            }
        },
        "quality_metrics": {
            "avg_quality_score": avg_quality_score,
            "submissions_with_score": len(quality_scores)
        }
    }
    
    # Log daily summary
    def _write():
        try:
            with _log_lock:
                with open(DAILY_SUMMARY_LOG, "a") as f:
                    f.write(json.dumps(summary) + "\n")
        except Exception as e:
            bt.logging.debug(f"Failed to log daily summary: {e}")
    
    threading.Thread(target=_write, daemon=True).start()
    
    return summary


def get_rejection_statistics(days: int = 7) -> Dict:
    """
    Get rejection statistics for the last N days.
    
    Args:
        days: Number of days to analyze (default: 7)
        
    Returns:
        Dict with rejection statistics
    """
    ensure_observability_dir()
    
    if not REJECTIONS_LOG.exists():
        return {
            "total_rejections": 0,
            "by_reason": {},
            "by_source": {},
            "by_date": {}
        }
    
    cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
    
    rejections = []
    try:
        with open(REJECTIONS_LOG, "r") as f:
            for line in f:
                if line.strip():
                    entry = json.loads(line)
                    entry_date = datetime.fromisoformat(entry["timestamp"].replace('Z', '+00:00'))
                    if entry_date >= cutoff_date:
                        rejections.append(entry)
    except Exception:
        return {"total_rejections": 0, "by_reason": {}, "by_source": {}, "by_date": {}}
    
    # Group by reason
    by_reason = defaultdict(int)
    for rejection in rejections:
        reason = rejection.get("rejection_reason", "Unknown")
        reason_key = reason.split(";")[0].strip()
        by_reason[reason_key] += 1
    
    # Group by source
    by_source = defaultdict(int)
    for rejection in rejections:
        source = rejection.get("rejection_source", "unknown")
        by_source[source] += 1
    
    # Group by date
    by_date = defaultdict(int)
    for rejection in rejections:
        date = datetime.fromisoformat(rejection["timestamp"].replace('Z', '+00:00')).date().isoformat()
        by_date[date] += 1
    
    return {
        "total_rejections": len(rejections),
        "period_days": days,
        "by_reason": dict(sorted(by_reason.items(), key=lambda x: x[1], reverse=True)),
        "by_source": dict(by_source),
        "by_date": dict(sorted(by_date.items()))
    }


def print_rejection_statistics(days: int = 7):
    """Print rejection statistics in a readable format"""
    stats = get_rejection_statistics(days=days)
    
    print("\n" + "="*70)
    print(f"📊 REJECTION STATISTICS (Last {days} days)")
    print("="*70)
    
    print(f"\nTotal Rejections: {stats['total_rejections']}")
    
    if stats['by_source']:
        print("\nBy Source:")
        for source, count in stats['by_source'].items():
            print(f"   {source.capitalize()}: {count}")
    
    if stats['by_reason']:
        print("\nTop Rejection Reasons:")
        for i, (reason, count) in enumerate(list(stats['by_reason'].items())[:10], 1):
            print(f"   {i}. {reason}: {count}")
    
    if stats['by_date']:
        print("\nBy Date:")
        for date, count in list(stats['by_date'].items())[-7:]:  # Last 7 days
            print(f"   {date}: {count}")
    
    print("="*70 + "\n")

