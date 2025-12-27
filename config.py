"""
Trading Bot Configuration
=========================
All configuration constants in one place for easy management.
"""

import os
from dataclasses import dataclass, field
from typing import Optional, Set

# ============================================
# ENVIRONMENT (loaded from .env)
# ============================================
# These are loaded at runtime from environment variables
# Do NOT hardcode actual values here

# ============================================
# TRADING CONFIGURATION
# ============================================
@dataclass
class TradingConfig:
    """Trading-related configuration"""
    symbol: str = "SPY"
    base_url: str = "https://paper-api.alpaca.markets"
    
    # Position sizing
    max_auto_trade_value: float = 5000.0  # Trades above this $ require confirmation
    max_position_percent: float = 0.25    # Max 25% of portfolio per trade
    min_confidence_threshold: float = 0.58  # Minimum AI confidence to trade
    
    # Risk management
    daily_loss_limit: float = 0.02  # 2% daily loss kill-switch
    default_stop_loss_pct: float = 0.01  # 1% stop loss
    default_take_profit_pct: float = 0.02  # 2% take profit
    
    # Kelly Criterion
    kelly_fraction: float = 0.25  # Use 25% of Kelly-suggested position
    max_kelly_fraction: float = 0.10  # Maximum position size (10% of portfolio)
    min_kelly_fraction: float = 0.02  # Minimum position size (2% of portfolio)

# ============================================
# SECURITY CONFIGURATION
# ============================================
@dataclass
class SecurityConfig:
    """Security-related configuration"""
    max_commands_per_minute: int = 10
    max_message_length: int = 1000
    
    # Query sandboxing
    allowed_query_operators: Set[str] = field(default_factory=lambda: {
        '>', '<', '>=', '<=', '==', '!=', '&', '|', '(', ')', 'and', 'or', 'not'
    })
    
    allowed_query_columns: Set[str] = field(default_factory=lambda: {
        'close', 'open', 'high', 'low', 'volume',
        'SMA_10', 'SMA_50', 'SMA_200', 'SMA50', 'SMA200',
        'RSI', 'MACD', 'Signal_Line', 'ATR',
        'BB_Upper', 'BB_Lower', 'BB_MA'
    })
    
    dangerous_patterns: tuple = (
        '__', 'import', 'exec', 'eval', 'open(', 'file', 'os.', 'sys.',
        'subprocess', 'shell', 'system', 'popen', 'lambda', 'compile',
        'globals', 'locals', 'getattr', 'setattr', 'delattr', 'builtins'
    )

# ============================================
# MODEL CONFIGURATION
# ============================================
@dataclass
class ModelConfig:
    """ML model configuration"""
    model_path: str = "models/lstm_spy_model.keras"
    metadata_path: str = "models/model_metadata.json"
    scaler_path: str = "models/feature_scaler.pkl"
    lookback_period: int = 60
    
    feature_columns: tuple = (
        'close', 'volume', 'SMA_10', 'SMA_50', 'SMA_200', 'RSI',
        'MACD', 'Signal_Line', 'BB_Upper', 'BB_Lower', 'ATR', 'Log_Return'
    )

# ============================================
# TELEGRAM CONFIGURATION
# ============================================
@dataclass
class TelegramConfig:
    """Telegram bot configuration"""
    polling_timeout: int = 30
    request_timeout: int = 45
    poll_interval: float = 1.0

# ============================================
# MONITORING CONFIGURATION
# ============================================
@dataclass
class MonitoringConfig:
    """Bot monitoring and heartbeat configuration"""
    heartbeat_interval_hours: float = 4.0  # Send heartbeat every 4 hours
    enable_heartbeat: bool = True
    enable_startup_message: bool = True

# ============================================
# LOGGING CONFIGURATION
# ============================================
@dataclass
class LoggingConfig:
    """Logging configuration"""
    log_dir: str = "logs"
    max_log_size_mb: int = 10
    backup_count: int = 5
    enable_encrypted_logs: bool = True

# ============================================
# GLOBAL CONFIG INSTANCE
# ============================================
class Config:
    """Global configuration container"""
    trading = TradingConfig()
    security = SecurityConfig()
    model = ModelConfig()
    telegram = TelegramConfig()
    monitoring = MonitoringConfig()
    logging = LoggingConfig()
    
    @classmethod
    def get_env(cls, key: str, default: str = "") -> str:
        """Get environment variable with default"""
        return os.getenv(key, default)
    
    @classmethod
    def require_env(cls, key: str) -> str:
        """Get required environment variable, raise if missing"""
        value = os.getenv(key)
        if not value:
            raise ValueError(f"Required environment variable {key} is not set")
        return value

# Create global config instance
config = Config()
