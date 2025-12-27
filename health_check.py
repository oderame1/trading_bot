#!/usr/bin/env python3
"""
Health check endpoint for the trading bot
Can be used by monitoring systems to check bot status
"""
import json
import sys
import os
import datetime
import time

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from trade_bot_with_commands import (
        bot_running, bot_paused, trade_count, bot_start_time,
        last_trade_time, model_loaded, api
    )
    import trade_bot_with_commands
except ImportError:
    print(json.dumps({"status": "error", "message": "Cannot import bot module"}))
    sys.exit(1)


def get_health_status():
    """Get comprehensive health status of the bot"""
    try:
        # Calculate uptime
        uptime = datetime.datetime.now() - bot_start_time
        uptime_seconds = int(uptime.total_seconds())
        
        # Check API connectivity
        api_healthy = False
        try:
            account = api.get_account()
            api_healthy = True
            account_equity = float(account.equity)
        except Exception as e:
            api_healthy = False
            account_equity = None
        
        # Check model status
        model_status = "loaded" if model_loaded else "not_loaded"
        
        # Overall health
        healthy = (
            bot_running and
            api_healthy and
            model_loaded
        )
        
        status = {
            "status": "healthy" if healthy else "unhealthy",
            "timestamp": datetime.datetime.now().isoformat(),
            "bot": {
                "running": bot_running,
                "paused": bot_paused,
                "uptime_seconds": uptime_seconds,
                "uptime_human": f"{uptime_seconds // 3600}h {(uptime_seconds % 3600) // 60}m",
                "trade_count": trade_count,
                "last_trade": last_trade_time.isoformat() if last_trade_time else None
            },
            "api": {
                "healthy": api_healthy,
                "equity": account_equity
            },
            "model": {
                "loaded": model_loaded,
                "status": model_status
            }
        }
        
        return status
    except Exception as e:
        return {
            "status": "error",
            "message": str(e),
            "timestamp": datetime.datetime.now().isoformat()
        }


def get_metrics():
    """Get metrics for monitoring"""
    try:
        uptime = datetime.datetime.now() - bot_start_time
        
        metrics = {
            "uptime_seconds": int(uptime.total_seconds()),
            "trade_count": trade_count,
            "bot_running": 1 if bot_running else 0,
            "bot_paused": 1 if bot_paused else 0,
            "model_loaded": 1 if model_loaded else 0,
            "timestamp": datetime.datetime.now().isoformat()
        }
        
        # Try to get account metrics
        try:
            account = api.get_account()
            metrics["account_equity"] = float(account.equity)
            metrics["account_cash"] = float(account.cash)
            metrics["api_healthy"] = 1
        except:
            metrics["api_healthy"] = 0
        
        return metrics
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "metrics":
        # Prometheus-style metrics
        metrics = get_metrics()
        for key, value in metrics.items():
            if isinstance(value, (int, float)):
                print(f"trading_bot_{key} {value}")
    else:
        # JSON health check
        status = get_health_status()
        print(json.dumps(status, indent=2))



