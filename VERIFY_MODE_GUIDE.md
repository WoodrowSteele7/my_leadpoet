# Crawl Verification Mode

## Quick Start

Enable verification mode for a single domain:

```bash
export LEADPOET_VERIFY_MODE=1
pm2 restart 0
```

Or use the verification script:

```bash
./verify_crawl.sh forwardair.com
```

## What VERIFY_MODE Does

1. **Fresh Scrapes**: Sets `maxAge=0` (disables cache) for guaranteed fresh data
2. **Expanded URLs**: Scrapes up to 12 URLs instead of 3:
   - `/team`, `/leadership`, `/executive-team`, `/management-team`
   - `/our-team`, `/people`, `/about/leadership`, `/company/leadership`
   - `/about-us/leadership`, `/about-us/team`, `/about`, homepage
3. **Debug Logging**: Shows evidence snippets (200-400 chars) when no team members found
4. **Relaxed Filters**: Only requires `name + role` (allows missing email)

## Expected Logs

### Normal Mode
```
🌐 Truncating extraction URLs for example.com to top 3 (was 7) [verify_mode=False]
💰 Cost optimization: maxAge=259200s (~3.0 days), blockAds=True, removeBase64Images=True
👥 Contacts parsed: domain=example.com, team_members_in=0, contacts_out=0
```

### Verify Mode
```
🌐 Using 12 extraction URLs for example.com [verify_mode=True]
🔍 VERIFY_MODE: Fresh scrape (maxAge=0), 12 URLs: ['https://example.com', 'https://example.com/about', ...]
⚠️ SCRAPE SUCCESS BUT NO MEMBERS: example.com - reason=no_members_extracted, no_team_flag=False, evidence=1234chars
   Evidence snippet: Welcome to Example Corp. We are a leading logistics provider with offices worldwide. Our solutions include...
👥 Contacts parsed: domain=example.com, team_members_in=5, contacts_out=5
```

### Success with Team Members
```
✅ SCRAPE SUCCESS: example.com - extracted 5 team members, evidence=4567chars, cached to example.com
👥 Contacts parsed: domain=example.com, team_members_in=5, contacts_out=5
🔁 Contact order shuffled: domain=example.com, epoch=0, count=5, method=deterministic_epoch
```

## Environment Variables

- `LEADPOET_VERIFY_MODE=1` — Enable verification mode
- `LEADPOET_VERIFY_MODE=0` or unset — Normal production mode (default)

## Use Cases

- Debug why extraction returns 0 team members
- Test new domains before adding to production pool
- Investigate Firecrawl response quality
- Validate leadership page discovery
- Ensure contact filters aren't too strict

## Disable After Testing

```bash
unset LEADPOET_VERIFY_MODE
pm2 restart 0
```
