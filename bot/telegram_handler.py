"""
Telegram Handler
=================
Handles all Telegram bot communication and command processing.
"""

import logging
import requests
import time
from typing import Optional, Dict, Any, Callable

logger = logging.getLogger('trading_bot')


class TelegramHandler:
    """
    Handles Telegram bot communication.
    """
    
    def __init__(self, bot_token: str, chat_id: str, config=None):
        """
        Initialize Telegram handler.
        
        Args:
            bot_token: Telegram bot token
            chat_id: Authorized chat ID
            config: TelegramConfig instance
        """
        self.bot_token = bot_token
        self.chat_id = chat_id.strip()
        self.config = config
        self.base_url = f"https://api.telegram.org/bot{bot_token}"
        
        # Rate limiting
        self._command_timestamps: Dict[str, list] = {}
        self._max_commands_per_minute = 10
        self._max_message_length = 1000
    
    def mask_token(self, text: str) -> str:
        """Mask the bot token in error messages"""
        if self.bot_token and self.bot_token in str(text):
            return str(text).replace(self.bot_token, "[BOT_TOKEN]")
        return str(text)
    
    def send_message(self, text: str, parse_mode: str = "Markdown") -> bool:
        """
        Send a message to the configured chat.
        
        Args:
            text: Message text
            parse_mode: Telegram parse mode (Markdown, HTML)
        
        Returns:
            True if sent successfully
        """
        try:
            url = f"{self.base_url}/sendMessage"
            payload = {
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": parse_mode
            }
            
            response = requests.post(url, json=payload, timeout=10)
            
            if response.status_code == 200:
                return True
            else:
                logger.warning(f"Telegram send failed: {response.status_code}")
                return False
                
        except Exception as e:
            logger.error(f"Telegram send error: {self.mask_token(e)}")
            return False
    
    def send_photo(self, photo_path: str, caption: str = None) -> bool:
        """
        Send a photo to the configured chat.
        
        Args:
            photo_path: Path to the photo file
            caption: Optional caption
        
        Returns:
            True if sent successfully
        """
        try:
            url = f"{self.base_url}/sendPhoto"
            
            with open(photo_path, 'rb') as photo:
                files = {'photo': photo}
                data = {'chat_id': self.chat_id}
                if caption:
                    data['caption'] = caption
                    data['parse_mode'] = 'Markdown'
                
                response = requests.post(url, data=data, files=files, timeout=30)
            
            return response.status_code == 200
            
        except Exception as e:
            logger.error(f"Telegram photo error: {self.mask_token(e)}")
            return False
    
    def send_buttons(self, text: str, buttons: Dict) -> bool:
        """
        Send a message with inline keyboard buttons.
        
        Args:
            text: Message text
            buttons: Inline keyboard markup dict
        
        Returns:
            True if sent successfully
        """
        try:
            url = f"{self.base_url}/sendMessage"
            payload = {
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": "Markdown",
                "reply_markup": buttons
            }
            
            response = requests.post(url, json=payload, timeout=10)
            return response.status_code == 200
            
        except Exception as e:
            logger.error(f"Telegram buttons error: {self.mask_token(e)}")
            return False
    
    def send_photo_with_buttons(self, caption: str, photo_path: str, buttons: Dict) -> bool:
        """
        Send a photo with inline keyboard buttons.
        """
        try:
            url = f"{self.base_url}/sendPhoto"
            
            with open(photo_path, 'rb') as photo:
                files = {'photo': photo}
                data = {
                    'chat_id': self.chat_id,
                    'caption': caption,
                    'parse_mode': 'Markdown',
                    'reply_markup': str(buttons).replace("'", '"')
                }
                
                response = requests.post(url, data=data, files=files, timeout=30)
            
            return response.status_code == 200
            
        except Exception as e:
            logger.error(f"Telegram photo+buttons error: {self.mask_token(e)}")
            return False
    
    def answer_callback(self, callback_id: str, text: str = None) -> bool:
        """
        Answer a callback query (button click).
        
        Args:
            callback_id: The callback query ID
            text: Optional text to display
        
        Returns:
            True if answered successfully
        """
        try:
            url = f"{self.base_url}/answerCallbackQuery"
            payload = {"callback_query_id": callback_id}
            if text:
                payload["text"] = text
            
            response = requests.post(url, json=payload, timeout=10)
            return response.status_code == 200
            
        except Exception as e:
            logger.error(f"Telegram callback error: {self.mask_token(e)}")
            return False
    
    def get_updates(self, offset: int = None) -> Optional[Dict]:
        """
        Get updates (messages and callbacks) from Telegram.
        
        Args:
            offset: Update offset for long polling
        
        Returns:
            Updates dict or None on error
        """
        try:
            url = f"{self.base_url}/getUpdates"
            params = {
                "timeout": 30,
                "offset": offset,
                "allowed_updates": ["message", "callback_query"]
            }
            
            response = requests.get(url, params=params, timeout=45)
            response.raise_for_status()
            return response.json()
            
        except requests.exceptions.Timeout:
            return None
        except Exception as e:
            logger.error(f"Telegram updates error: {self.mask_token(e)}")
            return None
    
    def check_rate_limit(self, user_id: str) -> bool:
        """
        Check if user has exceeded rate limit.
        
        Args:
            user_id: Telegram user ID
        
        Returns:
            True if within rate limit
        """
        now = time.time()
        
        if user_id not in self._command_timestamps:
            self._command_timestamps[user_id] = []
        
        # Remove old timestamps
        self._command_timestamps[user_id] = [
            ts for ts in self._command_timestamps[user_id] if now - ts < 60
        ]
        
        if len(self._command_timestamps[user_id]) >= self._max_commands_per_minute:
            return False
        
        self._command_timestamps[user_id].append(now)
        return True
    
    def validate_sender(self, sender_id: str) -> bool:
        """
        Validate that sender is the authorized user.
        
        Args:
            sender_id: Telegram user ID from update
        
        Returns:
            True if authorized
        """
        return str(sender_id) == self.chat_id
    
    def sanitize_input(self, text: str) -> Optional[str]:
        """
        Sanitize user input.
        
        Args:
            text: Raw input text
        
        Returns:
            Sanitized text or None if invalid
        """
        if not text:
            return None
        
        # Remove control characters except newlines
        text = ''.join(
            char if char.isprintable() or char == '\n' else ' '
            for char in text
        )
        
        # Limit length
        text = text.strip()[:self._max_message_length]
        
        return text if text else None
