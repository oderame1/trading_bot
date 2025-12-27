#!/usr/bin/env python3
"""
Comprehensive Bug Testing Script
Tests all bot functions and scenarios to find bugs.
"""

import sys
import os

# Add the workspace to path
sys.path.insert(0, '/Users/pro/Desktop/work space')

# Set up environment before imports
from dotenv import load_dotenv
load_dotenv('/Users/pro/Desktop/work space/.env')

import unittest
from unittest.mock import Mock, patch, MagicMock
import time

# Now import the modules we need to test
print("Loading modules for testing...")

class TestInputValidation(unittest.TestCase):
    """Test input validation functions"""
    
    def setUp(self):
        # Import here to avoid circular issues
        from trade_bot_with_commands import sanitize_input, check_rate_limit, validate_query_safety
        from trade_bot_with_commands import command_rate_limits
        self.sanitize_input = sanitize_input
        self.check_rate_limit = check_rate_limit
        self.validate_query_safety = validate_query_safety
        self.command_rate_limits = command_rate_limits
    
    def test_sanitize_none_input(self):
        """Test sanitize_input with None"""
        result = self.sanitize_input(None)
        self.assertIsNone(result)
    
    def test_sanitize_empty_string(self):
        """Test sanitize_input with empty string"""
        result = self.sanitize_input("")
        self.assertIsNone(result)
    
    def test_sanitize_normal_text(self):
        """Test sanitize_input with normal text"""
        result = self.sanitize_input("Hello world")
        self.assertEqual(result, "Hello world")
    
    def test_sanitize_control_chars(self):
        """Test sanitize_input removes control characters"""
        result = self.sanitize_input("Hello\x00world\x1f")
        self.assertNotIn("\x00", result)
        self.assertNotIn("\x1f", result)
    
    def test_sanitize_long_message(self):
        """Test sanitize_input truncates long messages"""
        long_text = "A" * 2000
        result = self.sanitize_input(long_text)
        self.assertEqual(len(result), 1000)
    
    def test_rate_limit_new_user(self):
        """Test rate limit allows new user"""
        user_id = "test_user_" + str(time.time())
        result = self.check_rate_limit(user_id)
        self.assertTrue(result)
    
    def test_rate_limit_exceeded(self):
        """Test rate limit blocks after 10 commands"""
        user_id = "test_rate_user_" + str(time.time())
        # Clear any existing rate limits for this user
        if user_id in self.command_rate_limits:
            del self.command_rate_limits[user_id]
        
        # Use 10 commands
        for i in range(10):
            self.check_rate_limit(user_id)
        
        # 11th should fail
        result = self.check_rate_limit(user_id)
        self.assertFalse(result)
    
    def test_query_safety_normal(self):
        """Test query safety with normal query"""
        is_safe, error = self.validate_query_safety("(RSI < 30) & (close > SMA_50)")
        self.assertTrue(is_safe)
        self.assertIsNone(error)
    
    def test_query_safety_blocks_exec(self):
        """Test query safety blocks exec"""
        is_safe, error = self.validate_query_safety("exec('print(1)')")
        self.assertFalse(is_safe)
        self.assertIn("exec", error.lower())
    
    def test_query_safety_blocks_import(self):
        """Test query safety blocks import"""
        is_safe, error = self.validate_query_safety("import os")
        self.assertFalse(is_safe)
        self.assertIn("import", error.lower())
    
    def test_query_safety_blocks_dunder(self):
        """Test query safety blocks __builtins__"""
        is_safe, error = self.validate_query_safety("__builtins__")
        self.assertFalse(is_safe)
        self.assertIn("__", error.lower())
    
    def test_query_safety_empty(self):
        """Test query safety with empty query"""
        is_safe, error = self.validate_query_safety("")
        self.assertFalse(is_safe)


