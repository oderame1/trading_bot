"""
Bot State Management
====================
Centralized state management replacing global variables.
"""

import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any


@dataclass
class BotState:
    """
    Centralized bot state management.
    Replaces scattered global variables with a single state object.
    Thread-safe through locks for critical operations.
    """
    
    # Bot lifecycle
    running: bool = True
    paused: bool = False
    shutting_down: bool = False
    
    # Trading state
    pending_trade_signal: Optional[Dict[str, Any]] = None
    pending_strategy_logic: Optional[str] = None
    active_strategy_text: Optional[str] = None
    custom_strategy_active: bool = False
    
    # Statistics
    trade_count: int = 0
    bot_start_time: datetime = field(default_factory=datetime.now)
    last_trade_time: Optional[datetime] = None
    last_heartbeat_time: Optional[datetime] = None
    
    # Daily tracking
    daily_start_equity: Optional[float] = None
    daily_start_date: Optional[str] = None
    
    # Thread references
    main_loop_thread: Optional[threading.Thread] = None
    telegram_listener_thread: Optional[threading.Thread] = None
    heartbeat_thread: Optional[threading.Thread] = None
    
    # Thread lock for state modifications
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    
    def reset_daily(self):
        """Reset daily tracking"""
        with self._lock:
            self.daily_start_equity = None
            self.daily_start_date = None
    
    def increment_trade_count(self):
        """Thread-safe trade count increment"""
        with self._lock:
            self.trade_count += 1
            self.last_trade_time = datetime.now()
    
    def set_pending_trade(self, trade: Optional[Dict[str, Any]]):
        """Thread-safe pending trade update"""
        with self._lock:
            self.pending_trade_signal = trade
    
    def get_pending_trade(self) -> Optional[Dict[str, Any]]:
        """Thread-safe pending trade retrieval"""
        with self._lock:
            return self.pending_trade_signal
    
    def clear_pending_trade(self):
        """Clear pending trade signal"""
        with self._lock:
            self.pending_trade_signal = None
    
    def is_main_loop_alive(self) -> bool:
        """Check if main loop thread is alive"""
        return self.main_loop_thread is not None and self.main_loop_thread.is_alive()
    
    def request_shutdown(self):
        """Request graceful shutdown"""
        with self._lock:
            self.shutting_down = True
            self.running = False
    
    def get_uptime(self) -> str:
        """Get human-readable uptime"""
        delta = datetime.now() - self.bot_start_time
        hours, remainder = divmod(int(delta.total_seconds()), 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours}h {minutes}m {seconds}s"
    
    def to_dict(self) -> Dict[str, Any]:
        """Export state as dictionary for logging/debugging"""
        return {
            'running': self.running,
            'paused': self.paused,
            'shutting_down': self.shutting_down,
            'trade_count': self.trade_count,
            'uptime': self.get_uptime(),
            'custom_strategy_active': self.custom_strategy_active,
            'has_pending_trade': self.pending_trade_signal is not None
        }


# Global state instance
state = BotState()
