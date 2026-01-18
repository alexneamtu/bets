import logging
import sys
from pythonjsonlogger import jsonlogger

def setup_logging(log_level: str = "INFO") -> logging.Logger:
    """Configure structured logging."""
    logger = logging.getLogger()

    # Clear existing handlers
    logger.handlers = []

    # Console handler with JSON formatting
    console_handler = logging.StreamHandler(sys.stdout)

    # We use a trick here: if log level is DEBUG, we generally want readable logs
    # But for strict JSON requirements, we might want JSON everywhere.
    # The plan suggests human-readable for DEBUG/Development.
    
    # Check if we are in a context where we want JSON (usually implied by log_level or env)
    # For this implementation, I'll stick to the plan: DEBUG -> Readable, Others -> JSON
    
    if log_level == "DEBUG":
        # Human-readable format for development
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
    else:
        # JSON format for production
        formatter = jsonlogger.JsonFormatter(
            '%(timestamp)s %(level)s %(name)s %(message)s'
        )

    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    logger.setLevel(getattr(logging, log_level.upper()))

    return logger
