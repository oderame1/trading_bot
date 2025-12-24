import logging

def log_security_event(event, details, level='info'):
    """Log security-related events consistently using the 'trading_bot' logger.

    This helper ensures security events are always recorded even if callers
    execute early in the module lifecycle. It is safe to import from multiple
    modules.
    """
    logger = logging.getLogger('trading_bot')
    msg = f"[SECURITY] {event} - {details}"
    try:
        if level == 'warning':
            logger.warning(msg)
        elif level == 'error':
            logger.error(msg)
        else:
            logger.info(msg)
    except Exception:
        # Fallback
        print(msg)
