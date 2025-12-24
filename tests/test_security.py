import unittest
import logging
from utils import security

class TestSecurityHelper(unittest.TestCase):
    def test_log_security_event_info(self):
        # Ensure callable and doesn't raise
        security.log_security_event('TEST_EVENT', 'This is a test', level='info')

    def test_log_security_event_levels(self):
        security.log_security_event('TEST_WARN', 'This is a warning', level='warning')
        security.log_security_event('TEST_ERR', 'This is an error', level='error')

if __name__ == '__main__':
    unittest.main()
