# Configuration settings for the application

import os

def main():
    return "Hello, World!"

class Config:
    """Configuration settings for the application."""

    ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
    DEBUG = os.getenv("DEBUG", "True") == "True"
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///default.db")
    SECRET_KEY = os.getenv("SECRET_KEY", "your-default-secret-key")

    @staticmethod
    def init_app(app):
        """Initialize the application with the given configuration."""
        pass  # Add any initialization logic if needed
