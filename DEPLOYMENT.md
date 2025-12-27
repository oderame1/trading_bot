# 🚀 Deployment Guide

This guide covers deploying the trading bot to production.

## Prerequisites

- Python 3.11+
- Docker (optional, for containerized deployment)
- systemd (for Linux service management)
- API keys configured in `.env` file

## Quick Start

### 1. Local Deployment

```bash
# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your API keys

# Run the bot
python3 trade_bot_with_commands.py
```

### 2. Docker Deployment

```bash
# Build the image
docker build -t trading-bot .

# Run the container
docker-compose up -d

# Check logs
docker-compose logs -f

# Check health
docker-compose exec trading-bot python3 health_check.py
```

### 3. Systemd Service (Linux)

```bash
# Edit the service file
sudo nano /etc/systemd/system/trading-bot.service
# Update paths in trading-bot.service

# Enable and start
sudo systemctl enable trading-bot
sudo systemctl start trading-bot

# Check status
sudo systemctl status trading-bot

# View logs
sudo journalctl -u trading-bot -f
```

## Health Checks

### Manual Health Check

```bash
python3 health_check.py
```

### Metrics (Prometheus format)

```bash
python3 health_check.py metrics
```

### Docker Health Check

The Dockerfile includes a health check that runs every 30 seconds.

## Monitoring

### Logs

- **Application logs:** `logs/trading_bot.log`
- **Error logs:** `logs/trading_bot_errors.log`
- **Security logs:** `security.log`

### Log Rotation

Logs are automatically rotated at 10MB with 5 backups.

## Troubleshooting

### Bot won't start

1. Check `.env` file exists and has all required keys
2. Check Python version: `python3 --version` (should be 3.11+)
3. Check dependencies: `pip list | grep -E "alpaca|pandas|tensorflow"`

### Bot stops unexpectedly

1. Check logs: `tail -f logs/trading_bot_errors.log`
2. Check system resources: `htop` or `top`
3. Check API connectivity: `python3 health_check.py`

### Health check fails

1. Verify bot is running: `ps aux | grep trade_bot`
2. Check API keys are valid
3. Check network connectivity

## Production Checklist

- [ ] All API keys configured in `.env`
- [ ] Logs directory created and writable
- [ ] Health check endpoint accessible
- [ ] Monitoring configured
- [ ] Backup strategy in place
- [ ] Process manager configured (systemd/Docker)
- [ ] Log rotation working
- [ ] Security logging enabled

## Security Notes

- Never commit `.env` file
- Use strong API keys
- Regularly rotate API keys
- Monitor `security.log` for suspicious activity
- Use firewall rules to restrict access



