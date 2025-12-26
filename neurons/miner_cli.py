#!/usr/bin/env python3
"""
Miner CLI - Observability Commands

Provides CLI commands for viewing miner observability data:
- Rejection statistics
- Daily summaries
- Submission logs
- Validator request/response logs
"""

import sys
import argparse
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from neurons.miner_observability import (
    get_rejection_statistics,
    print_rejection_statistics,
    generate_daily_summary
)


def cmd_rejections(args):
    """Print rejection statistics"""
    print_rejection_statistics(days=args.days)


def cmd_summary(args):
    """Generate and print daily summary"""
    summary = generate_daily_summary(date=args.date)
    
    print("\n" + "="*70)
    print(f"📊 DAILY SUMMARY - {summary['date']}")
    print("="*70)
    
    submissions = summary.get("submissions", {})
    print(f"\n📤 Submissions:")
    print(f"   Total: {submissions.get('total', 0)}")
    print(f"   Submitted: {submissions.get('submitted', 0)}")
    print(f"   Accepted: {submissions.get('accepted', 0)}")
    print(f"   Rejected: {submissions.get('rejected', 0)}")
    if submissions.get('submitted', 0) > 0:
        acceptance_rate = submissions.get('acceptance_rate', 0.0) * 100
        print(f"   Acceptance Rate: {acceptance_rate:.1f}%")
    
    validator = summary.get("validator_interactions", {})
    print(f"\n🔔 Validator Interactions:")
    print(f"   Requests Received: {validator.get('requests_received', 0)}")
    print(f"   Responses Sent: {validator.get('responses_sent', 0)}")
    avg_time = validator.get('avg_processing_time_seconds', 0.0)
    print(f"   Avg Processing Time: {avg_time:.3f}s")
    
    rejections = summary.get("rejections", {})
    print(f"\n❌ Rejections:")
    print(f"   Total: {rejections.get('total', 0)}")
    
    by_source = rejections.get("by_source", {})
    if by_source:
        print(f"   By Source:")
        for source, count in by_source.items():
            print(f"      {source.capitalize()}: {count}")
    
    by_reason = rejections.get("by_reason", {})
    if by_reason:
        print(f"   Top Reasons:")
        for i, (reason, count) in enumerate(list(by_reason.items())[:5], 1):
            print(f"      {i}. {reason}: {count}")
    
    quality = summary.get("quality_metrics", {})
    print(f"\n⭐ Quality Metrics:")
    print(f"   Avg Quality Score: {quality.get('avg_quality_score', 0.0):.3f}")
    print(f"   Submissions with Score: {quality.get('submissions_with_score', 0)}")
    
    print("="*70 + "\n")


def main():
    # Use add_help=False to avoid conflicts with bittensor's argument parser
    parser = argparse.ArgumentParser(
        description="Miner Observability CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        add_help=False,
        epilog="""
Examples:
  python neurons/miner_cli.py rejections          # Show rejection stats (last 7 days)
  python neurons/miner_cli.py rejections --days 30  # Show rejection stats (last 30 days)
  python neurons/miner_cli.py summary            # Show today's summary
  python neurons/miner_cli.py summary --date 2024-01-15  # Show summary for specific date
        """
    )
    parser.add_argument("-h", "--help", action="help", help="Show this help message and exit")
    
    subparsers = parser.add_subparsers(dest="command", help="Command to run")
    
    # Rejections command
    rejections_parser = subparsers.add_parser("rejections", help="Show rejection statistics")
    rejections_parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Number of days to analyze (default: 7)"
    )
    rejections_parser.set_defaults(func=cmd_rejections)
    
    # Summary command
    summary_parser = subparsers.add_parser("summary", help="Generate daily summary")
    summary_parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="Date (YYYY-MM-DD), defaults to today"
    )
    summary_parser.set_defaults(func=cmd_summary)
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    try:
        args.func(args)
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()

