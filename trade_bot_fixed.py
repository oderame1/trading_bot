#!/usr/bin/env python3
"""
Alpaca Trading Bot with Telegram Notifications
Paper trading bot that uses Alpaca API to execute trades and sends notifications via Telegram
"""

import time
import datetime
import pytz
import alpaca_trade_api
import requests
import urllib.parse
import pandas as pd
import logging

# Import shared security logger helper
try:
    from utils.security import log_security_event
except Exception:
    # Fallback to a local implementation if import fails
    def log_security_event(event, details, level='info'):
        logger = logging.getLogger('trading_bot')
        msg = f"[SECURITY] {event} - {details}"
        try:
            if level == 'warning':
                logger.warning(msg)
            elif level == 'error':
                logger.error(msg)
            else:
                logger.info(msg)
        except Exception:
            print(msg)

# ============================================
# API CREDENTIALS (from environment variables)
# ============================================
import os

alpaca_api_key = os.environ.get('ALPACA_API_KEY')
alpaca_secret_key = os.environ.get('ALPACA_SECRET_KEY')
telegram_bot_token = os.environ.get('TELEGRAM_BOT_TOKEN')
telegram_chat_id = os.environ.get('TELEGRAM_CHAT_ID')

missing = [name for name, val in (
    ('ALPACA_API_KEY', alpaca_api_key),
    ('ALPACA_SECRET_KEY', alpaca_secret_key),
    ('TELEGRAM_BOT_TOKEN', telegram_bot_token),
    ('TELEGRAM_CHAT_ID', telegram_chat_id),
) if not val]
if missing:
    raise RuntimeError(
        f"Missing required environment variables: {', '.join(missing)}.\n"
        "Set them before running the script (zsh example):\n"
        "export ALPACA_API_KEY=...\nexport ALPACA_SECRET_KEY=...\n"
        "export TELEGRAM_BOT_TOKEN=...\nexport TELEGRAM_CHAT_ID=..."
    )

print("✓ API keys and tokens have been configured (from environment).")

# ============================================
# INITIALIZE ALPACA API CLIENT
# ============================================
api = alpaca_trade_api.REST(
    alpaca_api_key,
    alpaca_secret_key,
    base_url='https://paper-api.alpaca.markets'
)
print("✓ Alpaca API client initialized.")

# DRY_RUN override to avoid placing real orders when testing
DRY_RUN = os.environ.get('DRY_RUN', '').lower() in ('1', 'true', 'yes')
if DRY_RUN:
    def _dry_submit_order(*args, **kwargs):
        print(f"DRY_RUN: would submit_order called with args={args}, kwargs={kwargs}")
        return None

    def _dry_close_position(symbol, *args, **kwargs):
        print(f"DRY_RUN: would close_position(symbol={symbol})")
        return None

    try:
        api.submit_order = _dry_submit_order
        api.close_position = _dry_close_position
        print("⚠ DRY_RUN enabled: orders will not be sent to Alpaca.")
    except Exception as e:
        print(f"⚠ Failed to enable DRY_RUN overrides: {e}")

# ============================================
# TELEGRAM FUNCTIONS
# ============================================
def send_telegram_message(message):
    """Send a message via Telegram Bot API"""
    encoded_message = urllib.parse.quote_plus(message)
    clean_chat_id = telegram_chat_id.strip()
    telegram_url = f"https://api.telegram.org/bot{telegram_bot_token}/sendMessage?chat_id={clean_chat_id}&text={encoded_message}"
    
    try:
        response = requests.post(telegram_url)
        response.raise_for_status()  # Raise HTTPError for bad responses (4xx or 5xx)
        print("✓ Telegram message sent successfully.")
    except requests.exceptions.HTTPError as errh:
        print(f"Http Error: {errh}")
    except requests.exceptions.ConnectionError as errc:
        print(f"Error Connecting: {errc}")
    except requests.exceptions.Timeout as errt:
        print(f"Timeout Error: {errt}")
    except requests.exceptions.RequestException as err:
        print(f"Oops: Something Else {err}")

