#!/usr/bin/env python3
"""
Alpaca Trading Bot with Interactive Telegram Commands & Advanced LSTM Model Integration
Paper trading bot with full remote monitoring, control via Telegram, and AI predictions
"""

import time
import datetime
import pytz
import os

# Set Matplotlib backend to Agg before anything else imports it
import matplotlib
matplotlib.use('Agg')

import alpaca_trade_api
import requests
import urllib.parse
import pandas as pd
import numpy as np
import threading
import json
import os
import re
import tensorflow as tf
from tensorflow import keras
import importlib
import sys
import logging
from logging.handlers import RotatingFileHandler

# Import the new agent
try:
    import strategy_agent
except ImportError:
    strategy_agent = None
    print("⚠ strategy_agent.py not found")

try:
    import utils.charting
except ImportError:
    print("⚠ utils.charting not found")

# Import new modular components
try:
    from config import config
    from trade_journal import journal as trade_journal, log_trade, log_event
    from bot.shutdown import setup_shutdown_handler
    from bot.heartbeat import create_heartbeat, HealthChecker
    MODULES_AVAILABLE = True
except ImportError as e:
    print(f"⚠ Some new modules not available: {e}")
    MODULES_AVAILABLE = False
    trade_journal = None
    config = None

import joblib

# ============================================
# LOGGING CONFIGURATION
# ============================================
def setup_logging():
    """Configure logging with rotation and levels"""
    log_dir = 'logs'
    os.makedirs(log_dir, exist_ok=True)
    
    # Create logger
    logger = logging.getLogger('trading_bot')
    logger.setLevel(logging.DEBUG)
    
    # Remove existing handlers
    logger.handlers = []
    
    # Console handler (INFO and above)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)
    
    # File handler (DEBUG and above, with rotation)
    file_handler = RotatingFileHandler(
        os.path.join(log_dir, 'trading_bot.log'),
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5
    )
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s'
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)
    
    # Error file handler (ERROR and above)
    error_handler = RotatingFileHandler(
        os.path.join(log_dir, 'trading_bot_errors.log'),
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(file_formatter)
    logger.addHandler(error_handler)
    
    return logger

# Initialize logging
logger = setup_logging()

# Initialize encrypted security logging
try:
    from utils.encrypted_logging import setup_encrypted_security_logging, HAS_CRYPTO
    if HAS_CRYPTO:
        encrypted_log_path = setup_encrypted_security_logging('trading_bot')
    else:
        encrypted_log_path = None
except ImportError:
    print("⚠ Encrypted logging module not found")
    encrypted_log_path = None
    HAS_CRYPTO = False

# Use shared security helper (centralized implementation)
def log_security_event(event, details, level='info'):
    """Default security logger that handles fallbacks internally.
    Logs to both regular log and encrypted security log."""
    try:
        from utils.security import log_security_event as remote_log
        return remote_log(event, details, level)
    except Exception:
        msg = f"[SECURITY] {event} - {details}"
        try:
            temp_logger = logging.getLogger('trading_bot')
            if level == 'warning':
                temp_logger.warning(msg)
            elif level == 'error':
                temp_logger.error(msg)
            else:
                temp_logger.info(msg)
        except Exception:
            print(msg)


# ============================================
# API CREDENTIALS (from environment variables)
# ============================================
# Load environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    logger.warning("python-dotenv not installed. Install with: pip install python-dotenv")
    logger.warning("Continuing without .env file support...")

# Get credentials from environment variables
alpaca_api_key = os.getenv('ALPACA_API_KEY')
alpaca_secret_key = os.getenv('ALPACA_SECRET_KEY')
telegram_bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
telegram_chat_id = os.getenv('TELEGRAM_CHAT_ID')

# Validate required credentials - no hardcoded fallbacks for security
# All keys must be set in .env file
if not alpaca_api_key:
    logger.error("ALPACA_API_KEY not set. Please set it in .env file")
    raise ValueError("❌ ALPACA_API_KEY not set. Please set it in .env file")
if not alpaca_secret_key:
    logger.error("ALPACA_SECRET_KEY not set. Please set it in .env file")
    raise ValueError("❌ ALPACA_SECRET_KEY not set. Please set it in .env file")
if not telegram_bot_token:
    logger.error("TELEGRAM_BOT_TOKEN not set. Please set it in .env file")
    raise ValueError("❌ TELEGRAM_BOT_TOKEN not set. Please set it in .env file")
if not telegram_chat_id:
    logger.error("TELEGRAM_CHAT_ID not set. Please set it in .env file")
    raise ValueError("❌ TELEGRAM_CHAT_ID not set. Please set it in .env file")

# Validate required credentials
if not all([alpaca_api_key, alpaca_secret_key, telegram_bot_token, telegram_chat_id]):
    logger.error("Missing required API credentials")
    raise ValueError("❌ Missing required API credentials. Please set environment variables or check configuration.")

logger.info("API keys and tokens have been configured")

def mask_sensitive_data(text):
    """Mask sensitive tokens in error messages and logs to prevent credential leakage."""
    if not text:
        return text
    text = str(text)
    # Mask all sensitive tokens
    sensitive_tokens = [
        (telegram_bot_token, "[BOT_TOKEN]"),
        (telegram_chat_id, "[CHAT_ID]"),
        (alpaca_api_key, "[ALPACA_KEY]"),
        (alpaca_secret_key, "[ALPACA_SECRET]"),
    ]
    for token, mask in sensitive_tokens:
        if token and token in text:
            text = text.replace(token, mask)
    return text

# ============================================
# GLOBAL STATE VARIABLES
# ============================================
bot_running = True
bot_paused = False
last_trade_time = None
trade_count = 0
bot_start_time = datetime.datetime.now()

# Daily loss tracking for kill-switch
daily_start_equity = None
daily_start_date = None

def start_main_loop():
    """Set flags and (re)start the main trading loop in a background thread.

    This is the centralized starter used by /start and initial auto-start logic.
    If the main loop thread is already running, this is a no-op.
    """
    global bot_running, bot_paused, main_loop_thread

    # If a thread already exists and is alive AND bot_running is True, don't start another
    try:
        if main_loop_thread is not None and main_loop_thread.is_alive() and bot_running:
            print("▶️ Main loop already running.")
            return
    except Exception:
        # In case thread object is invalid, continue and recreate
        pass

    # Wait for old thread to finish if it exists
    if main_loop_thread is not None:
        try:
            main_loop_thread.join(timeout=2.0)  # Wait up to 2 seconds for old thread to stop
        except Exception:
            pass
        main_loop_thread = None

    bot_running = True
    bot_paused = False

    # Spawn the thread that runs the main loop
    main_loop_thread = threading.Thread(target=main_bot_loop, daemon=False)
    main_loop_thread.start()
    print("▶️ Main trading loop started in background thread.")



# Model global variables
model = None
model_metadata = None
model_scaler = None
model_f1_score = 0.0
model_threshold = 0.5
MODEL_PATH = 'models/lstm_spy_model.keras'
METADATA_PATH = 'models/model_metadata.json'
SCALER_PATH = 'models/feature_scaler.pkl'

pending_strategy_logic = None
active_strategy_text = None
pending_trade_signal = None  # To store the trade details waiting for confirmation
custom_strategy_active = False
# Thread handle for the main loop so we can restart it
main_loop_thread = None

# ============================================
# DYNAMIC STRATEGY FUNCTIONS
# ============================================
def reload_custom_strategy():
    """Reload the dynamic strategy module"""
    try:
        if 'strategies.dynamic_strategy' in sys.modules:
            importlib.reload(sys.modules['strategies.dynamic_strategy'])
        else:
            import strategies.dynamic_strategy
        return True
    except Exception as e:
        print(f"Error reloading strategy: {e}")
        return False

def execute_custom_strategy(symbol='SPY'):
    """Execute the user-defined AI strategy"""
    try:
        # Prepare Data (reuse existing function for DF)
        # We need the full DF, not just the input array
        # Reuse prepare_latest_data logic but get the DF
        end_date = datetime.date.today() - datetime.timedelta(days=1)
        start_date = end_date - datetime.timedelta(days=400)
        
        bars = api.get_bars(symbol, '1D', start=start_date.strftime('%Y-%m-%d'), end=end_date.strftime('%Y-%m-%d'), feed='iex').df
        if bars.empty: return "HOLD"
        
        # Feature Engineering (Quick version - or refactor to helper)
        bars.index = pd.to_datetime(bars.index)
        df = bars.copy()
        
        # Calculate indicators needed by strategy agent
        df['SMA_10'] = df['close'].rolling(10).mean()
        df['SMA_50'] = df['close'].rolling(50).mean()
        df['SMA_200'] = df['close'].rolling(200).mean()
        
        # RSI
        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)
        avg_gain = gain.rolling(window=14).mean()
        avg_loss = loss.rolling(window=14).mean()
        rs = avg_gain / avg_loss
        df['RSI'] = 100 - (100 / (1 + rs))
        
        # MACD
        exp12 = df['close'].ewm(span=12, adjust=False).mean()
        exp26 = df['close'].ewm(span=26, adjust=False).mean()
        df['MACD'] = exp12 - exp26
        df['Signal_Line'] = df['MACD'].ewm(span=9, adjust=False).mean()

        # BB
        df['BB_TP'] = (df['high'] + df['low'] + df['close']) / 3
        df['BB_std'] = df['BB_TP'].rolling(20).std()
        df['BB_MA'] = df['BB_TP'].rolling(20).mean()
        df['BB_Upper'] = df['BB_MA'] + 2 * df['BB_std']
        df['BB_Lower'] = df['BB_MA'] - 2 * df['BB_std']

        # ATR
        df['High-Low'] = df['high'] - df['low']
        df['High-PrevClose'] = abs(df['high'] - df['close'].shift(1))
        df['Low-PrevClose'] = abs(df['low'] - df['close'].shift(1))
        df['TR'] = df[['High-Low', 'High-PrevClose', 'Low-PrevClose']].max(axis=1)
        df['ATR'] = df['TR'].rolling(14).mean()
        
        # Position qty
        try:
            pos = api.get_position(symbol)
            qty = int(pos.qty)
        except Exception:
            qty = 0
            
        # Execute Code
        from strategies import dynamic_strategy
        signal = dynamic_strategy.execute_strategy(df, qty)
        return signal
        
    except Exception as e:
        print(f"Custom Strategy Runtime Error: {e}")
        return "HOLD"

