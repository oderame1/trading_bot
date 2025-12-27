"""
Trading Engine
===============
Core trading logic and order execution.
"""

import logging
from typing import Optional, Tuple, Dict, Any
from datetime import datetime

logger = logging.getLogger('trading_bot')


class TradingEngine:
    """
    Core trading engine for executing orders and managing positions.
    """
    
    def __init__(self, api, config, risk_manager, journal=None):
        """
        Initialize trading engine.
        
        Args:
            api: Alpaca API client
            config: Trading configuration
            risk_manager: RiskManager instance
            journal: TradeJournal instance (optional)
        """
        self.api = api
        self.config = config
        self.risk_manager = risk_manager
        self.journal = journal
    
    def execute_buy(self, symbol: str, qty: int, 
                    stop_loss_pct: float = None, 
                    take_profit_pct: float = None,
                    strategy: str = "AI",
                    confidence: float = 0.0) -> Tuple[bool, str, Optional[str]]:
        """
        Execute a buy order with optional bracket orders.
        
        Args:
            symbol: Stock symbol
            qty: Number of shares
            stop_loss_pct: Stop loss percentage (e.g., 0.01 for 1%)
            take_profit_pct: Take profit percentage
            strategy: Strategy name for logging
            confidence: AI confidence for logging
        
        Returns:
            (success, message, order_id)
        """
        try:
            # Validate order first
            is_valid, error = self.risk_manager.validate_buy_order(symbol, qty)
            if not is_valid:
                return False, f"Order validation failed: {error}", None
            
            # Get current price
            latest_trade = self.api.get_latest_trade(symbol)
            current_price = float(latest_trade.price)
            
            # Calculate stop loss and take profit prices
            sl_pct = stop_loss_pct or self.config.default_stop_loss_pct
            tp_pct = take_profit_pct or self.config.default_take_profit_pct
            
            sl_price = round(current_price * (1 - sl_pct), 2)
            tp_price = round(current_price * (1 + tp_pct), 2)
            
            # Try bracket order first
            try:
                order = self.api.submit_order(
                    symbol=symbol,
                    qty=qty,
                    side='buy',
                    type='market',
                    time_in_force='gtc',
                    order_class='bracket',
                    stop_loss={'stop_price': sl_price},
                    take_profit={'limit_price': tp_price}
                )
                order_type = "Bracket"
            except Exception as bracket_error:
                # Fallback to simple market order
                logger.warning(f"Bracket order failed, using simple order: {bracket_error}")
                order = self.api.submit_order(
                    symbol=symbol,
                    qty=qty,
                    side='buy',
                    type='market',
                    time_in_force='gtc'
                )
                order_type = "Simple"
            
            order_id = order.id
            
            # Log to journal
            if self.journal:
                self.journal.log_trade(
                    symbol=symbol, action="BUY", quantity=qty, price=current_price,
                    order_id=order_id, strategy=strategy, confidence=confidence,
                    stop_loss=sl_price if order_type == "Bracket" else None,
                    take_profit=tp_price if order_type == "Bracket" else None
                )
            
            msg = (f"✅ BUY {qty} {symbol} @ ${current_price:.2f}\n"
                   f"Order: {order_type} | ID: {order_id[:8]}...")
            
            if order_type == "Bracket":
                msg += f"\nSL: ${sl_price:.2f} | TP: ${tp_price:.2f}"
            
            logger.info(f"BUY executed: {qty} {symbol} @ ${current_price:.2f} ({order_type})")
            
            return True, msg, order_id
            
        except Exception as e:
            logger.error(f"Buy order failed: {e}")
            return False, f"❌ Order failed: {e}", None
    
    def execute_sell(self, symbol: str, qty: int = None,
                     strategy: str = "AI") -> Tuple[bool, str, Optional[str]]:
        """
        Execute a sell order (close position).
        
        Args:
            symbol: Stock symbol
            qty: Number of shares (if None, closes entire position)
            strategy: Strategy name for logging
        
        Returns:
            (success, message, order_id)
        """
        try:
            # Get current position
            position = self.api.get_position(symbol)
            pos_qty = int(position.qty)
            
            if qty is None:
                qty = pos_qty
            
            if qty > pos_qty:
                return False, f"Cannot sell {qty} shares (only have {pos_qty})", None
            
            # Get current price
            latest_trade = self.api.get_latest_trade(symbol)
            current_price = float(latest_trade.price)
            
            # Submit sell order
            order = self.api.submit_order(
                symbol=symbol,
                qty=qty,
                side='sell',
                type='market',
                time_in_force='gtc'
            )
            
            order_id = order.id
            
            # Calculate P&L
            entry_price = float(position.avg_entry_price)
            pnl = (current_price - entry_price) * qty
            pnl_pct = ((current_price - entry_price) / entry_price) * 100
            
            # Log to journal
            if self.journal:
                self.journal.log_trade(
                    symbol=symbol, action="SELL", quantity=qty, price=current_price,
                    order_id=order_id, strategy=strategy, pnl=pnl
                )
            
            pnl_emoji = "📈" if pnl >= 0 else "📉"
            msg = (f"✅ SOLD {qty} {symbol} @ ${current_price:.2f}\n"
                   f"{pnl_emoji} P&L: ${pnl:.2f} ({pnl_pct:+.2f}%)")
            
            logger.info(f"SELL executed: {qty} {symbol} @ ${current_price:.2f} | P&L: ${pnl:.2f}")
            
            return True, msg, order_id
            
        except Exception as e:
            logger.error(f"Sell order failed: {e}")
            return False, f"❌ Sell failed: {e}", None
    
    def get_current_position(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Get current position for symbol"""
        try:
            pos = self.api.get_position(symbol)
            return {
                'symbol': symbol,
                'qty': int(pos.qty),
                'avg_entry_price': float(pos.avg_entry_price),
                'current_price': float(pos.current_price),
                'unrealized_pl': float(pos.unrealized_pl),
                'unrealized_plpc': float(pos.unrealized_plpc)
            }
        except Exception:
            return None
    
    def get_account_info(self) -> Dict[str, Any]:
        """Get account information"""
        try:
            account = self.api.get_account()
            return {
                'equity': float(account.equity),
                'buying_power': float(account.buying_power),
                'cash': float(account.cash),
                'portfolio_value': float(account.portfolio_value),
                'pattern_day_trader': account.pattern_day_trader,
                'trading_blocked': account.trading_blocked,
                'account_blocked': account.account_blocked
            }
        except Exception as e:
            logger.error(f"Error getting account info: {e}")
            return {}
    
    def cancel_all_orders(self) -> bool:
        """Cancel all open orders (for graceful shutdown)"""
        try:
            self.api.cancel_all_orders()
            logger.info("All open orders cancelled")
            return True
        except Exception as e:
            logger.error(f"Error cancelling orders: {e}")
            return False
