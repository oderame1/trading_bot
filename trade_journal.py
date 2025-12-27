"""
Trade Journal - SQLite Database
================================
Stores all trades, predictions, and bot events for analysis.
"""

import sqlite3
import os
from datetime import datetime
from typing import Optional, List, Dict, Any
from dataclasses import dataclass
import json

DB_PATH = os.path.join(os.path.dirname(__file__), 'data', 'trade_journal.db')


@dataclass
class Trade:
    """Trade record"""
    id: Optional[int] = None
    timestamp: str = ""
    symbol: str = ""
    action: str = ""  # BUY, SELL
    quantity: int = 0
    price: float = 0.0
    order_id: str = ""
    strategy: str = ""  # AI, CUSTOM, MANUAL
    confidence: float = 0.0
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    status: str = "PENDING"  # PENDING, FILLED, CANCELLED, FAILED
    pnl: Optional[float] = None
    notes: str = ""


class TradeJournal:
    """Trade journal database manager"""
    
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._ensure_db_exists()
    
    def _ensure_db_exists(self):
        """Create database and tables if they don't exist"""
        db_dir = os.path.dirname(self.db_path)
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir, exist_ok=True)
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Trades table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                symbol TEXT NOT NULL,
                action TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                price REAL NOT NULL,
                order_id TEXT,
                strategy TEXT,
                confidence REAL,
                stop_loss REAL,
                take_profit REAL,
                status TEXT DEFAULT 'PENDING',
                pnl REAL,
                notes TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Predictions table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS predictions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                symbol TEXT NOT NULL,
                prediction TEXT NOT NULL,
                confidence REAL NOT NULL,
                threshold REAL,
                indicators TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Bot events table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                event_type TEXT NOT NULL,
                details TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Daily summaries table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS daily_summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT UNIQUE NOT NULL,
                starting_equity REAL,
                ending_equity REAL,
                pnl REAL,
                trades_count INTEGER,
                win_count INTEGER,
                loss_count INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def _get_connection(self) -> sqlite3.Connection:
        """Get database connection"""
        return sqlite3.connect(self.db_path)
    
    def log_trade(self, trade: Trade) -> int:
        """Log a trade to the database"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO trades (
                timestamp, symbol, action, quantity, price, order_id,
                strategy, confidence, stop_loss, take_profit, status, pnl, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            trade.timestamp or datetime.now().isoformat(),
            trade.symbol, trade.action, trade.quantity, trade.price,
            trade.order_id, trade.strategy, trade.confidence,
            trade.stop_loss, trade.take_profit, trade.status,
            trade.pnl, trade.notes
        ))
        
        trade_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return trade_id
    
    def update_trade_status(self, order_id: str, status: str, pnl: Optional[float] = None):
        """Update trade status by order ID"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        if pnl is not None:
            cursor.execute(
                'UPDATE trades SET status = ?, pnl = ? WHERE order_id = ?',
                (status, pnl, order_id)
            )
        else:
            cursor.execute(
                'UPDATE trades SET status = ? WHERE order_id = ?',
                (status, order_id)
            )
        
        conn.commit()
        conn.close()
    
    def log_prediction(self, symbol: str, prediction: str, confidence: float,
                       threshold: float = None, indicators: dict = None):
        """Log an AI prediction"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO predictions (timestamp, symbol, prediction, confidence, threshold, indicators)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            datetime.now().isoformat(), symbol, prediction, confidence,
            threshold, json.dumps(indicators) if indicators else None
        ))
        
        conn.commit()
        conn.close()
    
    def log_event(self, event_type: str, details: str = None):
        """Log a bot event"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO events (timestamp, event_type, details)
            VALUES (?, ?, ?)
        ''', (datetime.now().isoformat(), event_type, details))
        
        conn.commit()
        conn.close()
    
    def get_trades_today(self) -> List[Dict[str, Any]]:
        """Get all trades from today"""
        conn = self._get_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        today = datetime.now().strftime('%Y-%m-%d')
        cursor.execute(
            "SELECT * FROM trades WHERE date(timestamp) = ? ORDER BY timestamp DESC",
            (today,)
        )
        
        trades = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return trades
    
    def get_trade_summary(self, days: int = 7) -> Dict[str, Any]:
        """Get trade summary for the last N days"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                COUNT(*) as total_trades,
                SUM(CASE WHEN pnl > 0 THEN 1 ELSE 0 END) as winning_trades,
                SUM(CASE WHEN pnl < 0 THEN 1 ELSE 0 END) as losing_trades,
                SUM(pnl) as total_pnl,
                AVG(pnl) as avg_pnl
            FROM trades 
            WHERE timestamp >= datetime('now', ? || ' days')
            AND status = 'FILLED'
        ''', (f'-{days}',))
        
        row = cursor.fetchone()
        conn.close()
        
        return {
            'total_trades': row[0] or 0,
            'winning_trades': row[1] or 0,
            'losing_trades': row[2] or 0,
            'total_pnl': row[3] or 0.0,
            'avg_pnl': row[4] or 0.0,
            'win_rate': (row[1] / row[0] * 100) if row[0] and row[0] > 0 else 0.0
        }
    
    def save_daily_summary(self, starting_equity: float, ending_equity: float,
                           trades_count: int, win_count: int, loss_count: int):
        """Save daily trading summary"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        today = datetime.now().strftime('%Y-%m-%d')
        pnl = ending_equity - starting_equity
        
        cursor.execute('''
            INSERT OR REPLACE INTO daily_summaries 
            (date, starting_equity, ending_equity, pnl, trades_count, win_count, loss_count)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (today, starting_equity, ending_equity, pnl, trades_count, win_count, loss_count))
        
        conn.commit()
        conn.close()


# Global instance
journal = TradeJournal()


# Convenience functions
def log_trade(symbol: str, action: str, quantity: int, price: float,
              order_id: str = "", strategy: str = "AI", confidence: float = 0.0,
              stop_loss: float = None, take_profit: float = None) -> int:
    """Log a trade (convenience function)"""
    trade = Trade(
        symbol=symbol, action=action, quantity=quantity, price=price,
        order_id=order_id, strategy=strategy, confidence=confidence,
        stop_loss=stop_loss, take_profit=take_profit, status="PENDING"
    )
    return journal.log_trade(trade)


def log_prediction(symbol: str, prediction: str, confidence: float, threshold: float = None):
    """Log a prediction (convenience function)"""
    journal.log_prediction(symbol, prediction, confidence, threshold)


def log_event(event_type: str, details: str = None):
    """Log an event (convenience function)"""
    journal.log_event(event_type, details)