class TestSecurityFunctions(unittest.TestCase):
    """Test security-related functions"""
    
    def setUp(self):
        from trade_bot_with_commands import mask_sensitive_data, log_security_event
        self.mask_sensitive_data = mask_sensitive_data
        self.log_security_event = log_security_event
    
    def test_mask_sensitive_data_none(self):
        """Test masking with None input"""
        result = self.mask_sensitive_data(None)
        self.assertIsNone(result)
    
    def test_mask_sensitive_data_empty(self):
        """Test masking with empty string"""
        result = self.mask_sensitive_data("")
        self.assertEqual(result, "")
    
    def test_mask_sensitive_data_normal(self):
        """Test masking with normal text (no tokens)"""
        result = self.mask_sensitive_data("This is a normal message")
        self.assertEqual(result, "This is a normal message")
    
    def test_log_security_event_doesnt_crash(self):
        """Test that log_security_event doesn't crash"""
        try:
            self.log_security_event("TEST_EVENT", "This is a test", level='info')
            self.log_security_event("TEST_WARN", "Warning test", level='warning')
            self.log_security_event("TEST_ERROR", "Error test", level='error')
        except Exception as e:
            self.fail(f"log_security_event raised exception: {e}")


class TestTradeValueLimit(unittest.TestCase):
    """Test trade value limit checking"""
    
    def setUp(self):
        from trade_bot_with_commands import check_trade_value_limit, MAX_AUTO_TRADE_VALUE, MAX_POSITION_PERCENT
        self.check_trade_value_limit = check_trade_value_limit
        self.MAX_AUTO_TRADE_VALUE = MAX_AUTO_TRADE_VALUE
        self.MAX_POSITION_PERCENT = MAX_POSITION_PERCENT
    
    def test_trade_value_limit_small_trade(self):
        """Test small trade doesn't trigger warning"""
        # This will make an API call, so we test the function structure
        needs_confirm, trade_value, msg = self.check_trade_value_limit("SPY", 1, "BUY")
        # Small trade should pass (1 share of SPY ~$500 is under $5000)
        self.assertFalse(needs_confirm)
    
    def test_trade_value_constants(self):
        """Test that constants are set correctly"""
        self.assertEqual(self.MAX_AUTO_TRADE_VALUE, 5000)
        self.assertEqual(self.MAX_POSITION_PERCENT, 0.25)


class TestCommandHandlers(unittest.TestCase):
    """Test command handler functions"""
    
    def test_handle_help_command(self):
        """Test /help command returns help text"""
        from trade_bot_with_commands import handle_help_command
        result = handle_help_command()
        self.assertIn("/status", result)
        self.assertIn("/predict", result)
        self.assertIn("/account", result)
    
    def test_handle_pause_command(self):
        """Test /pause command"""
        from trade_bot_with_commands import handle_pause_command, bot_paused
        import trade_bot_with_commands
        
        original_paused = trade_bot_with_commands.bot_paused
        result = handle_pause_command()
        self.assertIn("paused", result.lower())
        self.assertTrue(trade_bot_with_commands.bot_paused)
        
        # Restore
        trade_bot_with_commands.bot_paused = original_paused
    
    def test_handle_resume_command(self):
        """Test /resume command"""
        from trade_bot_with_commands import handle_resume_command
        import trade_bot_with_commands
        
        trade_bot_with_commands.bot_paused = True
        result = handle_resume_command()
        self.assertIn("resumed", result.lower())
        self.assertFalse(trade_bot_with_commands.bot_paused)
    
    def test_handle_status_command(self):
        """Test /status command returns status info"""
        from trade_bot_with_commands import handle_status_command
        result = handle_status_command()
        self.assertIn("Status", result)
    
    def test_handle_start_command(self):
        """Test /start command"""
        from trade_bot_with_commands import handle_start_command
        result = handle_start_command()
        self.assertIn("starting", result.lower()) or self.assertIn("running", result.lower())


