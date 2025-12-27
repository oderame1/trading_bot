"""
Encrypted Logging Module
Provides secure encrypted logging for sensitive trading bot data.

Uses Fernet symmetric encryption from the cryptography library.
Encryption key is stored separately from logs for security.
"""

import os
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime
import base64

# Check if cryptography is available
try:
    from cryptography.fernet import Fernet
    HAS_CRYPTO = True
except ImportError:
    HAS_CRYPTO = False
    print("⚠ cryptography library not installed. Install with: pip install cryptography")
    print("⚠ Encrypted logging will be disabled.")

# Key file location (should be protected with file permissions)
KEY_FILE = os.path.join(os.path.dirname(__file__), '..', '.encryption_key')
ENCRYPTED_LOG_DIR = os.path.join(os.path.dirname(__file__), '..', 'logs', 'encrypted')


def generate_key():
    """Generate a new encryption key and save it securely."""
    if not HAS_CRYPTO:
        print("❌ Cannot generate key: cryptography library not installed")
        return None
    
    key = Fernet.generate_key()
    key_path = os.path.abspath(KEY_FILE)
    
    # Save key with restricted permissions
    with open(key_path, 'wb') as f:
        f.write(key)
    
    # Set file permissions to owner-only (chmod 600)
    os.chmod(key_path, 0o600)
    
    print(f"✓ Encryption key generated and saved to: {key_path}")
    print("⚠ IMPORTANT: Back up this key file securely. Without it, encrypted logs cannot be read!")
    
    return key


def load_key():
    """Load the encryption key from file, or generate if not exists."""
    if not HAS_CRYPTO:
        return None
    
    key_path = os.path.abspath(KEY_FILE)
    
    if os.path.exists(key_path):
        with open(key_path, 'rb') as f:
            return f.read()
    else:
        print("🔐 No encryption key found. Generating new key...")
        return generate_key()


def get_fernet():
    """Get a Fernet instance for encryption/decryption."""
    if not HAS_CRYPTO:
        return None
    
    key = load_key()
    if key:
        return Fernet(key)
    return None


class EncryptedFileHandler(logging.Handler):
    """
    A logging handler that encrypts log messages before writing to file.
    Each log entry is encrypted individually for security.
    """
    
    def __init__(self, filename, max_bytes=10*1024*1024, backup_count=5):
        super().__init__()
        self.filename = filename
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self.fernet = get_fernet()
        
        # Create log directory if needed
        log_dir = os.path.dirname(filename)
        if log_dir and not os.path.exists(log_dir):
            os.makedirs(log_dir, exist_ok=True)
        
        # Initialize file
        if not os.path.exists(filename):
            with open(filename, 'w') as f:
                f.write("")
    
    def emit(self, record):
        """Encrypt and write the log record."""
        if not self.fernet:
            # Fallback to plaintext if encryption not available
            return
        
        try:
            # Format the log message
            msg = self.format(record)
            
            # Add timestamp for sorting when decrypting
            timestamp = datetime.now().isoformat()
            full_msg = f"[{timestamp}] {msg}"
            
            # Encrypt the message
            encrypted = self.fernet.encrypt(full_msg.encode('utf-8'))
            
            # Write to file (base64 encoded, one entry per line)
            with open(self.filename, 'a') as f:
                f.write(encrypted.decode('utf-8') + '\n')
            
            # Check if rotation needed
            self._rotate_if_needed()
            
        except Exception as e:
            # Don't let logging errors crash the bot
            print(f"⚠ Encrypted logging error: {e}")
    
    def _rotate_if_needed(self):
        """Rotate log file if it exceeds max size."""
        try:
            if os.path.getsize(self.filename) > self.max_bytes:
                # Rotate files
                for i in range(self.backup_count - 1, 0, -1):
                    src = f"{self.filename}.{i}"
                    dst = f"{self.filename}.{i + 1}"
                    if os.path.exists(src):
                        if os.path.exists(dst):
                            os.remove(dst)
                        os.rename(src, dst)
                
                # Rename current file
                if os.path.exists(self.filename):
                    os.rename(self.filename, f"{self.filename}.1")
                
                # Create new file
                with open(self.filename, 'w') as f:
                    f.write("")
        except Exception as e:
            print(f"⚠ Log rotation error: {e}")


def decrypt_log_file(encrypted_file, output_file=None):
    """
    Decrypt an encrypted log file.
    
    Args:
        encrypted_file: Path to encrypted log file
        output_file: Optional path to write decrypted output (prints to console if None)
    
    Returns:
        List of decrypted log entries
    """
    if not HAS_CRYPTO:
        print("❌ Cannot decrypt: cryptography library not installed")
        return []
    
    fernet = get_fernet()
    if not fernet:
        print("❌ Cannot decrypt: No encryption key found")
        return []
    
    decrypted_entries = []
    
    try:
        with open(encrypted_file, 'r') as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        decrypted = fernet.decrypt(line.encode('utf-8')).decode('utf-8')
                        decrypted_entries.append(decrypted)
                    except Exception as e:
                        decrypted_entries.append(f"[DECRYPTION ERROR: {e}]")
        
        if output_file:
            with open(output_file, 'w') as f:
                for entry in decrypted_entries:
                    f.write(entry + '\n')
            print(f"✓ Decrypted {len(decrypted_entries)} entries to: {output_file}")
        else:
            for entry in decrypted_entries:
                print(entry)
        
        return decrypted_entries
        
    except Exception as e:
        print(f"❌ Decryption failed: {e}")
        return []


def setup_encrypted_security_logging(logger_name='trading_bot'):
    """
    Add encrypted logging handler to the specified logger.
    Logs security events to an encrypted file.
    
    Returns the encrypted log file path.
    """
    if not HAS_CRYPTO:
        print("⚠ Encrypted logging disabled: cryptography library not installed")
        return None
    
    # Ensure directory exists
    os.makedirs(ENCRYPTED_LOG_DIR, exist_ok=True)
    
    encrypted_log_path = os.path.join(ENCRYPTED_LOG_DIR, 'security.enc.log')
    
    # Create encrypted handler
    handler = EncryptedFileHandler(
        encrypted_log_path,
        max_bytes=10*1024*1024,  # 10MB
        backup_count=5
    )
    
    # Use a detailed formatter
    formatter = logging.Formatter(
        '%(levelname)s - %(funcName)s:%(lineno)d - %(message)s'
    )
    handler.setFormatter(formatter)
    handler.setLevel(logging.INFO)
    
    # Add to logger
    logger = logging.getLogger(logger_name)
    logger.addHandler(handler)
    
    print(f"✓ Encrypted security logging enabled: {encrypted_log_path}")
    return encrypted_log_path


# CLI interface for decryption
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python encrypted_logging.py <encrypted_file> [output_file]")
        print("       python encrypted_logging.py --generate-key")
        sys.exit(1)
    
    if sys.argv[1] == "--generate-key":
        generate_key()
    else:
        encrypted_file = sys.argv[1]
        output_file = sys.argv[2] if len(sys.argv) > 2 else None
        decrypt_log_file(encrypted_file, output_file)
