#!/bin/bash

# Persistent Trading Bot Launcher
# This script runs the trading bot in the background with:
# - nohup: keeps running even if terminal closes
# - caffeinate: prevents Mac from sleeping
# - Auto-start mode enabled
# - Logging to file

echo "🚀 Starting Alpaca Trading Bot in persistent mode..."
echo "📝 Log file: trading_bot.log"
echo "⏰ The bot will run INDEFINITELY"
echo ""

# Navigate to the script directory
cd "/Users/pro/Desktop/work space"

# Kill any existing bot processes
pkill -f "trade_bot" 2>/dev/null
sleep 1

# Start the bot with:
# - caffeinate -i: prevent system sleep  
# - nohup: keep running after terminal closes
# - python3 -u: unbuffered output (logs appear immediately)
# - Redirect output to log file
# - Run in background with &

caffeinate -i nohup python3 -u trade_bot_with_commands.py > trading_bot.log 2>&1 &

# Get the process ID
BOT_PID=$!

echo "✓ Trading bot started successfully!"
echo "📊 Process ID: $BOT_PID"
echo "📝 Log file: /Users/pro/Desktop/work space/trading_bot.log"
echo ""
echo "To view live logs:"
echo "  tail -f '/Users/pro/Desktop/work space/trading_bot.log'"
echo ""
echo "To stop the bot:"
echo "  pkill -f trade_bot"
echo ""
echo "⏰ Bot will run indefinitely until stopped"
echo "✓ You can now close this terminal and your laptop safely!"

