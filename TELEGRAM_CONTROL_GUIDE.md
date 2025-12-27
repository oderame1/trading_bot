# 🤖 Trading Bot - Telegram Remote Control Guide

## ✅ Bot is Running Successfully!

**Status:** Active and monitoring Telegram commands  
**Duration:** 72 hours (until 2025-12-26 11:18:22)  
**Trading:** Auto-trading SPY every 5 minutes during market hours

---

## 📱 Telegram Commands

Send these commands to your Telegram bot to remotely monitor and control:

### 📊 Monitoring Commands
- `/status` - View bot status, uptime, and trade count
- `/predict` - Check real-time AI price prediction
- `/account` - View account balance and buying power
- `/positions` - View all open positions with P&L

### ⚙️ Control Commands
- `/pause` - Pause automatic trading (bot keeps running)
- `/resume` - Resume automatic trading
- `/stop` - Stop the bot completely

### ℹ️ Help
- `/help` - Show all available commands

---

## 🔔 Automatic Notifications

You'll receive Telegram messages for:
- ✅ Every trade execution (buy/sell)
- 💰 Account balance after each trade
- 📊 Daily performance summary (after market close)
- ❌ Any errors or issues

---

## 💻 Server Management

### Check if bot is running:
```bash
ps aux | grep trade_bot_with_commands | grep -v grep
```

### View live logs:
```bash
tail -f '/Users/pro/Desktop/work space/trading_bot.log'
```

### Stop the bot:
```bash
pkill -f trade_bot
```

### Restart the bot:
```bash
cd '/Users/pro/Desktop/work space'
./start_bot_persistent.sh
```

---

## 📈 Current Configuration

- **Symbol:** SPY
- **Quantity:** 1 share per trade
- **Strategy:** AI-Driven (LSTM) - Buy if Predict UP, Sell if Predict DOWN
- **Frequency:** Every 5 minutes during market hours
- **Market Hours:** 9:30 AM - 4:00 PM EST, weekdays only
- **Sleep Protection:** Yes (using caffeinate)
- **Background Mode:** Yes (using nohup)

---

## 🎯 Example Usage

1. **Check bot status:**  
   Send `/status` to Telegram → Get uptime and trade count

2. **View account balance:**  
   Send `/account` to Telegram → Get cash, equity, buying power

3. **Pause trading temporarily:**  
   Send `/pause` to Telegram → Bot stops trading but keeps running

4. **Resume trading:**  
   Send `/resume` to Telegram → Bot resumes automatic trading

5. **View positions:**  
   Send `/positions` to Telegram → See all open positions with P&L

---

## 🔒 Security Notes

- Only your Telegram chat ID (`1370091134`) can control the bot
- Commands from other users are ignored
- API keys are for paper trading (not real money)
- Bot runs in background - safe to close laptop

---

## ⏰ Auto-Stop Feature

The bot will automatically stop after 72 hours (Dec 26, 2025 at 00:49:35).

To extend the runtime, just restart it using:
```bash
./start_bot_persistent.sh
```

---

## 📞 Need Help?

If the bot stops responding:
1. Check if it's still running: `ps aux | grep trade_bot`
2. View the logs: `tail -50 '/Users/pro/Desktop/work space/trading_bot.log'`
3. Restart if needed: `./start_bot_persistent.sh`

---

**🎉 You're all set! The bot is now fully operational and you can monitor it remotely from anywhere via Telegram!**
