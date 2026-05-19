import os

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'super-secret-key-12345'

       # Groq AI 
    GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "your-api-key-here")
    
    # База данных
    DB_NAME = 'taskmanager_db'
    DB_USER = 'marsel'
    DB_PASSWORD = '#'  # твой пароль
    DB_HOST = 'localhost'
    DB_PORT = '5432'

