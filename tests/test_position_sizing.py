"""
Unit tests for position sizing functions
"""
import unittest
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from trade_bot_with_commands import calculate_position_size


class TestPositionSizing(unittest.TestCase):
    """Test position sizing calculations"""
    
    def test_minimum_confidence_threshold(self):
        """Test that trades are rejected below 0.58 confidence"""
        equity = 10000
        price = 100
        
        # Below threshold
        result = calculate_position_size(0.50, equity, price)
        self.assertEqual(result, 0, "Should return 0 for confidence < 0.58")
        
        # At threshold
        result = calculate_position_size(0.58, equity, price)
        self.assertGreater(result, 0, "Should allow trade at threshold")
    
    def test_negative_kelly_rejects_trade(self):
        """Test that negative Kelly fraction rejects trade"""
        equity = 10000
        price = 100
        
        # Very low confidence that results in negative Kelly
        result = calculate_position_size(0.40, equity, price)
        self.assertEqual(result, 0, "Should return 0 for negative Kelly")
    
    def test_max_allocation_cap(self):
        """Test that allocation is capped at 4% of equity"""
        equity = 10000
        price = 10  # Low price to test cap
        
        # High confidence should still be capped
        result = calculate_position_size(0.95, equity, price)
        max_allocation = equity * 0.04
        max_shares = int(max_allocation / price)
        
        self.assertLessEqual(result, max_shares, "Should not exceed 4% allocation")
    
    def test_max_shares_cap(self):
        """Test that quantity is capped at 100 shares"""
        equity = 1000000  # Very high equity
        price = 10  # Low price
        
        result = calculate_position_size(0.90, equity, price)
        self.assertLessEqual(result, 100, "Should not exceed 100 shares")
    
    def test_whole_shares_only(self):
        """Test that result is always an integer"""
        equity = 10000
        price = 100
        
        result = calculate_position_size(0.70, equity, price)
        self.assertIsInstance(result, int, "Should return integer shares")
    
    def test_reasonable_position_size(self):
        """Test that position size is reasonable for normal conditions"""
        equity = 10000
        price = 100
        confidence = 0.65
        
        result = calculate_position_size(confidence, equity, price)
        
        # Should be positive
        self.assertGreater(result, 0, "Should return positive shares")
        
        # Should be reasonable (not more than 4% of equity)
        max_allocation = equity * 0.04
        max_shares = int(max_allocation / price)
        self.assertLessEqual(result, max_shares, "Should respect max allocation")


if __name__ == '__main__':
    unittest.main()



