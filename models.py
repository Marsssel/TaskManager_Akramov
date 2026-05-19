import psycopg2
from psycopg2.extras import RealDictCursor
from config import Config

def get_db():
    """Подключение к базе данных"""
    conn = psycopg2.connect(
        dbname=Config.DB_NAME,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        host=Config.DB_HOST,
        port=Config.DB_PORT
    )
    conn.autocommit = True
    return conn

def query_db(query, args=(), one=False):
    """Выполнить SELECT и вернуть результат"""
    conn = get_db()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(query, args)
    rv = cur.fetchall()
    cur.close()
    conn.close()
    return (rv[0] if rv else None) if one else rv

def execute_db(query, args=()):
    """Выполнить INSERT/UPDATE/DELETE"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(query, args)
    cur.close()
    conn.close()

def init_db():
    """Создание всех таблиц"""
    conn = get_db()
    cur = conn.cursor()
    
    # 1. Пользователи
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username VARCHAR(80) UNIQUE NOT NULL,
            email VARCHAR(120) UNIQUE NOT NULL,
            password_hash VARCHAR(200) NOT NULL,
            first_name VARCHAR(100),
            last_name VARCHAR(100),
            position VARCHAR(200),
            telegram_chat_id BIGINT,
            telegram_username VARCHAR(100),
            receive_email BOOLEAN DEFAULT TRUE,
            receive_telegram BOOLEAN DEFAULT FALSE,
            is_admin BOOLEAN DEFAULT FALSE,
            last_seen TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 2. Проекты
    cur.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            id SERIAL PRIMARY KEY,
            name VARCHAR(200) NOT NULL,
            code VARCHAR(50) UNIQUE,
            description TEXT,
            manager_id INTEGER REFERENCES users(id),
            start_date DATE,
            end_date DATE,
            status VARCHAR(50) DEFAULT 'active',
            priority INTEGER DEFAULT 2,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_by INTEGER REFERENCES users(id),
            is_active BOOLEAN DEFAULT TRUE
        )
    """)
    
    # 3. Участники проектов
    cur.execute("""
        CREATE TABLE IF NOT EXISTS project_members (
            project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
            user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
            role VARCHAR(50) DEFAULT 'member',
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (project_id, user_id)
        )
    """)
    
    # 4. Задачи
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id SERIAL PRIMARY KEY,
            code VARCHAR(50) UNIQUE,
            title VARCHAR(500) NOT NULL,
            description TEXT,
            project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
            parent_task_id INTEGER REFERENCES tasks(id),
            created_by INTEGER REFERENCES users(id),
            assigned_to INTEGER REFERENCES users(id),
            deadline TIMESTAMP,
            priority INTEGER DEFAULT 2,
            status VARCHAR(50) DEFAULT 'new',
            progress INTEGER DEFAULT 0,
            estimated_hours DECIMAL(8,2),
            actual_hours DECIMAL(8,2),
            start_date TIMESTAMP,
            completed_date TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP,
            is_active BOOLEAN DEFAULT TRUE
        )
    """)
    
    # 5. Наблюдатели задач
    cur.execute("""
        CREATE TABLE IF NOT EXISTS task_observers (
            task_id INTEGER REFERENCES tasks(id) ON DELETE CASCADE,
            user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
            assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (task_id, user_id)
        )
    """)
    
    # 6. Комментарии
    cur.execute("""
        CREATE TABLE IF NOT EXISTS comments (
            id SERIAL PRIMARY KEY,
            task_id INTEGER REFERENCES tasks(id) ON DELETE CASCADE,
            author_id INTEGER REFERENCES users(id),
            content TEXT NOT NULL,
            parent_id INTEGER REFERENCES comments(id),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP
        )
    """)
    
    # 7. Чек-листы
    cur.execute("""
        CREATE TABLE IF NOT EXISTS task_checklist (
            id SERIAL PRIMARY KEY,
            task_id INTEGER REFERENCES tasks(id) ON DELETE CASCADE,
            item_text VARCHAR(500) NOT NULL,
            is_completed BOOLEAN DEFAULT FALSE,
            completed_by INTEGER REFERENCES users(id),
            completed_at TIMESTAMP,
            position INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 8. История изменений
    cur.execute("""
        CREATE TABLE IF NOT EXISTS task_history (
            id SERIAL PRIMARY KEY,
            task_id INTEGER REFERENCES tasks(id) ON DELETE CASCADE,
            user_id INTEGER REFERENCES users(id),
            field_name VARCHAR(100),
            old_value TEXT,
            new_value TEXT,
            changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 9. Уведомления
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id SERIAL PRIMARY KEY,
            user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
            type VARCHAR(50) NOT NULL,
            title VARCHAR(500) NOT NULL,
            message TEXT NOT NULL,
            link VARCHAR(1000),
            is_read BOOLEAN DEFAULT FALSE,
            read_at TIMESTAMP,
            is_sent_email BOOLEAN DEFAULT FALSE,
            is_sent_telegram BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    #10. Права
    cur.execute("""
        CREATE TABLE IF NOT EXISTS user_permissions (
            id SERIAL PRIMARY KEY,
            user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
            can_create_projects BOOLEAN DEFAULT TRUE,
            can_create_tasks BOOLEAN DEFAULT TRUE,
            can_assign_tasks BOOLEAN DEFAULT TRUE,
            is_blocked BOOLEAN DEFAULT FALSE,
            updated_by INTEGER REFERENCES users(id),
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id)
        )
    """)

    
    
    # Индексы
    cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_assigned ON tasks(assigned_to)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_tasks_deadline ON tasks(deadline)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, is_read)")
    
    cur.close()
    conn.close()
    print("✅ База данных инициализирована")