#!/usr/bin/env python3
"""
Decrypt Security Logs Utility

Usage:
    python decrypt_logs.py                    # Decrypt and print to console
    python decrypt_logs.py output.txt         # Decrypt and save to file
    python decrypt_logs.py --generate-key     # Generate new encryption key
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils.encrypted_logging import decrypt_log_file, generate_key, ENCRYPTED_LOG_DIR

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--generate-key":
        generate_key()
        return
    
    # Default encrypted log file
    encrypted_file = os.path.join(ENCRYPTED_LOG_DIR, 'security.enc.log')
    
    if not os.path.exists(encrypted_file):
        print(f"❌ No encrypted log file found at: {encrypted_file}")
        print("✓ This is normal if no security events have been logged yet.")
        return
    
    output_file = sys.argv[1] if len(sys.argv) > 1 else None
    
    print(f"🔐 Decrypting: {encrypted_file}")
    print("-" * 50)
    
    entries = decrypt_log_file(encrypted_file, output_file)
    
    if not output_file:
        print("-" * 50)
        print(f"✓ Total entries: {len(entries)}")

if __name__ == "__main__":
    main()