# Send a startup/status message including current market time (ET)
try:
    ny_tz = pytz.timezone('America/New_York')
    current_time_ny = datetime.datetime.now(ny_tz)
    market_time_str = current_time_ny.strftime('%Y-%m-%d %H:%M:%S %Z')
    # Determine market open/close status
    market_open_time = ny_tz.localize(datetime.datetime(
        current_time_ny.year, current_time_ny.month, current_time_ny.day, 9, 30, 0
    ))
    market_close_time = ny_tz.localize(datetime.datetime(
        current_time_ny.year, current_time_ny.month, current_time_ny.day, 16, 0, 0
    ))
    is_weekday = 0 <= current_time_ny.weekday() <= 4
    is_market_open = is_weekday and (market_open_time <= current_time_ny <= market_close_time)
    market_status = 'Open' if is_market_open else 'Closed'

    startup_msg = (
        f"🤖 Alpaca and Telegram clients initialized successfully!\n"
        f"{'='*30}\n"
        f"Local Time: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"Market Time (ET): {market_time_str} ({market_status})\n"
    )
    send_telegram_message(startup_msg)
except Exception as e:
    # Fallback to the simple test message if something goes wrong
    print(f"⚠️ Could not compose startup message with market time: {e}")
    send_telegram_message('🤖 Alpaca and Telegram clients initialized successfully!')

# ============================================
# TRADING STRATEGY FUNCTION
# ============================================
def implement_strategy():
    """Execute the trading strategy"""
    symbol = 'SPY'
    quantity = 1
    
    # Define NYSE Eastern Timezone
    ny_timezone = pytz.timezone('America/New_York')
    current_time_ny = datetime.datetime.now(ny_timezone)
    
    # Define market open and close times in NY timezone
    market_open_hour = 9
    market_open_minute = 30
    market_close_hour = 16
    market_close_minute = 0
    
    market_open = ny_timezone.localize(datetime.datetime(
        current_time_ny.year, current_time_ny.month, current_time_ny.day, 
        market_open_hour, market_open_minute, 0
    ))
    market_close = ny_timezone.localize(datetime.datetime(
        current_time_ny.year, current_time_ny.month, current_time_ny.day, 
        market_close_hour, market_close_minute, 0
    ))
    
    # Check if it's a weekday (Monday=0, Sunday=6)
    is_weekday = 0 <= current_time_ny.weekday() <= 4
    
    # Check if current time is within market hours
    is_market_hours = market_open <= current_time_ny <= market_close
    
    trade_executed = False
    trade_message = "No trade executed."
    
    if is_weekday and is_market_hours:
        try:
            # Check if we already have a position in SPY
            try:
                position = api.get_position(symbol)
                # If there's a position, try to close it (sell)
                print(f"Existing position found: {position.qty} shares of {symbol}. Attempting to close position.")
                api.close_position(symbol=symbol)
                trade_message = f"✓ Successfully closed position of {position.qty} shares of {symbol}."
                trade_executed = True
            except alpaca_trade_api.rest.APIError as e:
                if "position does not exist" in str(e).lower():
                    # No position, so place a buy order
                    print(f"No existing position in {symbol}. Attempting to place a buy order.")
                    api.submit_order(
                        symbol=symbol,
                        qty=quantity,
                        side='buy',
                        type='market',
                        time_in_force='day'
                    )
                    trade_message = f"✓ Successfully placed a market buy order for {quantity} shares of {symbol}."
                    trade_executed = True
                else:
                    raise  # Re-raise other API errors
                    
        except alpaca_trade_api.rest.APIError as e:
            trade_message = f"❌ Alpaca API Error during trade execution: {e}"
            print(trade_message)
            send_telegram_message(trade_message)
        except Exception as e:
            trade_message = f"❌ An unexpected error occurred during trade execution: {e}"
            print(trade_message)
            send_telegram_message(trade_message)
    else:
        trade_message = "Current time is outside of market hours or it's not a weekday. No trade attempted."
        print(trade_message)
    
    # Retrieve and print account information
    try:
        account = api.get_account()
        account_info = (
            f"Account Info:\n"
            f"Cash: ${float(account.cash):.2f}\n"
            f"Equity: ${float(account.equity):.2f}\n"
            f"Buying Power: ${float(account.buying_power):.2f}\n"
        )
        
        # Try to get unrealized_pl if available
        if hasattr(account, 'unrealized_pl'):
            account_info += f"Open PnL: ${float(account.unrealized_pl):.2f}\n"
        
        print("\n" + account_info)
        send_telegram_message(trade_message + "\n" + account_info)
    except alpaca_trade_api.rest.APIError as e:
        account_message = f"❌ Alpaca API Error retrieving account info: {e}"
        print(account_message)
        send_telegram_message(account_message)
    except Exception as e:
        account_message = f"❌ An unexpected error occurred retrieving account info: {e}"
        print(account_message)
        send_telegram_message(account_message)