# ============================================
# RATE LIMITING AND INPUT VALIDATION
# ============================================
# Rate limiting for Telegram commands
command_rate_limits = {}  # {user_id: [timestamps]}
MAX_COMMANDS_PER_MINUTE = 10
MAX_MESSAGE_LENGTH = 1000

# Security: Large trade confirmation threshold
MAX_AUTO_TRADE_VALUE = 5000  # Trades above this $ value require manual confirmation
MAX_POSITION_PERCENT = 0.25  # Max 25% of portfolio in single trade

# Security: Query sandboxing - only allow these operations in pandas queries
ALLOWED_QUERY_OPERATORS = {'>', '<', '>=', '<=', '==', '!=', '&', '|', '(', ')', 'and', 'or', 'not'}
ALLOWED_QUERY_COLUMNS = {
    'close', 'open', 'high', 'low', 'volume',
    'SMA_10', 'SMA_50', 'SMA_200', 'SMA50', 'SMA200',
    'RSI', 'MACD', 'Signal_Line', 'ATR',
    'BB_Upper', 'BB_Lower', 'BB_MA'
}

def check_rate_limit(user_id):
    """Check if user has exceeded rate limit"""
    now = time.time()
    if user_id not in command_rate_limits:
        command_rate_limits[user_id] = []
    
    # Remove commands older than 1 minute
    command_rate_limits[user_id] = [ts for ts in command_rate_limits[user_id] if now - ts < 60]
    
    # Check limit
    if len(command_rate_limits[user_id]) >= MAX_COMMANDS_PER_MINUTE:
        return False
    
    # Add current command
    command_rate_limits[user_id].append(now)
    return True

def sanitize_input(text):
    """Sanitize user input"""
    if not text:
        return None
    
    # Remove control characters except newlines
    text = ''.join(char if char.isprintable() or char == '\n' else ' ' for char in text)
    
    # Limit length
    text = text.strip()[:MAX_MESSAGE_LENGTH]
    
    return text if text else None

def validate_query_safety(query):
    """
    Validate that a pandas query only contains safe operations.
    Returns (is_safe, error_message)
    """
    if not query:
        return False, "Empty query"
    
    # Check for dangerous patterns
    dangerous_patterns = [
        '__', 'import', 'exec', 'eval', 'open(', 'file', 'os.', 'sys.',
        'subprocess', 'shell', 'system', 'popen', 'lambda', 'compile',
        'globals', 'locals', 'getattr', 'setattr', 'delattr', 'builtins'
    ]
    
    query_lower = query.lower()
    for pattern in dangerous_patterns:
        if pattern in query_lower:
            log_security_event("BLOCKED_DANGEROUS_QUERY", f"Pattern '{pattern}' found in query: {query[:100]}", level='warning')
            return False, f"Query contains blocked pattern: {pattern}"
    
    # Extract column names from query and validate against whitelist
    # Simple regex to find potential column references (re is already imported at top)
    tokens = re.findall(r'\b[a-zA-Z_][a-zA-Z0-9_]*\b', query)
    
    # Filter out operators and numbers
    for token in tokens:
        if token.lower() in {'and', 'or', 'not', 'true', 'false'}:
            continue
        if token not in ALLOWED_QUERY_COLUMNS and not token.replace('.', '').isdigit():
            # Could be an unknown column - log but allow with warning
            log_security_event("UNKNOWN_QUERY_COLUMN", f"Unknown column '{token}' in query", level='info')
    
    return True, None

def check_trade_value_limit(symbol, qty, action):
    """
    Check if trade value exceeds auto-trade limit.
    Returns (needs_confirmation, trade_value, message)
    """
    try:
        # Get current price
        latest_trade = api.get_latest_trade(symbol)
        current_price = float(latest_trade.price)
        trade_value = current_price * qty
        
        # Get account equity for percentage check
        account = api.get_account()
        equity = float(account.equity)
        position_percent = trade_value / equity if equity > 0 else 1.0
        
        # Check thresholds
        if trade_value > MAX_AUTO_TRADE_VALUE:
            msg = f"⚠️ Large trade detected: ${trade_value:.2f} ({position_percent:.1%} of portfolio)"
            log_security_event("LARGE_TRADE_FLAGGED", f"{action} {qty} {symbol} @ ${current_price:.2f} = ${trade_value:.2f}")
            return True, trade_value, msg
        
        if position_percent > MAX_POSITION_PERCENT:
            msg = f"⚠️ Large position: {position_percent:.1%} of portfolio (limit: {MAX_POSITION_PERCENT:.0%})"
            log_security_event("LARGE_POSITION_FLAGGED", f"{action} {qty} {symbol} = {position_percent:.1%} of portfolio")
            return True, trade_value, msg
        
        return False, trade_value, None
        
    except Exception as e:
        log_security_event("TRADE_VALUE_CHECK_ERROR", str(e), level='warning')
        return False, 0, None  # Allow trade if we can't check (fail open for paper trading)

# ============================================
# COMMAND HANDLING
# ============================================

def handle_text_message(text):
    """Handle non-command text messages via Agent"""
    global pending_strategy_logic
    
    # Validate and sanitize input (already done in telegram_command_listener, but double-check)
    text = sanitize_input(text)
    if not text:
        send_telegram_message("❌ Invalid message. Please send a valid message (max 1000 characters).")
        return
    
    is_strategy, reply, logic = strategy_agent.analyze_message(text)
    print(f"🔍 DEBUG: handle_text_message - is_strategy={is_strategy}, logic={logic}")
    
    if is_strategy and logic:
        # It's a strategy proposal. Send reply with Activate Button.
        pending_strategy_logic = logic
        print(f"🔍 DEBUG: Strategy detected! Set pending_strategy_logic = '{pending_strategy_logic}'")
        
        btns = {"inline_keyboard": [[
            {"text": "✨ Activate Strategy", "callback_data": "activate_strategy"},
            {"text": "🧪 Test Strategy", "callback_data": "test_strategy"},
            {"text": "🚫 Cancel", "callback_data": "cancel_strategy"}
        ]]}
        send_telegram_buttons(reply, btns)
    else:
        # Just chat
        logger.debug(f"Not a strategy or logic is None/empty. is_strategy={is_strategy}, logic={logic}")
        send_telegram_message(reply)

def handle_confirm_command():
    """Handle confirmation to ACTIVATE the pending strategy"""
    global pending_strategy_logic, active_strategy_text, custom_strategy_active
    
    if not pending_strategy_logic:
        return "❌ No strategy pending. Propose one first."
    
    # Store the Pending Logic as the Active Strategy
    active_strategy_text = pending_strategy_logic 
    custom_strategy_active = True
    pending_strategy_logic = None
    
    return f"✅ Strategy Activated!\n\nRules: {active_strategy_text}\n\nI will ask for confirmation before executing trades."

def handle_reset_command():
    """Reset to default LSTM model"""
    global custom_strategy_active
    custom_strategy_active = False
    return "🔄 Reverted to Default AI (LSTM) Model."

# (In telegram_command_listener loop):
# ...
# if text.startswith('/'):
#    # handle /commands...
#    elif text == '/confirm': response = handle_confirm_command()
#    elif text == '/reset': response = handle_reset_command()
# else:
#    # Handle Plain Text
#    handle_text_message(text)
#    continue # Skip send_telegram_message(response) at end of loop if handled inside
# ...

# (In implement_strategy):
# ...
# if custom_strategy_active:
#    print("⚙️ Executing Custom Strategy...")
#    signal = execute_custom_strategy(symbol)
#    predicted_up = (signal == "BUY")
#    # Override decision logic...
# else:
#    # Existing LSTM Logic...


# ============================================
# INITIALIZE ALPACA API CLIENT
# ============================================
api = alpaca_trade_api.REST(
    alpaca_api_key,
    alpaca_secret_key,
    base_url='https://paper-api.alpaca.markets'
)
print("✓ Alpaca API client initialized.")

# ============================================
# LOAD LSTM MODEL & SCALER
# ============================================
def load_trained_model():
    """Load the trained LSTM model, scaler, and metadata"""
    global model, model_metadata, model_f1_score, model_threshold, model_scaler
    try:
        print(f"Loading model from {MODEL_PATH}...")
        if not os.path.exists(MODEL_PATH):
            print("❌ Model file not found.")
            return False
            
        model = keras.models.load_model(MODEL_PATH)
        print("✓ LSTM Model loaded successfully.")
        
        # Load Metadata
        if os.path.exists(METADATA_PATH):
            with open(METADATA_PATH, 'r') as f:
                model_metadata = json.load(f)
                if 'metrics' in model_metadata:
                    model_f1_score = model_metadata['metrics'].get('f1_score', 0.0)
                model_threshold = model_metadata.get('threshold', 0.5)
            print(f"✓ Metadata loaded (F1: {model_f1_score:.4f}, Thr: {model_threshold}).")
            
        # Load Scaler (Critical for advanced model)
        if os.path.exists(SCALER_PATH):
            model_scaler = joblib.load(SCALER_PATH)
            print("✓ Feature Scaler loaded successfully.")
        else:
            print("⚠ Scaler not found! Prediction might be incorrect.")
            return False
        
        return True
    except Exception as e:
        print(f"❌ Error loading model/scaler: {e}")
        return False

# Load model on startup
model_loaded = load_trained_model()

