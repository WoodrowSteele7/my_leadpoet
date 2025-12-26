#!/bin/bash
# NEXT STEPS - Simple Action Checklist
# Run this after adding Firecrawl credits

cat << 'EOF'

╔═══════════════════════════════════════════════════════════════╗
║           🚀 YOUR NEXT STEPS TO HIGH SCORES                   ║
╚═══════════════════════════════════════════════════════════════╝

┌───────────────────────────────────────────────────────────────┐
│ STEP 1: ADD FIRECRAWL CREDITS (5 minutes)                     │
├───────────────────────────────────────────────────────────────┤
│ 1. Go to: https://firecrawl.dev/pricing                       │
│ 2. Sign in with your account                                  │
│ 3. Choose: Growth Plan ($50/mo, 2000 credits) ⭐             │
│ 4. Complete payment                                            │
│ 5. Verify credits appear in dashboard                         │
│                                                                │
│ ✅ DONE? Check: https://firecrawl.dev/billing                 │
└───────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│ STEP 2: UPDATE API KEY (if changed)                           │
├───────────────────────────────────────────────────────────────┤
│ If you got a NEW API key:                                     │
│                                                                │
│ $ nano miner_models/lead_sorcerer_main/.env                   │
│                                                                │
│ Update this line:                                             │
│ FIRECRAWL_KEY=fc-YOUR-NEW-KEY-HERE                            │
│                                                                │
│ Save: Ctrl+X, Y, Enter                                        │
└───────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│ STEP 3: RESTART MINER (30 seconds)                            │
├───────────────────────────────────────────────────────────────┤
│ $ cd /root/leadpoet                                            │
│ $ ./restart_miner_optimized.sh                                │
│                                                                │
│ This will:                                                     │
│ • Stop current miner                                           │
│ • Validate API keys                                            │
│ • Clear old logs                                               │
│ • Start with optimized settings                               │
└───────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│ STEP 4: VERIFY SUCCESS (2-3 minutes)                          │
├───────────────────────────────────────────────────────────────┤
│ Watch logs:                                                    │
│ $ pm2 logs leadpoet-miner                                      │
│                                                                │
│ ✅ GOOD SIGNS (Success):                                      │
│    • "Successfully extracted X contacts"                       │
│    • "Submitted X leads"                                       │
│    • "Lead validation passed"                                  │
│    • No "Payment Required" errors                             │
│                                                                │
│ ❌ BAD SIGNS (Need to fix):                                   │
│    • "Payment Required"                                        │
│    • "Insufficient credits"                                    │
│    • "Invalid API key"                                         │
│                                                                │
│ Exit logs: Ctrl+C                                             │
└───────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│ STEP 5: CHECK STATISTICS (After 15 minutes)                   │
├───────────────────────────────────────────────────────────────┤
│ $ python check_status.py                                       │
│                                                                │
│ ✅ SUCCESS INDICATORS:                                        │
│    Leads Submitted: > 0 (not 0)                               │
│    Leads Verified: > 0 (validator accepted)                   │
│    Validator Requests: > 0                                     │
│                                                                │
│ If all zeros: Wait another 15 minutes and check again         │
└───────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│ 📊 EXPECTED TIMELINE                                           │
├───────────────────────────────────────────────────────────────┤
│ Hour 1:     First leads generated and submitted               │
│ Hour 2-3:   Validators start accepting leads                   │
│ Day 1:      Score: 6-7/10                                     │
│ Week 1:     Score: 7-8/10 (as diversity improves)             │
│ Month 1:    Score: 8-9/10 (optimized based on feedback)       │
└───────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│ 🔧 MONITORING COMMANDS                                         │
├───────────────────────────────────────────────────────────────┤
│ View logs:          pm2 logs leadpoet-miner                    │
│ Check status:       python check_status.py                    │
│ PM2 status:         pm2 status                                │
│ Restart:            ./restart_miner_optimized.sh              │
│ Monitor dashboard:  pm2 monit                                 │
└───────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│ ❓ TROUBLESHOOTING                                             │
├───────────────────────────────────────────────────────────────┤
│ Q: Still seeing "Payment Required"?                           │
│ A: 1. Verify credits added at firecrawl.dev/billing          │
│    2. Check API key is correct in .env                        │
│    3. Restart miner: ./restart_miner_optimized.sh             │
│                                                                │
│ Q: Leads generating but not submitting?                       │
│ A: 1. Check validation logs for rejection reasons            │
│    2. Common: personal emails, name mismatch                  │
│    3. Wait for next cycle (60s) - may improve               │
│                                                                │
│ Q: Stats still showing zeros after 1 hour?                    │
│ A: 1. Check logs for errors: pm2 logs leadpoet-miner         │
│    2. Verify miner is registered: check_status.py            │
│    3. Check network connection and Bittensor sync             │
└───────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│ 📚 DOCUMENTATION                                               │
├───────────────────────────────────────────────────────────────┤
│ • QUICK_START_GUIDE.md                                         │
│ • PROFESSIONAL_IMPLEMENTATION_COMPLETE.md                      │
│ • README.md (original project docs)                           │
└───────────────────────────────────────────────────────────────┘

╔═══════════════════════════════════════════════════════════════╗
║  🎯 SUMMARY: All code is ready. Just add credits and restart! ║
╚═══════════════════════════════════════════════════════════════╝

EOF
