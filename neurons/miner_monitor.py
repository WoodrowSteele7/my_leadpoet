"""
Miner Status Monitor

Tracks validator requests, miner responses, and current miner state.
Provides real-time status and historical logs.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional
import threading

# Status file paths
STATUS_DIR = Path("data/monitor")
STATUS_FILE = STATUS_DIR / "miner_status.json"
REQUESTS_LOG = STATUS_DIR / "validator_requests.jsonl"
RESPONSES_LOG = STATUS_DIR / "miner_responses.jsonl"

# Thread-safe lock for file operations
_lock = threading.Lock()


def ensure_monitor_dir():
    """Ensure monitor directory exists"""
    STATUS_DIR.mkdir(parents=True, exist_ok=True)


def log_validator_request(
    request_type: str,  # "AXON" or "HTTP"
    validator_hotkey: str,
    num_leads: int,
    business_desc: str = "",
    industry: str = "",
    region: str = "",
    timestamp: Optional[str] = None
):
    """Log a validator request"""
    ensure_monitor_dir()
    
    if timestamp is None:
        timestamp = datetime.now(timezone.utc).isoformat()
    
    entry = {
        "timestamp": timestamp,
        "type": request_type,
        "validator_hotkey": validator_hotkey,
        "num_leads": num_leads,
        "business_desc": business_desc,
        "industry": industry,
        "region": region
    }
    
    with _lock:
        try:
            with open(REQUESTS_LOG, "a") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            print(f"⚠️ Failed to log validator request: {e}")


def log_miner_response(
    request_type: str,
    validator_hotkey: str,
    num_leads_requested: int,
    num_leads_returned: int,
    leads_summary: List[Dict] = None,
    processing_time: float = 0.0,
    status: str = "success",
    error: str = None,
    timestamp: Optional[str] = None
):
    """Log miner response to validator request"""
    ensure_monitor_dir()
    
    if timestamp is None:
        timestamp = datetime.now(timezone.utc).isoformat()
    
    # Create summary of leads (business names and scores)
    leads_info = []
    if leads_summary:
        for lead in leads_summary[:10]:  # Limit to first 10
            leads_info.append({
                "business": lead.get("business", "Unknown"),
                "email": lead.get("email", "")[:20] + "..." if lead.get("email") else "",
                "intent_score": lead.get("miner_intent_score", 0),
                "fit_score": lead.get("miner_fit_score", 0),
                "quality_score": lead.get("miner_quality_score", 0)
            })
    
    entry = {
        "timestamp": timestamp,
        "type": request_type,
        "validator_hotkey": validator_hotkey,
        "num_leads_requested": num_leads_requested,
        "num_leads_returned": num_leads_returned,
        "processing_time_seconds": processing_time,
        "status": status,
        "error": error,
        "leads_summary": leads_info
    }
    
    with _lock:
        try:
            with open(RESPONSES_LOG, "a") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            print(f"⚠️ Failed to log miner response: {e}")


def update_miner_status(
    uid: Optional[int] = None,
    hotkey: str = "",
    is_registered: bool = False,
    leads_submitted_today: int = 0,
    leads_verified_today: int = 0,
    validator_requests_today: int = 0,
    validator_responses_today: int = 0,
    last_request_time: Optional[str] = None,
    last_response_time: Optional[str] = None
):
    """Update current miner status"""
    ensure_monitor_dir()
    
    status = {
        "uid": uid,
        "hotkey": hotkey,
        "is_registered": is_registered,
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "stats": {
            "leads_submitted_today": leads_submitted_today,
            "leads_verified_today": leads_verified_today,
            "validator_requests_today": validator_requests_today,
            "validator_responses_today": validator_responses_today,
            "last_request_time": last_request_time,
            "last_response_time": last_response_time
        }
    }
    
    with _lock:
        try:
            with open(STATUS_FILE, "w") as f:
                json.dump(status, f, indent=2)
        except Exception as e:
            print(f"⚠️ Failed to update miner status: {e}")


def get_miner_status() -> Dict:
    """Get current miner status"""
    ensure_monitor_dir()
    
    if not STATUS_FILE.exists():
        return {
            "uid": None,
            "hotkey": "",
            "is_registered": False,
            "last_updated": None,
            "stats": {}
        }
    
    with _lock:
        try:
            with open(STATUS_FILE, "r") as f:
                return json.load(f)
        except Exception as e:
            print(f"⚠️ Failed to read miner status: {e}")
            return {}


def get_recent_requests(limit: int = 20) -> List[Dict]:
    """Get recent validator requests"""
    ensure_monitor_dir()
    
    if not REQUESTS_LOG.exists():
        return []
    
    requests = []
    with _lock:
        try:
            with open(REQUESTS_LOG, "r") as f:
                lines = f.readlines()
                for line in lines[-limit:]:
                    if line.strip():
                        requests.append(json.loads(line))
        except Exception as e:
            print(f"⚠️ Failed to read requests log: {e}")
    
    return list(reversed(requests))  # Most recent first


def get_recent_responses(limit: int = 20) -> List[Dict]:
    """Get recent miner responses"""
    ensure_monitor_dir()
    
    if not RESPONSES_LOG.exists():
        return []
    
    responses = []
    with _lock:
        try:
            with open(RESPONSES_LOG, "r") as f:
                lines = f.readlines()
                for line in lines[-limit:]:
                    if line.strip():
                        responses.append(json.loads(line))
        except Exception as e:
            print(f"⚠️ Failed to read responses log: {e}")
    
    return list(reversed(responses))  # Most recent first


def print_status():
    """Print current miner status in a readable format"""
    status = get_miner_status()
    recent_requests = get_recent_requests(limit=5)
    recent_responses = get_recent_responses(limit=5)
    
    print("\n" + "="*70)
    print("📊 MINER STATUS")
    print("="*70)
    
    if status.get("uid") is not None:
        print(f"✅ Registered: UID {status['uid']}")
    else:
        print("⚠️  Not registered")
    
    print(f"🔑 Hotkey: {status.get('hotkey', 'Unknown')[:20]}...")
    print(f"🕐 Last Updated: {status.get('last_updated', 'Never')}")
    
    stats = status.get("stats", {})
    print("\n📈 Today's Stats:")
    print(f"   Leads Submitted: {stats.get('leads_submitted_today', 0)}")
    print(f"   Leads Verified: {stats.get('leads_verified_today', 0)}")
    print(f"   Validator Requests: {stats.get('validator_requests_today', 0)}")
    print(f"   Responses Sent: {stats.get('validator_responses_today', 0)}")
    
    if recent_requests:
        print("\n🔔 Recent Validator Requests:")
        for i, req in enumerate(recent_requests, 1):
            print(f"   [{i}] {req.get('type')} from {req.get('validator_hotkey', 'unknown')[:20]}...")
            print(f"       Requested: {req.get('num_leads')} leads | Industry: {req.get('industry', 'any')}")
            print(f"       Time: {req.get('timestamp', '')[:19]}")
    
    if recent_responses:
        print("\n📤 Recent Responses:")
        for i, resp in enumerate(recent_responses, 1):
            status_icon = "✅" if resp.get('status') == 'success' else "❌"
            print(f"   [{i}] {status_icon} {resp.get('type')} → {resp.get('num_leads_returned', 0)}/{resp.get('num_leads_requested', 0)} leads")
            print(f"       Time: {resp.get('timestamp', '')[:19]} | Duration: {resp.get('processing_time_seconds', 0):.2f}s")
            if resp.get('error'):
                print(f"       Error: {resp.get('error')}")
    
    print("="*70 + "\n")


if __name__ == "__main__":
    # Command-line interface
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "status":
        print_status()
    elif len(sys.argv) > 1 and sys.argv[1] == "requests":
        requests = get_recent_requests(limit=50)
        print(f"\n📋 Last {len(requests)} Validator Requests:\n")
        for req in requests:
            print(f"[{req.get('timestamp', '')[:19]}] {req.get('type')} | "
                  f"{req.get('validator_hotkey', 'unknown')[:20]}... | "
                  f"{req.get('num_leads')} leads | {req.get('industry', 'any')}")
    elif len(sys.argv) > 1 and sys.argv[1] == "responses":
        responses = get_recent_responses(limit=50)
        print(f"\n📤 Last {len(responses)} Miner Responses:\n")
        for resp in responses:
            status_icon = "✅" if resp.get('status') == 'success' else "❌"
            print(f"[{resp.get('timestamp', '')[:19]}] {status_icon} {resp.get('type')} | "
                  f"{resp.get('num_leads_returned', 0)}/{resp.get('num_leads_requested', 0)} leads | "
                  f"{resp.get('processing_time_seconds', 0):.2f}s")
    else:
        print("Usage:")
        print("  python neurons/miner_monitor.py status     - Show current status")
        print("  python neurons/miner_monitor.py requests  - Show recent requests")
        print("  python neurons/miner_monitor.py responses - Show recent responses")

