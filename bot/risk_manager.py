"""
Risk Manager
=============
Handles position sizing, loss limits, and trade validation.
"""

import logging
from typing import Tuple, Optional
from datetime import datetime, date

logger = logging.getLogger('trading_bot')


class RiskManager:
    """
    Risk management for trading operations.
    Implements Kelly Criterion sizing, daily loss limits, and trade validation.
    """
    
    def __init__(self, api, config):
        """
        Initialize risk manager.
        
        Args:
            api: Alpaca API client
            config: Trading configuration from config.py
        """
        self.api = api
        self.config = config
        self.daily_start_equity: Optional[float] = None
        self.daily_start_date: Optional[date] = None
    
    def check_daily_loss_limit(self) -> bool:
        """
        Check if daily loss exceeds kill-switch threshold.
        
        Returns:
            True if trading should be stopped for the day
        """
        try:
            account = self.api.get_account()
            current_equity = float(account.equity)
            current_date = date.today()
            
            # Reset daily tracking if it's a new day
            if self.daily_start_date != current_date:
                self.daily_start_equity = current_equity
                self.daily_start_date = current_date
                logger.info(f"New trading day. Starting equity: ${self.daily_start_equity:.2f}")
                return False
            
            # Calculate daily loss percentage
            if self.daily_start_equity is None:
                self.daily_start_equity = current_equity
                self.daily_start_date = current_date
                return False
            
            daily_loss_pct = (self.daily_start_equity - current_equity) / self.daily_start_equity
            
            # Kill-switch
            if daily_loss_pct >= self.config.daily_loss_limit:
                logger.warning(
                    f"DAILY LOSS KILL-SWITCH: {daily_loss_pct:.2%} loss "
                    f"(limit: {self.config.daily_loss_limit:.0%})"
                )
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error checking daily loss limit: {e}")
            return False
    
    def calculate_position_size(self, confidence: float, equity: float, price: float) -> int:
        """
        Calculate position size using Fractional Kelly Criterion.
        
        Args:
            confidence: Model confidence/probability (0-1)
            equity: Total account equity
            price: Current stock price
        
        Returns:
            Number of shares to trade (0 if no trade should be made)
        """
        # Minimum confidence check
        if confidence < self.config.min_confidence_threshold:
            return 0
        
        # Win rate estimate from confidence
        win_rate = confidence
        loss_rate = 1 - win_rate
        
        # Assumed win/loss ratio (risk-reward)
        win_loss_ratio = self.config.default_take_profit_pct / self.config.default_stop_loss_pct
        
        # Kelly formula: f = (p * b - q) / b
        # where p = win rate, q = loss rate, b = win/loss ratio
        if win_loss_ratio <= 0:
            return 0
        
        kelly_fraction = (win_rate * win_loss_ratio - loss_rate) / win_loss_ratio
        
        if kelly_fraction <= 0:
            return 0
        
        # Apply fractional Kelly
        adjusted_kelly = kelly_fraction * self.config.kelly_fraction
        
        # Clamp to min/max
        adjusted_kelly = max(self.config.min_kelly_fraction, 
                            min(self.config.max_kelly_fraction, adjusted_kelly))
        
        # Calculate position value and shares
        position_value = equity * adjusted_kelly
        shares = int(position_value / price)
        
        return max(0, shares)
    
    def check_trade_value_limit(self, symbol: str, qty: int, action: str) -> Tuple[bool, float, Optional[str]]:
        """
        Check if trade value exceeds auto-trade limit.
        
        Args:
            symbol: Stock symbol
            qty: Number of shares
            action: BUY or SELL
        
        Returns:
            (needs_confirmation, trade_value, warning_message)
        """
        try:
            # Get current price
            latest_trade = self.api.get_latest_trade(symbol)
            current_price = float(latest_trade.price)
            trade_value = current_price * qty
            
            # Get account equity
            account = self.api.get_account()
            equity = float(account.equity)
            position_percent = trade_value / equity if equity > 0 else 1.0
            
            # Check thresholds
            if trade_value > self.config.max_auto_trade_value:
                msg = f"⚠️ Large trade: ${trade_value:.2f} ({position_percent:.1%} of portfolio)"
                logger.info(f"Large trade flagged: {action} {qty} {symbol} @ ${current_price:.2f}")
                return True, trade_value, msg
            
            if position_percent > self.config.max_position_percent:
                msg = f"⚠️ Large position: {position_percent:.1%} (limit: {self.config.max_position_percent:.0%})"
                logger.info(f"Large position flagged: {action} {qty} {symbol}")
                return True, trade_value, msg
            
            return False, trade_value, None
            
        except Exception as e:
            logger.warning(f"Trade value check error: {e}")
            return False, 0, None
    
    def validate_buy_order(self, symbol: str, qty: int) -> Tuple[bool, str]:
        """
        Validate a buy order before execution.
        
        Returns:
            (is_valid, error_message)
        """
        try:
            # Check if position already exists
            try:
                existing_pos = self.api.get_position(symbol)
                if existing_pos and float(existing_pos.qty) > 0:
                    return False, f"Position already exists ({existing_pos.qty} shares)"
            except Exception:
                pass  # No position exists
            
            # Check buying power
            account = self.api.get_account()
            buying_power = float(account.buying_power)
            
            latest_trade = self.api.get_latest_trade(symbol)
            required_funds = float(latest_trade.price) * qty * 1.01  # 1% buffer
            
            if required_funds > buying_power:
                return False, f"Insufficient buying power (need ${required_funds:.2f}, have ${buying_power:.2f})"
            
            # Check quantity is positive
            if qty <= 0:
                return False, f"Invalid quantity: {qty}"
            
            return True, ""
            
        except Exception as e:
            logger.error(f"Order validation error: {e}")
            return False, str(e)
    
    def get_risk_status(self) -> dict:
        """Get current risk status for display"""
        try:
            account = self.api.get_account()
            current_equity = float(account.equity)
            
            daily_pnl = 0.0
            daily_pnl_pct = 0.0
            if self.daily_start_equity:
                daily_pnl = current_equity - self.daily_start_equity
                daily_pnl_pct = daily_pnl / self.daily_start_equity
            
            return {
                'equity': current_equity,
                'daily_pnl': daily_pnl,
                'daily_pnl_pct': daily_pnl_pct,
                'daily_limit': self.config.daily_loss_limit,
                'kill_switch_active': daily_pnl_pct <= -self.config.daily_loss_limit
            }
        except Exception as e:
            logger.error(f"Error getting risk status: {e}")
            return {}
