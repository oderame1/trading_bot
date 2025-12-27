"""
Unit tests for risk management functions
"""
import unittest
import sys
import os
from unittest.mock import Mock, patch
import datetime

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from trade_bot_with_commands import check_daily_loss_limit


class TestRiskManagement(unittest.TestCase):
    """Test risk management functions"""
    
    @patch('trade_bot_with_commands.api')
    def test_daily_loss_kill_switch(self, mock_api):
        """Test that kill-switch activates at 2% loss"""
        # Mock account with 2.1% loss
        mock_account = Mock()
        mock_account.equity = 9800.0  # Started with 10000, lost 200 (2%)
        
        mock_api.get_account.return_value = mock_account
        
        # Set global variables
        import trade_bot_with_commands
        trade_bot_with_commands.daily_start_equity = 10000.0
        trade_bot_with_commands.daily_start_date = datetime.date.today()
        
        result = check_daily_loss_limit()
        self.assertTrue(result, "Should activate kill-switch at 2% loss")
    
    @patch('trade_bot_with_commands.api')
    def test_no_kill_switch_below_threshold(self, mock_api):
        """Test that kill-switch doesn't activate below 2%"""
        # Mock account with 1% loss
        mock_account = Mock()
        mock_account.equity = 9900.0  # Started with 10000, lost 100 (1%)
        
        mock_api.get_account.return_value = mock_account
        
        # Set global variables
        import trade_bot_with_commands
        trade_bot_with_commands.daily_start_equity = 10000.0
        trade_bot_with_commands.daily_start_date = datetime.date.today()
        
        result = check_daily_loss_limit()
        self.assertFalse(result, "Should not activate kill-switch below 2%")
    
    @patch('trade_bot_with_commands.api')
    def test_new_day_resets_tracking(self, mock_api):
        """Test that new day resets daily tracking"""
        mock_account = Mock()
        mock_account.equity = 10000.0
        
        mock_api.get_account.return_value = mock_account
        
        # Set global variables to yesterday
        import trade_bot_with_commands
        trade_bot_with_commands.daily_start_equity = None
        trade_bot_with_commands.daily_start_date = None
        
        result = check_daily_loss_limit()
        self.assertFalse(result, "Should reset on new day")
        self.assertEqual(trade_bot_with_commands.daily_start_equity, 10000.0)


if __name__ == '__main__':
    unittest.main()



