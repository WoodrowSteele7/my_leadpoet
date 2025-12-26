module.exports = {
  apps: [{
    name: 'leadpoet-miner',
    script: 'start_miner.sh',
    interpreter: '/bin/bash',
    cwd: '/root/leadpoet',
    instances: 1,
    autorestart: true,
    watch: false,
    max_memory_restart: '2G',
    env: {
      NODE_ENV: 'production'
    },
    error_file: './logs/pm2-error.log',
    out_file: './logs/pm2-out.log',
    log_file: './logs/pm2-combined.log',
    time: true,
    merge_logs: true,
    kill_timeout: 10000,
    wait_ready: false,
    listen_timeout: 10000
  }]
};
