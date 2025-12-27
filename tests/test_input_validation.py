"""
Unit tests for input validation functions
"""
import unittest
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from trade_bot_with_commands import sanitize_input, check_rate_limit


class TestInputValidation(unittest.TestCase):
    """Test input validation functions"""
    
    def test_sanitize_input_removes_control_chars(self):
        """Test that control characters are removed"""
        text = "Hello\x00World\x01Test"
        result = sanitize_input(text)
        self.assertNotIn('\x00', result)
        self.assertNotIn('\x01', result)
    
    def test_sanitize_input_limits_length(self):
        """Test that input is limited to MAX_MESSAGE_LENGTH"""
        long_text = "A" * 2000
        result = sanitize_input(long_text)
        self.assertLessEqual(len(result), 1000, "Should limit to 1000 characters")
    
    def test_sanitize_input_preserves_valid_text(self):
        """Test that valid text is preserved"""
        text = "Hello World 123"
        result = sanitize_input(text)
        self.assertEqual(result, text, "Should preserve valid text")
    
    def test_sanitize_input_handles_none(self):
        """Test that None input returns None"""
        result = sanitize_input(None)
        self.assertIsNone(result, "Should return None for None input")
    
    def test_sanitize_input_handles_empty_string(self):
        """Test that empty string returns None"""
        result = sanitize_input("")
        self.assertIsNone(result, "Should return None for empty string")
    
    def test_rate_limit_allows_under_limit(self):
        """Test that rate limit allows requests under limit"""
        user_id = "test_user_123"
        
        # Clear any existing rate limit data
        import trade_bot_with_commands
        if user_id in trade_bot_with_commands.command_rate_limits:
            del trade_bot_with_commands.command_rate_limits[user_id]
        
        # Should allow first request
        result = check_rate_limit(user_id)
        self.assertTrue(result, "Should allow request under limit")
    
    def test_rate_limit_blocks_over_limit(self):
        """Test that rate limit blocks requests over limit"""
        user_id = "test_user_456"
        
        import trade_bot_with_commands
        import time
        
        # Clear existing data
        if user_id in trade_bot_with_commands.command_rate_limits:
            del trade_bot_with_commands.command_rate_limits[user_id]
        
        # Add 10 commands (at limit)
        now = time.time()
        trade_bot_with_commands.command_rate_limits[user_id] = [now - i for i in range(10)]
        
        # Should block 11th request
        result = check_rate_limit(user_id)
        self.assertFalse(result, "Should block request over limit")


if __name__ == '__main__':
    unittest.main()