# ============================================
# PREDICTION FUNCTIONS
# ============================================
def prepare_latest_data(symbol='SPY'):
    """Fetch recent data and prepare it for prediction (Advanced Features)"""
    try:
        # Need 200 days for SMA_200 + 60 days Lookback = 260 days minimum.
        # Fetch 400 days to be safe.
        end_date = datetime.date.today() - datetime.timedelta(days=1)
        start_date = end_date - datetime.timedelta(days=600) 
        
        print(f"  Fetching data from {start_date} to {end_date}...")
        
        bars = api.get_bars(
            symbol,
            '1D',
            start=start_date.strftime('%Y-%m-%d'),
            end=end_date.strftime('%Y-%m-%d'),
            feed='iex'
        ).df
        
        if bars.empty:
            return None
        
        bars.index = pd.to_datetime(bars.index)
        df = bars.copy()
        
        # --- ADVANCED FEATURE ENGINEERING (Must match train_model.py) ---
        
        # 1. Moving Averages
        df['SMA_10'] = df['close'].rolling(window=10).mean()
        df['SMA_50'] = df['close'].rolling(window=50).mean()
        df['SMA_200'] = df['close'].rolling(window=200).mean()

        # 2. RSI
        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)
        avg_gain = gain.rolling(window=14).mean()
        avg_loss = loss.rolling(window=14).mean()
        rs = avg_gain / avg_loss
        df['RSI'] = 100 - (100 / (1 + rs))

        # 3. MACD
        exp12 = df['close'].ewm(span=12, adjust=False).mean()
        exp26 = df['close'].ewm(span=26, adjust=False).mean()
        df['MACD'] = exp12 - exp26
        df['Signal_Line'] = df['MACD'].ewm(span=9, adjust=False).mean()

        # 4. Bollinger Bands
        df['BB_TP'] = (df['high'] + df['low'] + df['close']) / 3
        df['BB_std'] = df['BB_TP'].rolling(20).std()
        df['BB_MA'] = df['BB_TP'].rolling(20).mean()
        df['BB_Upper'] = df['BB_MA'] + 2 * df['BB_std']
        df['BB_Lower'] = df['BB_MA'] - 2 * df['BB_std']

        # 5. Volatility (ATR)
        df['High-Low'] = df['high'] - df['low']
        df['High-PrevClose'] = abs(df['high'] - df['close'].shift(1))
        df['Low-PrevClose'] = abs(df['low'] - df['close'].shift(1))
        df['TR'] = df[['High-Low', 'High-PrevClose', 'Low-PrevClose']].max(axis=1)
        df['ATR'] = df['TR'].rolling(14).mean()

        # 6. Returns
        df['Log_Return'] = np.log(df['close'] / df['close'].shift(1))
        
        # Drop NaNs
        df.dropna(inplace=True)
        
        # LOOKBACK
        LOOKBACK = 60
        if len(df) < LOOKBACK:
            print(f"⚠ Not enough data points ({len(df)}) for lookback {LOOKBACK}")
            return None
            
        feature_cols = [
            'close', 'volume', 'SMA_10', 'SMA_50', 'SMA_200', 'RSI', 
            'MACD', 'Signal_Line', 'BB_Upper', 'BB_Lower', 'ATR', 'Log_Return'
        ]
        
        # Get last 60 days
        last_sequence_df = df[feature_cols].tail(LOOKBACK)
        
        if len(last_sequence_df) != LOOKBACK:
             print("⚠ Sequence length mismatch")
             return None
             
        # SCALING (Crucial)
        if model_scaler is None:
            print("⚠ Model scaler is missing!")
            return None
            
        scaled_sequence = model_scaler.transform(last_sequence_df)
        
        # Reshape (1, 60, 12)
        input_data = np.array([scaled_sequence])
        
        return input_data
        
    except Exception as e:
        print(f"❌ Error preparing data: {e}")
        return None

def make_prediction(symbol='SPY'):
    """Make a prediction for the next day"""
    if not model_loaded or model is None:
        return None, "Model not loaded"
        
    input_data = prepare_latest_data(symbol)
    
    if input_data is None:
        return None, "Failed to prepare data"
        
    try:
        prediction_prob = model.predict(input_data)[0][0]
        return prediction_prob, None
    except Exception as e:
        return None, str(e)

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
        response.raise_for_status()
        print("✓ Telegram message sent successfully.")
        return True
    except Exception as e:
        print(f"Error sending Telegram message: {e}")
        return False

def send_telegram_buttons(message, buttons):
    """Send a message with inline keyboard buttons"""
    clean_chat_id = telegram_chat_id.strip()
    telegram_url = f"https://api.telegram.org/bot{telegram_bot_token}/sendMessage"
    
    payload = {
        "chat_id": clean_chat_id,
        "text": message,
        "reply_markup": json.dumps(buttons)
    }
    
    try:
        response = requests.post(telegram_url, json=payload)
        response.raise_for_status()
        print("✓ Telegram buttons sent successfully.")
        return True
    except Exception as e:
        print(f"Error sending Telegram buttons: {e}")
        return False

def send_telegram_photo(caption, photo_path):
    """Send a photo with caption (no buttons)"""
    clean_chat_id = telegram_chat_id.strip()
    telegram_url = f"https://api.telegram.org/bot{telegram_bot_token}/sendPhoto"
    
    try:
        with open(photo_path, 'rb') as photo:
            files = {'photo': photo}
            payload = {
                "chat_id": clean_chat_id,
                "caption": caption
            }
            response = requests.post(telegram_url, data=payload, files=files)
            response.raise_for_status()
            print("✓ Telegram photo sent successfully.")
            return True
    except Exception as e:
        print(f"Error sending Telegram photo: {e}")
        return False

def send_telegram_photo_buttons(caption, photo_path, buttons):
    """Send a photo with caption and inline keyboard buttons"""
    clean_chat_id = telegram_chat_id.strip()
    telegram_url = f"https://api.telegram.org/bot{telegram_bot_token}/sendPhoto"
    
    try:
        with open(photo_path, 'rb') as photo:
            files = {'photo': photo}
            payload = {
                "chat_id": clean_chat_id,
                "caption": caption,
                "reply_markup": json.dumps(buttons)
            }
            response = requests.post(telegram_url, data=payload, files=files)
            response.raise_for_status()
            print("✓ Telegram photo sent successfully.")
            return True
    except Exception as e:
        print(f"Error sending Telegram photo: {e}")
        # Fallback to text
        return send_telegram_buttons(caption, buttons)

def get_telegram_updates(offset=None):
    """Get updates from Telegram bot (messages and callbacks)"""
    url = f"https://api.telegram.org/bot{telegram_bot_token}/getUpdates"
    params = {"timeout": 30, "offset": offset, "allowed_updates": ["message", "callback_query"]}
    
    try:
        response = requests.get(url, params=params, timeout=45) # Increased timeout slightly above server-side timeout
        response.raise_for_status()
        return response.json()
    except requests.exceptions.Timeout:
        # Normal for long polling if no updates
        return None
    except Exception as e:
        # Mask sensitive tokens in error messages for security
        print(f"Error getting Telegram updates: {mask_sensitive_data(e)}")
        return None

# ============================================
# TELEGRAM COMMAND HANDLERS
# ============================================
def handle_status_command():
    """Handle /status command - show bot status"""
    global bot_running, bot_paused, trade_count, bot_start_time, last_trade_time, model_f1_score, model_threshold
    
    uptime = datetime.datetime.now() - bot_start_time
    hours, remainder = divmod(uptime.total_seconds(), 3600)
    minutes, seconds = divmod(remainder, 60)
    
    # Calculate market time information
    ny_timezone = pytz.timezone('America/New_York')
    current_time_ny = datetime.datetime.now(ny_timezone)
    
    # Check if it's a weekday
    is_weekday = 0 <= current_time_ny.weekday() <= 4
    
    # Market hours: 9:30 AM - 4:00 PM ET
    market_open_time = ny_timezone.localize(datetime.datetime(current_time_ny.year, current_time_ny.month, current_time_ny.day, 9, 30, 0))
    market_close_time = ny_timezone.localize(datetime.datetime(current_time_ny.year, current_time_ny.month, current_time_ny.day, 16, 0, 0))
    
    # Check if market is currently open
    is_market_hours = is_weekday and (market_open_time <= current_time_ny <= market_close_time)
    
    # Format market status
    if not is_weekday:
        market_status = "🔴 CLOSED (Weekend)"
        next_market = "Monday 9:30 AM ET"
    elif is_market_hours:
        time_until_close = market_close_time - current_time_ny
        hours_left, remainder = divmod(time_until_close.total_seconds(), 3600)
        mins_left, _ = divmod(remainder, 60)
        market_status = f"🟢 OPEN (Closes in {int(hours_left)}h {int(mins_left)}m)"
        next_market = "Today 4:00 PM ET"
    elif current_time_ny < market_open_time:
        time_until_open = market_open_time - current_time_ny
        hours_left, remainder = divmod(time_until_open.total_seconds(), 3600)
        mins_left, _ = divmod(remainder, 60)
        market_status = f"🔴 CLOSED (Opens in {int(hours_left)}h {int(mins_left)}m)"
        next_market = "Today 9:30 AM ET"
    else:
        # After market close, next is tomorrow
        next_market_open = market_open_time + datetime.timedelta(days=1)
        market_status = "🔴 CLOSED"
        next_market = next_market_open.strftime("%A %I:%M %p ET")
    
    status_msg = (
        f"🤖 BOT STATUS REPORT\n"
        f"{'='*30}\n"
        f"Status: {'🟢 RUNNING' if bot_running and not bot_paused else '⏸ PAUSED' if bot_paused else '🔴 STOPPED'}\n"
        f"Uptime: {int(hours)}h {int(minutes)}m {int(seconds)}s\n"
        f"Trades executed: {trade_count}\n"
        f"Last trade: {last_trade_time.strftime('%Y-%m-%d %H:%M:%S') if last_trade_time else 'None'}\n"
        f"\n📊 MARKET STATUS\n"
        f"Market: {market_status}\n"
        f"Current Time (ET): {current_time_ny.strftime('%Y-%m-%d %I:%M:%S %p')}\n"
        f"Market Open: {market_open_time.strftime('%I:%M %p ET')}\n"
        f"Market Close: {market_close_time.strftime('%I:%M %p ET')}\n"
        f"Next Market: {next_market}\n"
        f"\n🧠 MODEL INFO\n"
        f"Model: Bidirectional LSTM (F1: {model_f1_score:.4f})\n"
        f"Threshold: > {model_threshold}\n"
    )
    
    return status_msg