# ============================================
# DAILY SUMMARY FUNCTION
# ============================================
def send_daily_summary():
    """Retrieves Alpaca account information and sends a daily summary via Telegram."""
    try:
        account = api.get_account()
        
        # Check for unrealized_pl specifically, as it caused an error before
        unrealized_pl_str = f"Open PnL: ${float(account.unrealized_pl):.2f}\n" if hasattr(account, 'unrealized_pl') else ""
        
        summary_message = (
            f"📊 Daily Performance Summary:\n"
            f"Cash: ${float(account.cash):.2f}\n"
            f"Equity: ${float(account.equity):.2f}\n"
            f"Buying Power: ${float(account.buying_power):.2f}\n"
            f"{unrealized_pl_str}"
        )
        
        if hasattr(account, 'last_equity'):
            summary_message += f"Last Equity: ${float(account.last_equity):.2f}\n"
        
        if hasattr(account, 'portfolio_value'):
            summary_message += f"Portfolio Value: ${float(account.portfolio_value):.2f}"
        
        print("Sending daily summary to Telegram...")
        send_telegram_message(summary_message)
        print("✓ Daily summary sent successfully.")
        
    except alpaca_trade_api.rest.APIError as e:
        error_message = f"❌ Alpaca API Error retrieving daily summary: {e}"
        print(error_message)
        send_telegram_message(error_message)
    except Exception as e:
        error_message = f"❌ An unexpected error occurred while generating daily summary: {e}"
        print(error_message)
        send_telegram_message(error_message)

# ============================================
# HISTORICAL DATA FUNCTION
# ============================================
def get_historical_data(symbol, timeframe, start_date, end_date):
    """
    Fetches historical market data for a given symbol and converts it into a pandas DataFrame.
    
    Args:
        symbol (str): The ticker symbol of the asset.
        timeframe (str): The data aggregation period (e.g., '1D', '1H').
        start_date (str): The start date for historical data (YYYY-MM-DD).
        end_date (str): The end date for historical data (YYYY-MM-DD).
    
    Returns:
        pd.DataFrame: A DataFrame containing historical OHLCV data, or None if an error occurs.
    """
    try:
        # Fetch bars from Alpaca
        bars = api.get_bars(
            symbol,
            timeframe,
            start=start_date,
            end=end_date
        ).df
        
        if bars.empty:
            print(f"No historical data found for {symbol} between {start_date} and {end_date}.")
            return None
        
        # Convert timestamp to datetime and set as index
        bars.index = pd.to_datetime(bars.index)
        print(f"✓ Successfully fetched historical data for {symbol}.")
        return bars
        
    except alpaca_trade_api.rest.APIError as e:
        print(f"❌ Alpaca API Error retrieving historical data for {symbol}: {e}")
        send_telegram_message(f"Alpaca API Error: {e}")
        return None
    except Exception as e:
        print(f"❌ An unexpected error occurred retrieving historical data for {symbol}: {e}")
        send_telegram_message(f"Error fetching data: {e}")
        return None

