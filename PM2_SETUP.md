# Running Leadpoet Miner with PM2

This guide explains how to run the Leadpoet miner using PM2 process manager.

## Prerequisites

- PM2 installed (`npm install -g pm2`)
- Python virtual environment activated (handled by `start_miner.sh`)
- Wallet configured with `toffee` wallet name and `toffee_hotkey` hotkey

## Quick Start

### 1. Start the miner with PM2

```bash
cd /root/leadpoet
pm2 start ecosystem.config.js
```

### 2. Check miner status

```bash
pm2 status
```

### 3. View logs

```bash
# Real-time logs
pm2 logs leadpoet-miner

# Last 100 lines
pm2 logs leadpoet-miner --lines 100

# Error logs only
pm2 logs leadpoet-miner --err
```

### 4. Stop the miner

```bash
pm2 stop leadpoet-miner
```

### 5. Restart the miner

```bash
pm2 restart leadpoet-miner
```

### 6. Delete from PM2

```bash
pm2 delete leadpoet-miner
```

## PM2 Commands Reference

### Basic Commands

```bash
# Start miner
pm2 start ecosystem.config.js

# Stop miner
pm2 stop leadpoet-miner

# Restart miner
pm2 restart leadpoet-miner

# Delete miner from PM2
pm2 delete leadpoet-miner

# Show status
pm2 status

# Show detailed info
pm2 show leadpoet-miner
```

### Log Management

```bash
# View logs in real-time
pm2 logs leadpoet-miner

# View last N lines
pm2 logs leadpoet-miner --lines 200

# Clear logs
pm2 flush

# View error logs only
pm2 logs leadpoet-miner --err

# View output logs only
pm2 logs leadpoet-miner --out
```

### Monitoring

```bash
# Real-time monitoring dashboard
pm2 monit

# Show process info
pm2 info leadpoet-miner

# Show process list
pm2 list
```

### Auto-start on System Reboot

```bash
# Save current PM2 process list
pm2 save

# Generate startup script
pm2 startup

# Follow the instructions shown (usually involves running a sudo command)
```

## Configuration

The `ecosystem.config.js` file contains the PM2 configuration:

- **name**: `leadpoet-miner` - Process name in PM2
- **script**: `start_miner.sh` - Startup script that activates venv and runs miner
- **cwd**: `/root/leadpoet` - Working directory
- **autorestart**: `true` - Automatically restart on crash
- **max_memory_restart**: `2G` - Restart if memory exceeds 2GB
- **logs**: Stored in `./logs/` directory

## Customizing Wallet/Network

To change wallet name, hotkey, or network settings, edit `start_miner.sh`:

```bash
nano start_miner.sh
```

Update the arguments:
- `--wallet_name`: Your wallet name
- `--wallet_hotkey`: Your hotkey name
- `--netuid`: Subnet ID (default: 71)
- `--subtensor_network`: Network (finney for mainnet, local for testnet)

After editing, restart PM2:
```bash
pm2 restart leadpoet-miner
```

## Troubleshooting

### Miner not starting

1. Check if Python venv exists:
   ```bash
   ls -la /root/leadpoet/venv/bin/python
   ```

2. Check PM2 logs:
   ```bash
   pm2 logs leadpoet-miner --err
   ```

3. Test script manually:
   ```bash
   cd /root/leadpoet
   bash start_miner.sh
   ```

### Miner keeps restarting

1. Check memory usage:
   ```bash
   pm2 monit
   ```

2. Check error logs for Python errors:
   ```bash
   pm2 logs leadpoet-miner --err --lines 50
   ```

3. Increase memory limit in `ecosystem.config.js` if needed

### Viewing miner output

The miner outputs to:
- `./logs/pm2-out.log` - Standard output
- `./logs/pm2-error.log` - Error output
- `./logs/pm2-combined.log` - Combined logs

Or use `pm2 logs leadpoet-miner` for real-time viewing.

## Alternative: Direct PM2 Command

If you prefer not to use the ecosystem file:

```bash
cd /root/leadpoet
pm2 start start_miner.sh --name leadpoet-miner --interpreter bash --cwd /root/leadpoet
```