def handle_account_command():
    """Handle /account command - show account info"""
    try:
        account = api.get_account()
        
        account_msg = (
            f"💰 ACCOUNT SUMMARY\n"
            f"{'='*30}\n"
            f"Cash: ${float(account.cash):.2f}\n"
            f"Equity: ${float(account.equity):.2f}\n"
            f"Buying Power: ${float(account.buying_power):.2f}\n"
        )
        
        if hasattr(account, 'portfolio_value'):
            account_msg += f"Portfolio Value: ${float(account.portfolio_value):.2f}\n"
        
        if hasattr(account, 'unrealized_pl'):
            pnl = float(account.unrealized_pl)
            pnl_emoji = "📈" if pnl >= 0 else "📉"
            account_msg += f"{pnl_emoji} Unrealized P&L: ${pnl:.2f}\n"
        
        return account_msg
    except Exception as e:
        return f"❌ Error fetching account info: {e}"

def handle_positions_command():
    """Handle /positions command - show current positions"""
    try:
        positions = api.list_positions()
        
        if not positions:
            return "📊 No open positions"
        
        positions_msg = f"📊 OPEN POSITIONS ({len(positions)})\n{'='*30}\n"
        
        for pos in positions:
            pnl = float(pos.unrealized_pl) if hasattr(pos, 'unrealized_pl') else 0
            pnl_pct = float(pos.unrealized_plpc) * 100 if hasattr(pos, 'unrealized_plpc') else 0
            pnl_emoji = "📈" if pnl >= 0 else "📉"
            
            positions_msg += (
                f"\n{pos.symbol}:\n"
                f"  Qty: {pos.qty}\n"
                f"  Avg Price: ${float(pos.avg_entry_price):.2f}\n"
                f"  Current: ${float(pos.current_price):.2f}\n"
                f"  {pnl_emoji} P&L: ${pnl:.2f} ({pnl_pct:.2f}%)\n"
            )
        
        return positions_msg
    except Exception as e:
        return f"❌ Error fetching positions: {e}"