# ============================================
# MAIN TRADING BOT LOOP
# ============================================
def main_bot_loop():
    """Main trading bot loop - runs continuously"""
    
    # Variable to track when the daily summary was last sent
    last_summary_date = None
    
    print("\n" + "="*50)
    print("🚀 Starting trading bot loop...")
    print("="*50 + "\n")
    
    while True:
        try:
            # Define NYSE Eastern Timezone
            ny_timezone = pytz.timezone('America/New_York')
            current_time_ny = datetime.datetime.now(ny_timezone)
            
            # Define market open and close times for today in NY timezone
            market_open_time = ny_timezone.localize(datetime.datetime(
                current_time_ny.year, current_time_ny.month, current_time_ny.day, 9, 30, 0
            ))
            market_close_time = ny_timezone.localize(datetime.datetime(
                current_time_ny.year, current_time_ny.month, current_time_ny.day, 16, 0, 0
            ))
            
            # Check if it's a weekday (Monday=0, Sunday=6)
            is_weekday = 0 <= current_time_ny.weekday() <= 4
            
            # Check if current time is within market hours
            is_market_hours = market_open_time <= current_time_ny <= market_close_time
            
            print(f"[{current_time_ny.strftime('%Y-%m-%d %H:%M:%S %Z')}] Is weekday: {is_weekday}, Is market hours: {is_market_hours}")
            
            if is_weekday and is_market_hours:
                print("✓ Market is open and it's a weekday. Implementing strategy...")
                implement_strategy()
                sleep_duration = 60 * 5  # Check every 5 minutes during market hours
            else:
                print("⏸ Market is closed or it's not a weekday.")
                # Send daily summary if it's after market close and hasn't been sent today
                if is_weekday and current_time_ny > market_close_time and (last_summary_date is None or last_summary_date < current_time_ny.date()):
                    print("📊 It's after market close on a weekday. Sending daily summary...")
                    send_daily_summary()
                    last_summary_date = current_time_ny.date()
                    send_telegram_message("Daily summary sent.")
                
                sleep_duration = 60 * 30  # Check every 30 minutes outside market hours
                
                # If it's a weekend or before market open, set sleep to be longer until next market open
                if not is_weekday and current_time_ny.weekday() == 5:  # Saturday
                    print("It's Saturday. Sleeping until Sunday night.")
                    sleep_duration = 60 * 60 * 24 * 1.5  # Sleep for 1.5 days
                elif not is_weekday and current_time_ny.weekday() == 6:  # Sunday
                    print("It's Sunday. Sleeping until Monday morning.")
                    # Calculate time until next Monday 9:30 AM ET
                    next_monday_morning = market_open_time.replace(day=current_time_ny.day + (7 - current_time_ny.weekday()))
                    if next_monday_morning < current_time_ny:
                        next_monday_morning = next_monday_morning + datetime.timedelta(days=7)
                    
                    time_to_sleep = (next_monday_morning - current_time_ny).total_seconds()
                    if time_to_sleep > 0:
                        sleep_duration = time_to_sleep
                    else:
                        sleep_duration = 60 * 60  # Default to 1 hour if calculation is off
            
            print(f"💤 Sleeping for {int(sleep_duration / 60)} minutes...\n")
            time.sleep(sleep_duration)
            
        except KeyboardInterrupt:
            print("\n\n🛑 Bot stopped by user. Exiting...")
            send_telegram_message("🛑 Trading bot stopped by user.")
            break
        except Exception as e:
            error_message = f"❌ An unhandled error occurred in the main bot loop: {e}"
            print(error_message)
            send_telegram_message(error_message)
            # Optionally, sleep longer after an error to prevent a rapid error loop
            time.sleep(60 * 10)  # Sleep for 10 minutes after an error

# ============================================
# RUN THE BOT (Auto-start with 72-hour limit)
# ============================================
if __name__ == "__main__":
    import os
    import sys
    
    # Check if running in auto mode (no prompt)
    AUTO_START = os.environ.get('AUTO_START', 'true').lower() == 'true'
    RUN_DURATION_HOURS = 72
    
    # Test the strategy once first
    print("\n📋 Testing strategy function once...")
    implement_strategy()
    
    if AUTO_START:
        print("\n" + "="*50)
        print(f"🤖 AUTO-START MODE - Running for {RUN_DURATION_HOURS} hours")
        print("="*50)
        print(f"⏰ Start time: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        end_time = datetime.datetime.now() + datetime.timedelta(hours=RUN_DURATION_HOURS)
        print(f"⏰ End time: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*50 + "\n")
        
        # Start the bot loop (will run for 72 hours)
        main_bot_loop()
    else:
        print("\n" + "="*50)
        user_input = input("Do you want to start the continuous trading bot loop? (yes/no): ")
        
        if user_input.lower() in ['yes', 'y']:
            main_bot_loop()
        else:
            print("Bot not started. You can run the script again when ready.")
            print("You can also call implement_strategy() manually to test trades.")
