#!/usr/bin/env python3
"""
Comprehensive User Scenario Testing
Tests all bot features as a real user would use them.
"""

import sys
import os

sys.path.insert(0, '/Users/pro/Desktop/work space')
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'

from dotenv import load_dotenv
load_dotenv('/Users/pro/Desktop/work space/.env')

print('='*60)
print('🧪 COMPREHENSIVE USER SCENARIO TESTING')
print('='*60)

errors_found = []
tests_passed = 0

# ========================================
# TEST 1: Module Imports
# ========================================
print('\n📦 TEST 1: Module Imports')
try:
    from config import config
    from trade_journal import journal, log_event
    from bot.state import state, BotState
    from bot.shutdown import setup_shutdown_handler
    from bot.heartbeat import Heartbeat, create_heartbeat
    from bot.telegram_handler import TelegramHandler
    from bot.trading_engine import TradingEngine
    from bot.risk_manager import RiskManager
    print('  ✅ All new modules imported')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ Module import failed: {e}')
    errors_found.append(f'Module import: {e}')

# ========================================
# TEST 2: Main Bot Import
# ========================================
print('\n📦 TEST 2: Main Bot Import')
try:
    import trade_bot_with_commands as bot
    print('  ✅ Main bot module imported')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ Main bot import failed: {e}')
    errors_found.append(f'Main bot import: {e}')
    sys.exit(1)

# ========================================
# TEST 3: Command Handlers
# ========================================
print('\n🎮 TEST 3: Command Handlers')
commands_to_test = [
    ('handle_help_command', '/help', lambda r: '/status' in r),
    ('handle_status_command', '/status', lambda r: r is not None),
    ('handle_pause_command', '/pause', lambda r: 'pause' in r.lower()),
    ('handle_resume_command', '/resume', lambda r: 'resume' in r.lower()),
    ('handle_reset_command', '/reset', lambda r: r is not None),
]

for func_name, cmd_name, validator in commands_to_test:
    try:
        func = getattr(bot, func_name)
        result = func()
        if validator(result):
            print(f'  ✅ {cmd_name} command works')
            tests_passed += 1
        else:
            print(f'  ❌ {cmd_name} returned unexpected result')
            errors_found.append(f'{cmd_name}: unexpected result')
    except Exception as e:
        print(f'  ❌ {cmd_name} failed: {e}')
        errors_found.append(f'{cmd_name}: {e}')

# Test /start and /stop separately (they modify state)
try:
    start_result = bot.handle_start_command()
    print('  ✅ /start command works')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ /start failed: {e}')
    errors_found.append(f'/start: {e}')

try:
    stop_result = bot.handle_stop_command()
    assert 'stop' in stop_result.lower()
    print('  ✅ /stop command works')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ /stop failed: {e}')
    errors_found.append(f'/stop: {e}')

# ========================================
# TEST 4: Security Functions
# ========================================
print('\n🔒 TEST 4: Security Functions')

# Test sanitize_input
try:
    assert bot.sanitize_input(None) is None
    assert bot.sanitize_input('') is None
    assert bot.sanitize_input('Hello World') == 'Hello World'
    assert len(bot.sanitize_input('A' * 2000)) == 1000
    print('  ✅ sanitize_input works')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ sanitize_input failed: {e}')
    errors_found.append(f'sanitize_input: {e}')

# Test validate_query_safety
try:
    is_safe, _ = bot.validate_query_safety('(RSI < 30) & (close > SMA_50)')
    assert is_safe == True
    
    is_safe, _ = bot.validate_query_safety('exec(code)')
    assert is_safe == False
    
    is_safe, _ = bot.validate_query_safety('import os')
    assert is_safe == False
    print('  ✅ validate_query_safety works')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ validate_query_safety failed: {e}')
    errors_found.append(f'validate_query_safety: {e}')

# Test mask_sensitive_data
try:
    assert bot.mask_sensitive_data(None) is None
    assert bot.mask_sensitive_data('Normal text') == 'Normal text'
    print('  ✅ mask_sensitive_data works')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ mask_sensitive_data failed: {e}')
    errors_found.append(f'mask_sensitive_data: {e}')