class TestEncryptedLogging(unittest.TestCase):
    """Test encrypted logging functionality"""
    
    def test_import_encrypted_logging(self):
        """Test encrypted logging module imports"""
        try:
            from utils.encrypted_logging import (
                HAS_CRYPTO, 
                generate_key, 
                load_key, 
                get_fernet,
                decrypt_log_file,
                EncryptedFileHandler
            )
            self.assertTrue(HAS_CRYPTO)
        except ImportError as e:
            self.fail(f"Failed to import encrypted_logging: {e}")
    
    def test_fernet_available(self):
        """Test Fernet is available"""
        from utils.encrypted_logging import get_fernet
        fernet = get_fernet()
        self.assertIsNotNone(fernet)
    
    def test_encrypt_decrypt_roundtrip(self):
        """Test encryption and decryption works"""
        from utils.encrypted_logging import get_fernet
        fernet = get_fernet()
        
        original = "This is a test security log message"
        encrypted = fernet.encrypt(original.encode('utf-8'))
        decrypted = fernet.decrypt(encrypted).decode('utf-8')
        
        self.assertEqual(original, decrypted)


class TestStrategyAgent(unittest.TestCase):
    """Test strategy agent functions"""
    
    def test_import_strategy_agent(self):
        """Test strategy agent imports"""
        try:
            import strategy_agent
            self.assertTrue(hasattr(strategy_agent, 'analyze_message'))
            self.assertTrue(hasattr(strategy_agent, 'evaluate_strategy'))
        except ImportError as e:
            self.fail(f"Failed to import strategy_agent: {e}")
    
    def test_has_ai_providers(self):
        """Test at least one AI provider is configured"""
        import strategy_agent
        has_any = (
            strategy_agent.HAS_GENAI or 
            strategy_agent.HAS_OPENAI or 
            strategy_agent.HAS_GROQ or 
            strategy_agent.HAS_HUGGINGFACE
        )
        self.assertTrue(has_any, "No AI providers configured")


class TestEdgeCases(unittest.TestCase):
    """Test edge cases and error handling"""
    
    def test_sanitize_unicode(self):
        """Test sanitize_input with unicode"""
        from trade_bot_with_commands import sanitize_input
        result = sanitize_input("Hello 世界 🚀")
        self.assertIsNotNone(result)
        self.assertIn("世界", result)
    
    def test_sanitize_newlines_preserved(self):
        """Test sanitize_input preserves newlines"""
        from trade_bot_with_commands import sanitize_input
        result = sanitize_input("Line 1\nLine 2")
        self.assertIn("\n", result)
    
    def test_mask_with_exception_object(self):
        """Test mask_sensitive_data with exception object"""
        from trade_bot_with_commands import mask_sensitive_data
        try:
            raise ValueError("Test error")
        except ValueError as e:
            result = mask_sensitive_data(e)
            self.assertIn("Test error", result)


def run_tests():
    """Run all tests and report results"""
    print("\n" + "="*60)
    print("🧪 COMPREHENSIVE BUG TESTING")
    print("="*60 + "\n")
    
    # Create test suite
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    
    # Add all test classes
    suite.addTests(loader.loadTestsFromTestCase(TestInputValidation))
    suite.addTests(loader.loadTestsFromTestCase(TestSecurityFunctions))
    suite.addTests(loader.loadTestsFromTestCase(TestTradeValueLimit))
    suite.addTests(loader.loadTestsFromTestCase(TestCommandHandlers))
    suite.addTests(loader.loadTestsFromTestCase(TestEncryptedLogging))
    suite.addTests(loader.loadTestsFromTestCase(TestStrategyAgent))
    suite.addTests(loader.loadTestsFromTestCase(TestEdgeCases))
    
    # Run tests
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    # Summary
    print("\n" + "="*60)
    print("📊 TEST SUMMARY")
    print("="*60)
    print(f"Tests run: {result.testsRun}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")
    print(f"Skipped: {len(result.skipped)}")
    
    if result.failures:
        print("\n❌ FAILURES:")
        for test, traceback in result.failures:
            print(f"  - {test}: {traceback.split(chr(10))[0]}")
    
    if result.errors:
        print("\n💥 ERRORS:")
        for test, traceback in result.errors:
            print(f"  - {test}: {traceback.split(chr(10))[0]}")
    
    if result.wasSuccessful():
        print("\n✅ ALL TESTS PASSED!")
    else:
        print("\n⚠️ SOME TESTS FAILED - See above for details")
    
    return result


if __name__ == "__main__":
    run_tests()
