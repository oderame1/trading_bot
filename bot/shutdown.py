"""
Graceful Shutdown Handler
==========================
Handles SIGTERM, SIGINT for clean bot shutdown.
"""

import signal
import sys
import logging
import threading
from typing import Callable, Optional

logger = logging.getLogger('trading_bot')


class GracefulShutdown:
    """
    Handles graceful shutdown on SIGTERM/SIGINT.
    Ensures clean exit with proper state saving.
    """
    
    def __init__(self):
        self._shutdown_requested = threading.Event()
        self._callbacks: list[Callable] = []
        self._original_sigterm = None
        self._original_sigint = None
    
    def register(self):
        """Register signal handlers"""
        self._original_sigterm = signal.signal(signal.SIGTERM, self._handle_signal)
        self._original_sigint = signal.signal(signal.SIGINT, self._handle_signal)
        logger.info("Graceful shutdown handlers registered")
    
    def add_callback(self, callback: Callable):
        """Add a callback to run on shutdown"""
        self._callbacks.append(callback)
    
    def _handle_signal(self, signum, frame):
        """Handle shutdown signal"""
        signal_name = signal.Signals(signum).name
        logger.warning(f"Received {signal_name}, initiating graceful shutdown...")
        print(f"\n🛑 Received {signal_name}, shutting down gracefully...")
        
        self._shutdown_requested.set()
        
        # Run shutdown callbacks
        for callback in self._callbacks:
            try:
                callback()
            except Exception as e:
                logger.error(f"Error in shutdown callback: {e}")
        
        logger.info("Graceful shutdown complete")
        sys.exit(0)
    
    def is_shutdown_requested(self) -> bool:
        """Check if shutdown was requested"""
        return self._shutdown_requested.is_set()
    
    def wait(self, timeout: float = None) -> bool:
        """Wait for shutdown signal"""
        return self._shutdown_requested.wait(timeout)


class ShutdownManager:
    """
    Manages bot shutdown with proper cleanup.
    """
    
    def __init__(self, state=None, trading_engine=None, telegram_handler=None, journal=None):
        self.state = state
        self.trading_engine = trading_engine
        self.telegram_handler = telegram_handler
        self.journal = journal
        self.shutdown_handler = GracefulShutdown()
        
        # Register the main shutdown callback
        self.shutdown_handler.add_callback(self._on_shutdown)
    
    def register(self):
        """Register signal handlers"""
        self.shutdown_handler.register()
    
    def _on_shutdown(self):
        """Main shutdown procedure"""
        logger.info("Running shutdown procedures...")
        
        # 1. Set state to shutting down
        if self.state:
            self.state.request_shutdown()
            logger.info("Bot state set to shutting down")
        
        # 2. Send shutdown notification via Telegram
        if self.telegram_handler:
            try:
                self.telegram_handler.send_message("🛑 Bot shutting down (received shutdown signal)")
            except Exception as e:
                logger.error(f"Error sending shutdown notification: {e}")
        
        # 3. Cancel open orders (optional - uncomment if desired)
        # if self.trading_engine:
        #     try:
        #         self.trading_engine.cancel_all_orders()
        #     except Exception as e:
        #         logger.error(f"Error cancelling orders: {e}")
        
        # 4. Log shutdown event
        if self.journal:
            try:
                self.journal.log_event("BOT_SHUTDOWN", "Graceful shutdown completed")
            except Exception as e:
                logger.error(f"Error logging shutdown event: {e}")
        
        # 5. Wait for threads to finish (short timeout)
        if self.state:
            if self.state.main_loop_thread and self.state.main_loop_thread.is_alive():
                self.state.main_loop_thread.join(timeout=2.0)
        
        logger.info("Shutdown procedures completed")
    
    def is_shutdown_requested(self) -> bool:
        """Check if shutdown was requested"""
        return self.shutdown_handler.is_shutdown_requested()


# Global instance (created on import, registered explicitly)
shutdown_manager: Optional[ShutdownManager] = None


def setup_shutdown_handler(state=None, trading_engine=None, telegram_handler=None, journal=None):
    """
    Setup the global shutdown manager.
    Call this after initializing all bot components.
    """
    global shutdown_manager
    shutdown_manager = ShutdownManager(
        state=state,
        trading_engine=trading_engine,
        telegram_handler=telegram_handler,
        journal=journal
    )
    shutdown_manager.register()
    return shutdown_manager