def handle_chart_command():
    """Handle /chart command - generate and send daily chart"""
    symbol = 'SPY'
    try:
        send_telegram_message("📊 Generating chart...")
        
        # Fetch recent market data (use date range for free Alpaca tier)
        try:
            end_date = datetime.date.today()
            start_date = end_date - datetime.timedelta(days=250)
            bars = api.get_bars(symbol, '1D', start=start_date.strftime('%Y-%m-%d'), end=end_date.strftime('%Y-%m-%d'), feed='iex').df
        except Exception as e:
            error_msg = f"❌ Error fetching data: {e}"
            print(f"Chart command error: {error_msg}")
            return error_msg
        
        if bars.empty:
            return "❌ No data available for chart"
        
        # Ensure index is datetime
        if not isinstance(bars.index, pd.DatetimeIndex):
            bars.index = pd.to_datetime(bars.index)
        
        # Calculate indicators for chart
        bars['SMA_50'] = bars['close'].rolling(50).mean()
        bars['SMA_200'] = bars['close'].rolling(200).mean()
        
        # Generate chart
        chart_path = None
        error_details = None
        try:
            if utils.charting:
                chart_path = utils.charting.generate_chart(bars, symbol, '1D')
            else:
                error_details = "Charting module not available"
        except Exception as e:
            error_details = str(e)
            print(f"Chart generation error: {e}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
        
        if chart_path and os.path.exists(chart_path):
            # Get current price info
            latest_price = bars['close'].iloc[-1]
            sma50_val = bars['SMA_50'].iloc[-1] if not pd.isna(bars['SMA_50'].iloc[-1]) else None
            sma200_val = bars['SMA_200'].iloc[-1] if not pd.isna(bars['SMA_200'].iloc[-1]) else None
            
            caption = f"📊 {symbol} Daily Chart\n\n"
            caption += f"Current Price: ${latest_price:.2f}\n"
            if sma50_val:
                caption += f"SMA_50: ${sma50_val:.2f}\n"
            if sma200_val:
                caption += f"SMA_200: ${sma200_val:.2f}\n"
            caption += f"\nLast 60 days shown"
            
            # Verify file is readable and has content
            file_size = os.path.getsize(chart_path)
            if file_size == 0:
                return "❌ Chart file is empty"
            
            print(f"📊 Sending chart: {chart_path} ({file_size} bytes)")
            try:
                success = send_telegram_photo(caption, chart_path)
                if success:
                    print("✅ Chart sent successfully via Telegram")
                    return "✅ Chart sent"
                else:
                    error_msg = "❌ Failed to send chart to Telegram (check API connection)"
                    print(error_msg)
                    return error_msg
            except Exception as e:
                error_msg = f"❌ Error sending chart: {e}"
                print(f"Chart send error: {e}")
                import traceback
                print(f"Traceback: {traceback.format_exc()}")
                return error_msg
        else:
            error_msg = "❌ Failed to generate chart"
            if error_details:
                error_msg += f"\n\nError: {error_details}"
            return error_msg
    except Exception as e:
        error_msg = f"❌ Error generating chart: {e}"
        print(f"Chart command exception: {error_msg}")
        import traceback
        print(f"Traceback: {traceback.format_exc()}")
        return error_msg

def handle_predict_command():
    """Handle /predict command - run model inference"""
    send_telegram_message(f"🧠 Analyzing market data with Advanced LSTM (Threshold > {model_threshold})...")
    prob, error = make_prediction('SPY')
    
    if prob is not None:
        direction = "📈 UP" if prob > model_threshold else "📉 DOWN"
        
        msg = (
            f"🤖 AI MARKET PREDICTION\n"
            f"{'='*30}\n"
            f"Symbol: SPY\n"
            f"Prediction: {direction}\n"
            f"Raw Probability: {prob:.4f}\n"
            f"Threshold Required: {model_threshold}\n"
        )
        return msg
    else:
        return f"❌ Prediction failed: {error}"

def handle_pause_command():
    """Handle /pause command - pause trading"""
    global bot_paused
    bot_paused = True
    return "⏸ Trading paused. Use /resume to continue."

def handle_resume_command():
    """Handle /resume command - resume trading"""
    global bot_paused
    bot_paused = False
    return "▶️ Trading resumed!"

def handle_stop_command():
    """Handle /stop command - stop the bot (stops trading but keeps Telegram listener alive)

    This sets bot_running=False so the main trading loop will stop. The Telegram
    command listener will continue running so you can restart the bot with
    the /start command.
    """
    global bot_running, bot_paused
    bot_running = False
    bot_paused = True
    return "🛑 Trading stopped. Use /start to restart the bot or /resume to unpause."


def handle_start_command():
    """Handle /start command - start or restart the main trading loop"""
    # start_main_loop will set bot_running True and spawn the main loop thread if needed
    start_main_loop()
    return "▶️ Bot starting (or already running)."

def handle_help_command():
    """Handle /help command - show available commands"""
    help_msg = (
        f"🤖 AVAILABLE COMMANDS\n"
        f"{'='*30}\n"
        f"/status - Bot status\n"
        f"/predict - Get AI prediction\n"
        f"/chart - Show daily chart\n"
        f"/account - Account info\n"
        f"/positions - Open positions\n"
        f"/pause - Pause trading\n"
        f"/resume - Resume trading\n"
        f"/stop - Stop bot\n"
        f"/start - Start bot\n"
        f"/confirm - Confirm strategy\n"
        f"/reset - Reset strategy\n"
        f"/help - Show menu\n"
    )
    return help_msg


# ============================================
# TELEGRAM COMMAND LISTENER (runs in thread)
# ============================================
def telegram_command_listener():
    """Listen for Telegram commands in background"""
    global bot_running, bot_paused, pending_strategy_logic, pending_trade_signal, main_loop_thread
    
    print("🎧 Telegram command listener started...")
    offset = None
    
    while True:
        try:
            updates = get_telegram_updates(offset)
            
            if updates and updates.get('ok'):
                for update in updates.get('result', []):
                    offset = update['update_id'] + 1
                    
                    # Handle Callback Queries (Button Clicks)
                    if 'callback_query' in update:
                        cq = update['callback_query']
                        data = cq['data']
                        cq_id = cq['id']
                        sender_id = str(cq['from']['id'])
                        
                        # Security: Validate sender ID
                        if sender_id != telegram_chat_id.strip():
                            log_security_event("UNAUTHORIZED_ACCESS", f"Unauthorized callback from user {sender_id}")
                            continue

                        # Rate limiting
                        if not check_rate_limit(sender_id):
                            requests.post(f"https://api.telegram.org/bot{telegram_bot_token}/answerCallbackQuery", 
                                        json={"callback_query_id": cq_id, "text": "⚠ Rate limit exceeded. Please wait."})
                            log_security_event("RATE_LIMIT_EXCEEDED", f"User {sender_id} exceeded rate limit")
                            continue

                        print(f"👉 Callback Received: {data}")
                        log_security_event("CALLBACK_RECEIVED", f"User {sender_id}: {data}")
                        
                        if data == 'trade_yes' and pending_trade_signal:
                            # Execute the pending trade
                            try:
                                # Check daily loss kill-switch before executing
                                if check_daily_loss_limit():
                                    send_telegram_message("🛑 Trade rejected: Daily loss limit (2%) exceeded")
                                    pending_trade_signal = None
                                    continue
                                
                                s_sym = pending_trade_signal['symbol']
                                s_action = pending_trade_signal['action']
                                s_qty = pending_trade_signal['qty']
                                s_sl = pending_trade_signal.get('sl_pct', 0.01)
                                s_tp = pending_trade_signal.get('tp_pct', 0.02)
                                
                                # Rule 9: Check if position already exists before buying
                                if s_action == "BUY":
                                    try:
                                        existing_pos = api.get_position(s_sym)
                                        if existing_pos and float(existing_pos.qty) > 0:
                                            send_telegram_message(f"⏭ Trade skipped: Position already exists ({existing_pos.qty} shares)")
                                            pending_trade_signal = None
                                            continue
                                    except Exception:
                                        pass  # No position exists, proceed
                                
                                if s_action == "BUY":
                                    # Bracket Order
                                    try:
                                        latest_trade = api.get_latest_trade(s_sym)
                                        curr_price = float(latest_trade.price)
                                        
                                        # Validate position size is still valid
                                        if s_qty <= 0:
                                            send_telegram_message(f"❌ Trade rejected: Invalid position size ({s_qty})")
                                            pending_trade_signal = None
                                            continue
                                        
                                        tp_price = round(curr_price * (1 + s_tp), 2)
                                        sl_price = round(curr_price * (1 - s_sl), 2)
                                        
                                        order = api.submit_order(
                                            symbol=s_sym,
                                            qty=s_qty,
                                            side='buy',
                                            type='market',
                                            time_in_force='day',
                                            order_class='bracket',
                                            take_profit={'limit_price': tp_price},
                                            stop_loss={'stop_price': sl_price}
                                        )
                                        order_id = order.id if hasattr(order, 'id') else 'N/A'
                                        log_security_event("TRADE_EXECUTED", f"BUY {s_qty} {s_sym} @ market (Bracket Order) - Order ID: {order_id} - Strategy: Custom")
                                        account = api.get_account()
                                        equity = float(account.equity)
                                        send_telegram_message(f"🚀 BRACKET ORDER EXECUTED:\nBought {s_qty} {s_sym} @ ~${curr_price:.2f}\nAllocation: ${s_qty * curr_price:.2f} ({s_qty * curr_price / equity:.2%} of equity)\nTP: ${tp_price:.2f}\nSL: ${sl_price:.2f}")
                                    except Exception as e:
                                        # Fallback to simple order if bracket fails
                                        print(f"Bracket failed: {e}. Trying simple.")
                                        order = api.submit_order(s_sym, s_qty, 'buy', 'market', 'day')
                                        order_id = order.id if hasattr(order, 'id') else 'N/A'
                                        log_security_event("TRADE_EXECUTED", f"BUY {s_qty} {s_sym} @ market (Simple Order) - Order ID: {order_id} - Strategy: Custom")
                                        account = api.get_account()
                                        equity = float(account.equity)
                                        send_telegram_message(f"🚀 ORDER EXECUTED (Simple): Bought {s_qty} {s_sym} @ ~${curr_price:.2f}\nAllocation: ${s_qty * curr_price:.2f} ({s_qty * curr_price / equity:.2%} of equity)")
                                        
                                elif s_action == "SELL":
                                    api.close_position(s_sym)
                                    log_security_event("TRADE_EXECUTED", f"SELL {s_sym} - Closed position - Strategy: Custom")
                                    send_telegram_message(f"🚀 ORDER EXECUTED: Sold {s_sym}")
                                    
                                pending_trade_signal = None # Clear
                                
                            except Exception as e:
                                send_telegram_message(f"❌ Execution Failed: {e}")
                        
                        elif data == 'trade_no':
                            send_telegram_message("🚫 Trade Cancelled by User.")
                            pending_trade_signal = None
                        
                        elif data == 'activate_strategy':
                            # Activate the pending strategy
                            response = handle_confirm_command()
                            send_telegram_message(response)
                        
                        elif data == 'test_strategy':
                            print(f"🔍 DEBUG: test_strategy clicked. pending_strategy_logic = {pending_strategy_logic} (type: {type(pending_strategy_logic)})")
                            if not pending_strategy_logic or (isinstance(pending_strategy_logic, str) and pending_strategy_logic.strip() == ""):
                                error_msg = "❌ No strategy to test. Please send a strategy message first (e.g., 'Buy when RSI < 30')."
                                print(f"🔍 DEBUG: {error_msg}")
                                send_telegram_message(error_msg)
                            else:
                                print(f"🔍 DEBUG: Starting backtest for: '{pending_strategy_logic}'")
                                send_telegram_message(f"🧪 Backtesting: '{pending_strategy_logic}'...")
                                try:
                                    # 1. Get Data & Indicators first (use date range for free Alpaca tier)
                                    print(f"🔍 DEBUG: Fetching market data...")
                                    end_date = datetime.date.today()
                                    start_date = end_date - datetime.timedelta(days=400)
                                    bars = api.get_bars("SPY", '1D', start=start_date.strftime('%Y-%m-%d'), end=end_date.strftime('%Y-%m-%d'), feed='iex').df
                                    if bars.empty:
                                        error_msg = "❌ No data for backtest. Please check API connection."
                                        print(f"🔍 DEBUG: {error_msg}")
                                        send_telegram_message(error_msg)
                                    else:
                                        print(f"🔍 DEBUG: Data fetched. Rows: {len(bars)}")
                                        # Add Indicators
                                        bars['SMA_50'] = bars['close'].rolling(50).mean()
                                        bars['SMA_200'] = bars['close'].rolling(200).mean()
                                        delta = bars['close'].diff()
                                        gain = delta.where(delta > 0, 0)
                                        loss = -delta.where(delta < 0, 0)
                                        avg_gain = gain.rolling(14).mean()
                                        avg_loss = loss.rolling(14).mean()
                                        rs = avg_gain / avg_loss
                                        bars['RSI'] = 100 - (100 / (1 + rs))
                                        bars['MACD'] = bars['close'].ewm(span=12, adjust=False).mean() - bars['close'].ewm(span=26, adjust=False).mean()
                                        bars['BB_Upper'] = bars['close'].rolling(20).mean() + 2 * bars['close'].rolling(20).std()
                                        bars['BB_Lower'] = bars['close'].rolling(20).mean() - 2 * bars['close'].rolling(20).std()
                                        
                                        print(f"🔍 DEBUG: Indicators calculated.")
                                        
                                        # 2. Convert strategy to query or code
                                        print(f"🔍 DEBUG: Converting strategy to pandas query...")
                                        
                                        # Check if this is an immediate action strategy (no entry condition)
                                        immediate_action_keywords = ['buy now', 'sell now', 'buy at market', 'sell at market', 
                                                                      'at market price', 'shares now', 'execute now',
                                                                      'buy spy', 'sell spy', 'buy aapl', 'buy stock']
                                        strategy_lower = pending_strategy_logic.lower()
                                        is_immediate_action = any(kw in strategy_lower for kw in immediate_action_keywords)
                                        
                                        # Also check if there's no conditional logic (when, if, while)
                                        conditional_keywords = ['when', 'if ', 'while', 'whenever', '<', '>', '=', 'crosses', 'above', 'below']
                                        has_condition = any(kw in strategy_lower for kw in conditional_keywords)
                                        
                                        if is_immediate_action and not has_condition:
                                            # This is an immediate action strategy - cannot backtest
                                            info_msg = (
                                                "ℹ️ **Backtest Not Applicable**\n\n"
                                                "Your strategy is an immediate action (buy/sell now) with no entry condition.\n"
                                                "There's nothing to backtest!\n\n"
                                                "✅ **Your Strategy is Ready:**\n"
                                                f"'{pending_strategy_logic}'\n\n"
                                                "Click **Activate** to enable this strategy, then use /start to begin trading."
                                            )
                                            print(f"🔍 DEBUG: Immediate action strategy detected - backtest not applicable")
                                            send_telegram_message(info_msg)
                                        elif not strategy_agent:
                                            error_msg = "❌ Strategy agent not available. Please check strategy_agent.py"
                                            print(f"🔍 DEBUG: {error_msg}")
                                            send_telegram_message(error_msg)
                                        else:
                                            # Try to convert to query (complex code execution DISABLED for safety)
                                            query_result = strategy_agent.convert_to_pandas_query(pending_strategy_logic, allow_complex=False)
                                            print(f"🔍 DEBUG: Query result type: {type(query_result)}, value: {query_result}")
                                            
                                            if not query_result:
                                                error_msg = "❌ Backtest failed: Could not convert strategy to query.\n\nPossible reasons:\n• Strategy uses operations like .rolling(), .shift(), or .mean() which are not supported\n• Strategy is too complex\n• Please simplify to use only basic column comparisons (e.g., 'RSI < 30 & close > SMA_200')"
                                                print(f"🔍 DEBUG: {error_msg}")
                                                send_telegram_message(error_msg)
                                            elif isinstance(query_result, dict) and query_result.get('type') == 'code':
                                                # Complex code execution is DISABLED for safety
                                                error_msg = "❌ Complex strategies with Python code are disabled for safety.\n\nPlease simplify your strategy to use only basic comparisons:\n• Use existing columns: close, open, high, low, volume, RSI, MACD, SMA_50, SMA_200, BB_Upper, BB_Lower\n• Use simple comparisons: >, <, >=, <=, ==\n• Use AND (&) and OR (|) operators\n\nExample: '(RSI < 30) & (close > SMA_200)'"
                                                print(f"🔍 DEBUG: Complex code execution blocked for safety")
                                                send_telegram_message(error_msg)
                                            else:
                                                # Simple query string
                                                query = query_result
                                                print(f"🔍 DEBUG: Executing simple query...")
                                                
                                                # Validate query: check if columns exist
                                                # Extract column names from query
                                                column_pattern = r'\b([a-zA-Z_][a-zA-Z0-9_]*)\b'
                                                query_columns = set(re.findall(column_pattern, query))
                                                # Remove Python keywords and operators
                                                python_keywords = {'and', 'or', 'not', 'True', 'False', 'None', 'in', 'is'}
                                                operators = {'abs', 'max', 'min', 'sum', 'mean'}
                                                query_columns = query_columns - python_keywords - operators
                                                
                                                # Get actual DataFrame columns
                                                actual_columns = set(bars.columns.tolist())
                                                missing_columns = query_columns - actual_columns
                                                
                                                if missing_columns:
                                                    # Try to map common variations
                                                    column_fixes = {
                                                        'SMA50': 'SMA_50',
                                                        'SMA200': 'SMA_200',
                                                        'EMA50': 'SMA_50',
                                                        'EMA200': 'SMA_200',
                                                        'EMA_50': 'SMA_50',
                                                        'EMA_200': 'SMA_200',
                                                        'Model_confidence': None,  # Remove
                                                        'Confidence': None,  # Remove
                                                    }
                                                    
                                                    for missing_col in list(missing_columns):
                                                        if missing_col in column_fixes:
                                                            if column_fixes[missing_col] is None:
                                                                # Remove this column reference from query
                                                                query = re.sub(rf'\b{missing_col}\s*[><=!]+\s*[\d.]+', '', query)
                                                                query = re.sub(rf'[\d.]+\s*[><=!]+\s*{missing_col}\b', '', query)
                                                                query_columns.discard(missing_col)
                                                            elif column_fixes[missing_col] in actual_columns:
                                                                query = re.sub(rf'\b{missing_col}\b', column_fixes[missing_col], query)
                                                                query_columns.discard(missing_col)
                                                                query_columns.add(column_fixes[missing_col])
                                                    
                                                    # Clean up query after fixes
                                                    query = re.sub(r'&\s*&', '&', query)
                                                    query = re.sub(r'\|\s*\|', '|', query)
                                                    query = re.sub(r'\(\s*&', '(', query)
                                                    query = re.sub(r'&\s*\)', ')', query)
                                                    query = query.strip()
                                                    
                                                    # Recheck after fixes
                                                    query_columns = set(re.findall(column_pattern, query))
                                                    query_columns = query_columns - python_keywords - operators
                                                    missing_columns = query_columns - actual_columns
                                                
                                                if missing_columns:
                                                    error_msg = f"❌ Query Error: Columns not found in DataFrame: {', '.join(missing_columns)}\n\nAvailable columns: {', '.join(sorted(actual_columns))}\n\nQuery: `{query}`"
                                                    print(f"🔍 DEBUG: Missing columns: {missing_columns}")
                                                    send_telegram_message(error_msg)
                                                else:
                                                    # Security: Validate query safety before execution
                                                    is_safe, safety_error = validate_query_safety(query)
                                                    if not is_safe:
                                                        error_msg = f"🔒 Query Blocked (Security): {safety_error}\n\nQuery: `{query[:200]}`"
                                                        print(f"🔍 DEBUG: Query blocked by security check: {safety_error}")
                                                        send_telegram_message(error_msg)
                                                    else:
                                                        # Execute query
                                                        try:
                                                            matches = bars.query(query)
                                                            count = len(matches)
                                                            result_msg = f"📊 **Backtest Results**\n\nQuery: `{query}`\n\nMatches found (last 200 days): **{count}**\n\n(Note: This is a simple signal count, not full PnL simulation)."
                                                            print(f"🔍 DEBUG: Query executed successfully. Matches: {count}")
                                                            send_telegram_message(result_msg)
                                                        except Exception as qe:
                                                            error_msg = f"❌ Query Execution Error: {mask_sensitive_data(qe)}\n\nQuery: `{query}`\n\nAvailable columns: {', '.join(sorted(actual_columns))}"
                                                            print(f"🔍 DEBUG: Query execution failed: {qe}")
                                                            send_telegram_message(error_msg)
                                                
                                except Exception as e:
                                    import traceback
                                    error_details = traceback.format_exc()
                                    error_msg = f"❌ Test Failed: {e}\n\nDetails: {str(error_details)[:500]}"
                                    print(f"🔍 DEBUG: Exception in test_strategy: {e}")
                                    print(f"🔍 DEBUG: Full traceback:\n{error_details}")
                                    send_telegram_message(error_msg)
                            
                        elif data == 'cancel_strategy':
                            pending_strategy_logic = None
                            send_telegram_message("❌ Strategy setup cancelled.")

                        elif data == 'start_bot':
                            # Start/restart the main trading loop
                            try:
                                start_main_loop()
                                send_telegram_message('▶️ Bot starting (via button)...')
                                requests.post(f"https://api.telegram.org/bot{telegram_bot_token}/answerCallbackQuery", 
                                              json={"callback_query_id": cq_id, "text": "Bot starting..."})
                                log_security_event('MANUAL_START', f'User {sender_id} triggered start via button')
                            except Exception as e:
                                send_telegram_message(f"❌ Failed to start bot: {e}")
                                requests.post(f"https://api.telegram.org/bot{telegram_bot_token}/answerCallbackQuery", 
                                              json={"callback_query_id": cq_id, "text": "Failed to start"})
                                log_security_event('START_FAILED', str(e), level='error')
                            continue

                        elif data == 'resume_bot':
                            try:
                                bot_paused = False
                                if not (main_loop_thread and main_loop_thread.is_alive()):
                                    start_main_loop()
                                send_telegram_message('▶️ Bot resumed (via button).')
                                requests.post(f"https://api.telegram.org/bot{telegram_bot_token}/answerCallbackQuery", 
                                              json={"callback_query_id": cq_id, "text": "Bot resumed"})
                                log_security_event('MANUAL_RESUME', f'User {sender_id} resumed bot via button')
                            except Exception as e:
                                send_telegram_message(f"❌ Failed to resume bot: {e}")
                                requests.post(f"https://api.telegram.org/bot{telegram_bot_token}/answerCallbackQuery", 
                                              json={"callback_query_id": cq_id, "text": "Failed to resume"})
                                log_security_event('RESUME_FAILED', str(e), level='error')
                            continue
                        
                        # Acknowledge callback (show loading indicator for test_strategy)
                        if data == 'test_strategy':
                            requests.post(f"https://api.telegram.org/bot{telegram_bot_token}/answerCallbackQuery", 
                                        json={"callback_query_id": cq_id, "text": "Testing strategy...", "show_alert": False})
                        else:
                            requests.post(f"https://api.telegram.org/bot{telegram_bot_token}/answerCallbackQuery", 
                                        json={"callback_query_id": cq_id})
                        continue

                    # Handle Messages
                    if 'message' in update and 'text' in update['message']:
                        text = update['message']['text'].strip()
                            # ... (Standard command logic)
                        if text == '/status':
                            response = handle_status_command()
                            # If the bot is stopped or paused, include a Start/Resume button
                            if not bot_running or bot_paused:
                                btns = {"inline_keyboard": [[
                                    {"text": "▶️ Start", "callback_data": "start_bot"},
                                    {"text": "▶️ Resume", "callback_data": "resume_bot"}
                                ]]}
                                send_telegram_photo_buttons(response, None, btns) if False else send_telegram_buttons(response, btns)
                                continue
                        elif text == '/account':
                            response = handle_account_command()
                        elif text == '/positions':
                            response = handle_positions_command()
                        elif text == '/predict':
                            response = handle_predict_command()
                        elif text == '/chart':
                            response = handle_chart_command()
                        elif text == '/pause':
                            response = handle_pause_command()
                        elif text == '/resume':
                            response = handle_resume_command()
                        elif text == '/stop':
                            response = handle_stop_command()
                        elif text == '/start':
                            response = handle_start_command()
                        elif text == '/confirm':
                            response = handle_confirm_command()
                        elif text == '/reset':
                            response = handle_reset_command()
                        elif text == '/help':
                            response = handle_help_command()
                        elif not text.startswith('/'):
                            # Handle plain text messages via Agent
                            handle_text_message(text)
                            continue 
                        else:
                            response = "❓ Unknown command. Use /help to see available commands."
                        
                        send_telegram_message(response)
            
            time.sleep(1)  # Small delay between polls
            
        except Exception as e:
            logger.error(f"Error in command listener: {e}", exc_info=True)
            time.sleep(5)

# ============================================
# POSITION SIZING FUNCTION (Kelly Criterion)
# ============================================
def calculate_position_size(confidence, equity, price):
    """
    Calculate position size using Fractional Kelly Criterion with risk controls.
    
    Args:
        confidence: Model confidence/probability (0-1)
        equity: Total account equity
        price: Current stock price
    
    Returns:
        int: Number of shares to trade (0 if no trade should be made)
    
    Rules:
        1. Minimum confidence threshold: 0.58 (no trade below this)
        2. Kelly Criterion: f = (p * b - (1-p)) / b, where p=confidence, b=1.1
        3. Use 1/4 Kelly (Fractional Kelly) for safety
        4. Cap at 4% of total equity
        5. Convert to whole shares only
        6. Hard cap: max 100 shares
    """
    # Rule 1: Minimum confidence threshold
    MIN_CONFIDENCE = 0.58
    if confidence < MIN_CONFIDENCE:
        return 0
    
    # Rule 2 & 3: Kelly Criterion (Full Kelly then 1/4 Kelly)
    win_probability = confidence  # p
    win_loss_ratio = 1.1  # b (assume 10% win, 10% loss on average)
    
    # Full Kelly: f = (p * b - (1-p)) / b
    full_kelly = (win_probability * win_loss_ratio - (1 - win_probability)) / win_loss_ratio
    
    # If Kelly is negative, don't trade
    if full_kelly <= 0:
        return 0
    
    # Use 1/4 Kelly (Fractional Kelly) for safety
    fractional_kelly = full_kelly / 4.0
    
    # Rule 4: Cap at 4% of total equity
    max_allocation_pct = 0.04
    fractional_kelly = min(fractional_kelly, max_allocation_pct)
    
    # Calculate dollar amount to allocate
    allocation_dollars = equity * fractional_kelly
    
    # Convert to shares (Rule 5: whole shares only)
    if price <= 0:
        return 0
    shares = int(allocation_dollars / price)
    
    # Rule 6: Hard cap at 100 shares
    shares = min(shares, 100)
    
    return max(0, shares)  # Ensure non-negative

def check_daily_loss_limit():
    """
    Check if daily loss exceeds 2% kill-switch threshold.
    Returns True if trading should be stopped for the day.
    """
    global daily_start_equity, daily_start_date
    
    try:
        account = api.get_account()
        current_equity = float(account.equity)
        current_date = datetime.date.today()
        
        # Reset daily tracking if it's a new day
        if daily_start_date != current_date:
            daily_start_equity = current_equity
            daily_start_date = current_date
            print(f"📅 New trading day. Starting equity: ${daily_start_equity:.2f}")
            return False
        
        # Calculate daily loss percentage
        if daily_start_equity is None:
            daily_start_equity = current_equity
            daily_start_date = current_date
            return False
        
        daily_loss_pct = (daily_start_equity - current_equity) / daily_start_equity
        
        # Kill-switch: stop trading if loss meets or exceeds 2%
        # Use >= so a 2.00% loss triggers the kill-switch per policy/tests
        if daily_loss_pct >= 0.02:
            print(f"🛑 DAILY LOSS KILL-SWITCH ACTIVATED: {daily_loss_pct:.2%} loss (limit: 2%)")
            return True
        
        return False
    except Exception as e:
        print(f"⚠ Error checking daily loss limit: {e}")
        return False  # Allow trading if check fails (fail-safe)

# ============================================
# TRADING STRATEGY FUNCTION
# ============================================
def implement_strategy():
    """Execute the trading strategy using LSTM predictions"""
    global last_trade_time, trade_count, bot_paused, model_threshold
    
    if bot_paused:
        print("⏸ Trading is paused. Skipping strategy execution.")
        return
    
    # Check daily loss kill-switch
    if check_daily_loss_limit():
        print("🛑 Trading stopped: Daily loss limit exceeded (2%)")
        send_telegram_message("🛑 Trading stopped for today: Daily loss limit (2%) exceeded")
        return
    
    symbol = 'SPY'
    
    # 1. Get Signal
    if custom_strategy_active and active_strategy_text:
        print(f"⚙️ Evaluating Strategy: '{active_strategy_text}'")
        
        # Build Context String
        # We need to compute indicators first (reuse prepared df)
        # Use execute_custom_strategy helper to get DF but do not execute logic?
        # Actually execute_custom_strategy does data prep.
        # Let's extract Data Prep into a helper or reuse execute_custom_strategy's context?
        # For now, I'll just reuse the prepare logic inside execute_custom_strategy but return the row:
        
        # Hack: Use execute_custom_strategy to get the DF (by calling it? No it runs logic).
        # I'll just copy the data prep here or use a helper. 
        # I'll call prepare_latest_data(symbol) which gets the input array. 
        # But for LLM we want readable values (SMA=123, RSI=45).
        
        # Let's do a quick context fetch (simplified)
        try:
            end_date = datetime.date.today()
            start_date = end_date - datetime.timedelta(days=400)
            bars = api.get_bars(symbol, '1D', start=start_date.strftime('%Y-%m-%d'), end=end_date.strftime('%Y-%m-%d'), feed='iex').df
            if not bars.empty:
                current_price = bars['close'].iloc[-1]
                # Calculate basic indicators for context
                bars['SMA_50'] = bars['close'].rolling(50).mean()
                bars['SMA_200'] = bars['close'].rolling(200).mean()
                rsi_period = 14
                delta = bars['close'].diff()
                gain = delta.where(delta > 0, 0)
                loss = -delta.where(delta < 0, 0)
                avg_gain = gain.rolling(rsi_period).mean()
                avg_loss = loss.rolling(rsi_period).mean()
                rs = avg_gain / avg_loss
                rsi = 100 - (100 / (1 + rs))
                
                last_rsi = rsi.iloc[-1]
                last_sma50 = bars['SMA_50'].iloc[-1]
                last_sma200 = bars['SMA_200'].iloc[-1]
                
                # Check for NaNs and provide descriptive strings
                rsi_str = f"{last_rsi:.2f}" if not pd.isna(last_rsi) else "Loading..."
                sma50_str = f"{last_sma50:.2f}" if not pd.isna(last_sma50) else "Loading..."
                sma200_str = f"{last_sma200:.2f}" if not pd.isna(last_sma200) else "Loading..."
                
                context_str = (
                    f"Symbol: {symbol}\n"
                    f"Price: {current_price:.2f}\n"
                    f"RSI: {rsi_str}\n"
                    f"SMA_50: {sma50_str}\n"
                    f"SMA_200: {sma200_str}\n"
                    f"SMA50: {sma50_str}\n"
                    f"SMA200: {sma200_str}"
                )
                
                # Call Agent
                decision = strategy_agent.evaluate_strategy(active_strategy_text, context_str)
                # {"signal": "BUY", "confidence": 0.9, "reason": "..."}
                
                signal = decision.get('signal', 'HOLD')
                reason = decision.get('reason', 'No reason')
                sl_pct = decision.get('sl_pct', 0.01)
                tp_pct = decision.get('tp_pct', 0.02)
                
                print(f"👉 AI Decision: {signal} ({reason})")
                
                if signal in ["BUY", "SELL"]:
                    # Create Pending Trade
                    global pending_trade_signal
                    try:
                        pos = api.get_position(symbol).qty
                    except Exception:
                        pos = 0
                    
                    # Rule 9: If position already exists, skip opening new one
                    if signal == "BUY" and int(pos) > 0:
                        print("⚪ HOLD: Position already exists. Skipping new buy signal.")
                        return
                        
                    # Generate Chart
                    chart_path = utils.charting.generate_chart(bars, symbol)
                    
                    if signal == "BUY" and int(pos) == 0:
                        # Get confidence from decision (use 0.6 as default if not provided)
                        ai_confidence = decision.get('confidence', 0.6)
                        
                        # Get account equity and current price for position sizing
                        account = api.get_account()
                        equity = float(account.equity)
                        current_price = float(bars['close'].iloc[-1])
                        
                        # Calculate position size using Kelly Criterion
                        qty = calculate_position_size(ai_confidence, equity, current_price)
                        
                        if qty == 0:
                            print(f"⏭ Skipping AI trade: Confidence {ai_confidence:.2%} below threshold (0.58) or Kelly negative")
                            send_telegram_message(f"⏭ AI Signal Rejected: Confidence {ai_confidence:.2%} below minimum threshold (0.58)")
                            return
                        
                        pending_trade_signal = {
                            "symbol": symbol, "action": "BUY", "qty": qty,
                            "sl_pct": sl_pct, "tp_pct": tp_pct
                        }
                        
                        account = api.get_account()
                        equity = float(account.equity)
                        allocation_pct = (qty * current_price / equity) * 100
                        
                        # Security: Check if trade exceeds value limits
                        needs_confirm, trade_value, limit_msg = check_trade_value_limit(symbol, qty, "BUY")
                        if needs_confirm:
                            pending_trade_signal["large_trade_warning"] = limit_msg
                        
                        msg = (f"🚨 **AI SIGNAL: BUY**\n\n"
                               f"Reason: {reason}\n"
                               f"Confidence: {ai_confidence:.1%}\n"
                               f"Position Size: {qty} shares @ ${current_price:.2f}\n"
                               f"Allocation: ${qty * current_price:.2f} ({allocation_pct:.2f}% of equity)\n"
                               f"Risk: SL -{sl_pct*100:.1f}%, TP +{tp_pct*100:.1f}%\n")
                        
                        # Add large trade warning if applicable
                        if needs_confirm:
                            msg += f"\n{limit_msg}\n"
                        
                        msg += "\nExecute Trade?"
                               
                        btns = {"inline_keyboard": [[
                            {"text": "✅ YES (Buy)", "callback_data": "trade_yes"},
                            {"text": "🚫 NO", "callback_data": "trade_no"}
                        ]]}
                        
                        if chart_path:
                            send_telegram_photo_buttons(msg, chart_path, btns)
                        else:
                            send_telegram_buttons(msg, btns)

                        
                    elif signal == "SELL" and int(pos) > 0:
                        pending_trade_signal = {"symbol": symbol, "action": "SELL", "qty": int(pos)}
                        
                        # Security: Check if trade exceeds value limits
                        needs_confirm, trade_value, limit_msg = check_trade_value_limit(symbol, int(pos), "SELL")
                        if needs_confirm:
                            pending_trade_signal["large_trade_warning"] = limit_msg
                        
                        msg = f"🚨 **AI SIGNAL: SELL**\n\nReason: {reason}\n"
                        if needs_confirm:
                            msg += f"\n{limit_msg}\n"
                        msg += "\nExecute Trade?"
                        
                        btns = {"inline_keyboard": [[
                            {"text": "✅ YES (Sell)", "callback_data": "trade_yes"},
                            {"text": "🚫 NO", "callback_data": "trade_no"}
                        ]]}
                        
                        if chart_path:
                            send_telegram_photo_buttons(msg, chart_path, btns)
                        else:
                            send_telegram_buttons(msg, btns)

            
            return # End cycle (wait for user)
            
        except Exception as e:
            print(f"Context error: {e}")
            return
            
    else:
        # LSTM Logic (Legacy)
        print(f"🧠 Generating AI prediction (Threshold {model_threshold})...")
        prob, error = make_prediction(symbol)
        
        if prob is None:
            print(f"⚠ Prediction failed: {error}. Skipping trade cycle.")
            send_telegram_message(f"⚠ Strategy skipped: Prediction failed ({error})")
            return
    
        predicted_up = prob > model_threshold
        confidence = prob if predicted_up else 1 - prob
        signal_source = "Predicted"

        direction_str = "UP" if predicted_up else "DOWN"
        print(f"🧠 {signal_source}: {direction_str} (Confidence: {confidence:.2%})")
    
    # 2. Check Existing Position
    try:
        try:
            position = api.get_position(symbol)
            has_position = True
            print(f"  Current position: {position.qty} shares")
        except Exception:
            position = None
            has_position = False
            print("  No current position.")
        
        # Rule 9: If position already exists, skip opening new one
        if has_position and predicted_up:
            print("⚪ HOLD: Position already exists. Skipping new buy order.")
            return
            
        trade_executed = False
        trade_message = ""
        
        # 3. Decision Logic
        # BUY if: No Position AND Predicted UP AND Confidence >= 0.58
        # SELL if: Has Position AND Predicted DOWN
        
        if not has_position and predicted_up:
            # Get account equity and current price for position sizing
            account = api.get_account()
            equity = float(account.equity)
            
            try:
                latest_trade = api.get_latest_trade(symbol)
                current_price = float(latest_trade.price)
            except Exception as e:
                print(f"⚠ Could not get current price: {e}")
                return
            
            # Calculate position size using Kelly Criterion
            quantity = calculate_position_size(confidence, equity, current_price)
            
            if quantity == 0:
                print(f"⏭ Skipping trade: Confidence {confidence:.2%} below threshold (0.58) or Kelly negative")
                return
            
            print(f"🟢 BUY Signal: No position and model predicts UP.")
            print(f"💰 Position size: {quantity} shares (${quantity * current_price:.2f}, {quantity * current_price / equity:.2%} of equity)")
            
            order = api.submit_order(
                symbol=symbol,
                qty=quantity,
                side='buy',
                type='market',
                time_in_force='day'
            )
            order_id = order.id if hasattr(order, 'id') else 'N/A'
            log_security_event("TRADE_EXECUTED", f"BUY {quantity} {symbol} @ ${current_price:.2f} - Order ID: {order_id} - Confidence: {confidence:.2%}")
            trade_message = f"✅ BUY: Bought {quantity} shares of {symbol} @ ${current_price:.2f}\n🧠 {signal_source}: {direction_str} ({confidence:.1%})\n💰 Allocation: ${quantity * current_price:.2f} ({quantity * current_price / equity:.2%} of equity)"
            trade_executed = True
            
        elif has_position and not predicted_up:
            print("🔴 SELL Signal: Position exists and model predicts DOWN.")
            api.close_position(symbol=symbol)
            trade_message = f"✅ SELL: Closed {position.qty} shares of {symbol}\n🧠 {signal_source}: {direction_str} ({confidence:.1%})"
            trade_executed = True
            
        else:
            print(f"⚪ HOLD Signal: No action required ({'Up' if predicted_up else 'Down'}, HasPos={has_position})")
            
        if trade_executed:
            trade_count += 1
            last_trade_time = datetime.datetime.now()
            
            # Add account info to trade message
            account = api.get_account()
            trade_message += f"\n\n💰 Equity: ${float(account.equity):.2f}"
            send_telegram_message(trade_message)
            
    except Exception as e:
        error_msg = f"❌ Error executing strategy: {e}"
        print(error_msg)
        send_telegram_message(error_msg)

# ============================================
# DAILY SUMMARY FUNCTION
# ============================================
def send_daily_summary():
    """Send daily performance summary"""
    try:
        account = api.get_account()
        
        summary_message = (
            f"📊 DAILY SUMMARY\n"
            f"{'='*30}\n"
            f"Cash: ${float(account.cash):.2f}\n"
            f"Equity: ${float(account.equity):.2f}\n"
            f"Buying Power: ${float(account.buying_power):.2f}\n"
            f"Trades Today: {trade_count}\n"
        )
        
        if hasattr(account, 'unrealized_pl'):
            summary_message += f"Unrealized P&L: ${float(account.unrealized_pl):.2f}\n"
        
        print("Sending daily summary...")
        send_telegram_message(summary_message)
        print("✓ Daily summary sent.")
        
    except Exception as e:
        error_message = f"❌ Error in daily summary: {e}"
        print(error_message)
        send_telegram_message(error_message)

# ============================================
# MAIN TRADING BOT LOOP
# ============================================
def main_bot_loop():
    """Main trading bot loop"""
    global bot_running
    
    last_summary_date = None
    
    print("\n" + "="*50)
    print("🚀 Starting trading bot loop with AI...")
    print("="*50 + "\n")
    
    while bot_running:
        try:
            ny_timezone = pytz.timezone('America/New_York')
            current_time_ny = datetime.datetime.now(ny_timezone)
            
            market_open_time = ny_timezone.localize(datetime.datetime(
                current_time_ny.year, current_time_ny.month, current_time_ny.day, 9, 30, 0
            ))
            market_close_time = ny_timezone.localize(datetime.datetime(
                current_time_ny.year, current_time_ny.month, current_time_ny.day, 16, 0, 0
            ))
            
            is_weekday = 0 <= current_time_ny.weekday() <= 4
            is_market_hours = market_open_time <= current_time_ny <= market_close_time
            
            print(f"[{current_time_ny.strftime('%Y-%m-%d %H:%M:%S %Z')}] Market: {is_market_hours}, Paused: {bot_paused}")
            
            if is_weekday and is_market_hours and not bot_paused:
                if model_loaded:
                    print("✓ Implementing strategy...")
                    implement_strategy()
                else:
                    print("⚠ Model not loaded - skipping strategy")
                sleep_duration = 60 * 5  # 5 minutes
            else:
                if bot_paused:
                    print("⏸ Bot is paused.")
                else:
                    print("⏸ Market closed.")
                
                # Send daily summary
                if is_weekday and current_time_ny > market_close_time and (last_summary_date is None or last_summary_date < current_time_ny.date()):
                    print("📊 Sending daily summary...")
                    send_daily_summary()
                    last_summary_date = current_time_ny.date()
                
                sleep_duration = 60 * 30  # 30 minutes
                
                # Weekend handling
                if not is_weekday and current_time_ny.weekday() == 5:
                    sleep_duration = 60 * 60 * 24 * 1.5
                elif not is_weekday and current_time_ny.weekday() == 6:
                    next_monday_morning = market_open_time.replace(day=current_time_ny.day + (7 - current_time_ny.weekday()))
                    if next_monday_morning < current_time_ny:
                        next_monday_morning = next_monday_morning + datetime.timedelta(days=7)
                    
                    time_to_sleep = (next_monday_morning - current_time_ny).total_seconds()
                    if time_to_sleep > 0:
                        sleep_duration = time_to_sleep
                    else:
                        sleep_duration = 60 * 60
            
            print(f"💤 Sleeping for {int(sleep_duration / 60)} minutes...\n")
            time.sleep(sleep_duration)
            
        except KeyboardInterrupt:
            print("\n\n🛑 Bot stopped by user.")
            send_telegram_message("🛑 Trading bot stopped.")
            break
        except Exception as e:
            error_message = f"❌ Error in main loop: {e}"
            print(error_message)
            send_telegram_message(error_message)
            time.sleep(60 * 10)

# ============================================
# MAIN EXECUTION
# ============================================
if __name__ == "__main__":
    # Log startup event
    if trade_journal:
        log_event("BOT_STARTUP", f"Bot starting at {datetime.datetime.now().isoformat()}")
    
    # Setup graceful shutdown handler
    if MODULES_AVAILABLE:
        try:
            shutdown_handler = setup_shutdown_handler()
            print("✓ Graceful shutdown handler registered")
        except Exception as e:
            print(f"⚠ Shutdown handler setup failed: {e}")
    
    # Send startup message with available commands
    startup_msg = (
        f"🤖 AI TRADING BOT STARTED (ADVANCED)\n"
        f"{'='*30}\n"
        f"Time: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"Model: Bidirectional LSTM\n"
        f"Status: {'✅ Loaded' if model_loaded else '❌ Failed'}\n"
        f"\nNew Command:\n"
        f"/predict - Get AI Price Prediction\n"
    )
    send_telegram_message(startup_msg)
    
    # Setup heartbeat monitoring
    heartbeat = None
    if MODULES_AVAILABLE and config and config.monitoring.enable_heartbeat:
        try:
            def get_status_for_heartbeat():
                """Get status string for heartbeat messages"""
                try:
                    account = api.get_account()
                    equity = float(account.equity)
                    return f"Running: {bot_running} | Paused: {bot_paused} | Equity: ${equity:,.2f}"
                except Exception:
                    return f"Running: {bot_running} | Paused: {bot_paused}"
            
            heartbeat = create_heartbeat(
                interval_hours=config.monitoring.heartbeat_interval_hours,
                send_func=send_telegram_message,
                status_func=get_status_for_heartbeat
            )
            heartbeat.start()
            print(f"✓ Heartbeat started (every {config.monitoring.heartbeat_interval_hours}h)")
        except Exception as e:
            print(f"⚠ Heartbeat setup failed: {e}")
    
    # Start Telegram command listener in background thread
    listener_thread = threading.Thread(target=telegram_command_listener, daemon=True)
    listener_thread.start()
    
    # Test strategy once
    print("\n📋 Testing strategy once...")
    implement_strategy()
    
    # Auto-start the main loop
    print("\n" + "="*50)
    print("🤖 AUTO-START MODE - Running INDEFINITELY")
    print("="*50)
    print(f"⏰ Start time: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("⏰ Stops only on /stop command or manual kill")
    print("="*50 + "\n")
    
    # Start main bot loop (in background thread)
    start_main_loop()

    # Keep main thread alive and respond to keyboard interrupts
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        print("\n🛑 Shutdown requested by user. Stopping bot...")
        bot_running = False
        bot_paused = True
        
        # Stop heartbeat
        if heartbeat:
            heartbeat.stop()
        
        # Log shutdown
        if trade_journal:
            log_event("BOT_SHUTDOWN", "Graceful shutdown via keyboard interrupt")
        
        # Send shutdown notification
        try:
            send_telegram_message("🛑 Bot shutting down (keyboard interrupt)")
        except Exception:
            pass
        
        # Give threads a moment to finish
        time.sleep(2)
        print("✓ Shutdown complete")
