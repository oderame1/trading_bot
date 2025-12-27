"""
Heartbeat & Monitoring
=======================
Periodic health checks and status notifications.
"""

import threading
import logging
from datetime import datetime
from typing import Callable, Optional

logger = logging.getLogger('trading_bot')


class Heartbeat:
    """
    Sends periodic heartbeat messages to confirm bot is alive.
    """
    
    def __init__(self, interval_hours: float = 4.0):
        """
        Initialize heartbeat monitor.
        
        Args:
            interval_hours: Hours between heartbeat messages
        """
        self.interval_seconds = interval_hours * 3600
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._send_func: Optional[Callable[[str], None]] = None
        self._get_status_func: Optional[Callable[[], str]] = None
    
    def set_send_function(self, func: Callable[[str], None]):
        """Set the function to send heartbeat messages"""
        self._send_func = func
    
    def set_status_function(self, func: Callable[[], str]):
        """Set the function to get current bot status"""
        self._get_status_func = func
    
    def start(self):
        """Start the heartbeat thread"""
        if self._running:
            return
        
        self._running = True
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self._thread.start()
        logger.info(f"Heartbeat started (interval: {self.interval_seconds/3600:.1f}h)")
    
    def stop(self):
        """Stop the heartbeat thread"""
        self._running = False
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        logger.info("Heartbeat stopped")
    
    def _heartbeat_loop(self):
        """Main heartbeat loop"""
        while self._running and not self._stop_event.is_set():
            # Wait for interval or stop signal
            if self._stop_event.wait(timeout=self.interval_seconds):
                break
            
            # Send heartbeat
            self._send_heartbeat()
    
    def _send_heartbeat(self):
        """Send a heartbeat message"""
        try:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
            
            # Get status if available
            status_text = ""
            if self._get_status_func:
                try:
                    status_text = self._get_status_func()
                except Exception as e:
                    status_text = f"(status unavailable: {e})"
            
            message = f"💓 **Heartbeat** | {timestamp}\n{status_text}"
            
            if self._send_func:
                self._send_func(message)
                logger.debug("Heartbeat sent")
            else:
                logger.warning("No send function configured for heartbeat")
                
        except Exception as e:
            logger.error(f"Error sending heartbeat: {e}")
    
    def send_immediate(self, message: str = None):
        """Send an immediate heartbeat (e.g., on startup)"""
        try:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
            msg = message or f"✅ **Bot Started** | {timestamp}"
            
            if self._send_func:
                self._send_func(msg)
        except Exception as e:
            logger.error(f"Error sending immediate heartbeat: {e}")


class HealthChecker:
    """
    Checks bot health and reports issues.
    """
    
    def __init__(self, api=None, state=None):
        self.api = api
        self.state = state
        self.last_check_time: Optional[datetime] = None
        self.last_check_result: dict = {}
    
    def check(self) -> dict:
        """
        Perform health check.
        
        Returns:
            Dictionary with health status
        """
        result = {
            'timestamp': datetime.now().isoformat(),
            'healthy': True,
            'issues': []
        }
        
        # Check API connectivity
        if self.api:
            try:
                account = self.api.get_account()
                result['api_connected'] = True
                result['trading_blocked'] = account.trading_blocked
                result['account_blocked'] = account.account_blocked
                
                if account.trading_blocked:
                    result['healthy'] = False
                    result['issues'].append("Trading is blocked")
            except Exception as e:
                result['api_connected'] = False
                result['healthy'] = False
                result['issues'].append(f"API connection failed: {e}")
        
        # Check bot state
        if self.state:
            result['bot_running'] = self.state.running
            result['bot_paused'] = self.state.paused
            result['uptime'] = self.state.get_uptime()
            result['trade_count'] = self.state.trade_count
            
            if not self.state.running:
                result['healthy'] = False
                result['issues'].append("Bot is not running")
        
        self.last_check_time = datetime.now()
        self.last_check_result = result
        
        return result
    
    def get_status_string(self) -> str:
        """Get a formatted status string"""
        result = self.check()
        
        status = "✅ Healthy" if result['healthy'] else "⚠️ Issues Detected"
        
        lines = [f"Status: {status}"]
        
        if 'uptime' in result:
            lines.append(f"Uptime: {result['uptime']}")
        
        if 'trade_count' in result:
            lines.append(f"Trades: {result['trade_count']}")
        
        if 'api_connected' in result:
            api_status = "✅" if result['api_connected'] else "❌"
            lines.append(f"API: {api_status}")
        
        if result['issues']:
            lines.append(f"Issues: {', '.join(result['issues'])}")
        
        return "\n".join(lines)


# Convenience function
def create_heartbeat(interval_hours: float, send_func: Callable, status_func: Callable = None) -> Heartbeat:
    """Create and configure a heartbeat instance"""
    hb = Heartbeat(interval_hours)
    hb.set_send_function(send_func)
    if status_func:
        hb.set_status_function(status_func)
    return hb
