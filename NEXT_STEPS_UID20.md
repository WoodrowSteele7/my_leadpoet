# Next Steps for Miner UID 20

## ✅ Registration Complete!
Your miner is registered with **UID 20** on Leadpoet subnet (netuid 71).

---

## Step 1: Publish Your IP Address (One-Time Setup)

You need to publish your public IP address and port so validators can connect to your miner.

### Get Your Public IP:
```bash
curl -s ifconfig.me
# OR
curl -s ipinfo.io/ip
```

### Publish Your IP:
```bash
python scripts/post_ip.py \
    --netuid 71 \
    --subtensor_network finney \
    --wallet_name miner \
    --wallet_hotkey default \
    --external_ip YOUR_PUBLIC_IP \
    --external_port 18091
```

**Replace `YOUR_PUBLIC_IP`** with your actual public IP address.

**Note**: If you're behind a firewall or NAT, make sure port 18091 is open and forwarded.

---

## Step 2: Set Up API Keys (Required)

Your miner needs API keys to generate leads. Create a `.env` file:

```bash
# Copy the example file
cp env.example .env

# Edit .env and add your API keys
nano .env  # or use your preferred editor
```

### Required API Keys for Miners:

1. **FIRECRAWL_API_KEY** - Web scraping
   - Get it at: https://firecrawl.dev/

2. **OPENROUTER_KEY** - AI classification
   - Get it at: https://openrouter.ai/

3. **SCRAPINGDOG_API_KEY** - Google Search
   - Get it at: https://www.scrapingdog.com/

### Example .env file:
```bash
FIRECRAWL_API_KEY=your_firecrawl_key_here
OPENROUTER_KEY=your_openrouter_key_here
SCRAPINGDOG_API_KEY=your_scrapingdog_key_here
```

---

## Step 3: Start Your Miner

Once your IP is published and API keys are set, start the miner:

```bash
python neurons/miner.py \
    --wallet_name miner \
    --wallet_hotkey default \
    --netuid 71 \
    --subtensor_network finney
```

### Optional: Run in Background (using screen/tmux):

```bash
# Using screen
screen -S miner
python neurons/miner.py --wallet_name miner --wallet_hotkey default --netuid 71 --subtensor_network finney
# Press Ctrl+A then D to detach

# To reattach later:
screen -r miner
```

---

## Step 4: Verify Miner is Running

### Check Miner Status:

1. **Look for these success messages**:
   - ✅ "Wallet registered with UID: 20"
   - ✅ "Miner initialized"
   - ✅ "Starting miner..."

2. **Check for errors**:
   - Missing API keys will cause failures
   - Network issues will show connection errors
   - Registration issues will show UID warnings

### Monitor Logs:

Watch for:
- Lead generation activity
- Submission attempts
- Validator requests
- Any error messages

---

## Step 5: Monitor Your Performance

### Check Your Miner Status:

```bash
# View recent logs
tail -f logs/miner.log  # if logging to file

# Or check the console output
```

### Key Metrics to Watch:

1. **Lead Generation**: Are leads being generated?
2. **Submissions**: Are leads being submitted successfully?
3. **Validator Responses**: Are validators querying your miner?
4. **Rejections**: Check rejection reasons to improve quality

---

## Troubleshooting

### Miner Not Starting:

1. **Check API Keys**:
   ```bash
   python3 -c "from dotenv import load_dotenv; import os; load_dotenv(); print('FIRECRAWL:', 'SET' if os.getenv('FIRECRAWL_API_KEY') else 'NOT SET')"
   ```

2. **Check Registration**:
   - Verify UID 20 is correct
   - Ensure wallet name/hotkey match registration

3. **Check IP Publishing**:
   - Re-run `post_ip.py` if needed
   - Verify port 18091 is accessible

### No Leads Being Generated:

1. **Check API Keys**: All three keys must be set
2. **Check ICP Config**: Your ultra-conservative config may limit leads
3. **Check Logs**: Look for API errors or rate limits

### Validators Not Connecting:

1. **Check IP**: Ensure IP is published correctly
2. **Check Firewall**: Port 18091 must be open
3. **Check Network**: Ensure stable internet connection

---

## Your Current Configuration

Based on your setup, you're running with:
- **Ultra-conservative ICP** (threshold 0.95)
- **Strict caps** (0.10 USD, 1 domain/crawl/enrich per run)
- **Hard rejection gate** (prevents bad submissions)
- **Explicit emails only** (no generation/inference)

**Expected Behavior**:
- Very low submission volume (1-5 leads/day)
- Extremely high quality (explicit emails only)
- Maximum validator trust

---

## Quick Reference Commands

**Publish IP**:
```bash
python scripts/post_ip.py --netuid 71 --subtensor_network finney --wallet_name miner --wallet_hotkey default --external_ip YOUR_IP --external_port 18091
```

**Start Miner**:
```bash
python neurons/miner.py --wallet_name miner --wallet_hotkey default --netuid 71 --subtensor_network finney
```

**Check API Keys**:
```bash
python3 -c "from dotenv import load_dotenv; import os; load_dotenv(); print('FIRECRAWL:', 'SET' if os.getenv('FIRECRAWL_API_KEY') else 'NOT SET'); print('OPENROUTER:', 'SET' if os.getenv('OPENROUTER_KEY') else 'NOT SET'); print('SCRAPINGDOG:', 'SET' if os.getenv('SCRAPINGDOG_API_KEY') else 'NOT SET')"
```

---

## Need Help?

- Check the main README.md for detailed documentation
- Review logs for specific error messages
- Ensure all prerequisites are met

Good luck with your miner! 🚀