# Test rate limiting
try:
    import time
    test_user = f'test_user_{time.time()}'
    for i in range(10):
        bot.check_rate_limit(test_user)
    blocked = not bot.check_rate_limit(test_user)
    assert blocked, '11th command should be rate limited'
    print('  ✅ check_rate_limit works')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ check_rate_limit failed: {e}')
    errors_found.append(f'check_rate_limit: {e}')

# ========================================
# TEST 5: Trade Value Limit
# ========================================
print('\n💰 TEST 5: Trade Value Checking')
try:
    needs_confirm, value, msg = bot.check_trade_value_limit('SPY', 1, 'BUY')
    assert isinstance(needs_confirm, bool)
    assert isinstance(value, (int, float))
    print(f'  ✅ check_trade_value_limit works (1 share: ${value:.2f})')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ check_trade_value_limit failed: {e}')
    errors_found.append(f'check_trade_value_limit: {e}')

# ========================================
# TEST 6: Config Values
# ========================================
print('\n⚙️ TEST 6: Configuration')
try:
    from config import config
    assert config.trading.symbol == 'SPY'
    assert config.trading.max_auto_trade_value == 5000
    assert config.security.max_commands_per_minute == 10
    print('  ✅ Config values correct')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ Config failed: {e}')
    errors_found.append(f'Config: {e}')

# ========================================
# TEST 7: Trade Journal
# ========================================
print('\n📔 TEST 7: Trade Journal')
try:
    from trade_journal import journal
    journal.log_event('TEST_RUN', 'Comprehensive test')
    print('  ✅ Trade journal works')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ Trade journal failed: {e}')
    errors_found.append(f'Trade journal: {e}')

# ========================================
# TEST 8: Charting
# ========================================
print('\n📊 TEST 8: Chart Generation')
try:
    import pandas as pd
    from utils.charting import generate_chart
    
    test_df = pd.DataFrame({
        'open': [100]*60,
        'high': [101]*60,
        'low': [99]*60,
        'close': [100.5]*60,
        'volume': [1000]*60,
        'SMA_50': [100]*60,
        'SMA_200': [99]*60
    })
    test_df.index = pd.date_range('2024-01-01', periods=60, freq='D')
    
    result = generate_chart(test_df, 'TEST')
    assert result is not None
    print('  ✅ Chart generation works')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ Chart generation failed: {e}')
    errors_found.append(f'Chart generation: {e}')

# ========================================
# TEST 9: Bot State
# ========================================
print('\n🔄 TEST 9: Bot State')
try:
    from bot.state import state
    initial_running = state.running
    state.running = False
    assert state.running == False
    state.running = initial_running
    
    uptime = state.get_uptime()
    assert 'h' in uptime or 'm' in uptime or 's' in uptime
    print('  ✅ Bot state works')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ Bot state failed: {e}')
    errors_found.append(f'Bot state: {e}')

# ========================================
# TEST 10: Account/Positions Commands
# ========================================
print('\n📈 TEST 10: Account & Position Commands')
try:
    account_result = bot.handle_account_command()
    assert account_result is not None
    assert 'Equity' in account_result or 'equity' in account_result.lower() or '$' in account_result
    print('  ✅ /account command works')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ /account failed: {e}')
    errors_found.append(f'/account: {e}')

try:
    positions_result = bot.handle_positions_command()
    assert positions_result is not None
    print('  ✅ /positions command works')
    tests_passed += 1
except Exception as e:
    print(f'  ❌ /positions failed: {e}')
    errors_found.append(f'/positions: {e}')

# ========================================
# SUMMARY
# ========================================
print('\n' + '='*60)
print('📊 TEST SUMMARY')
print('='*60)
print(f'Tests Passed: {tests_passed}')
print(f'Errors Found: {len(errors_found)}')

if errors_found:
    print('\n❌ ERRORS:')
    for err in errors_found:
        print(f'  - {err}')
else:
    print('\n✅ ALL TESTS PASSED!')

print('='*60)
