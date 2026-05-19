import unittest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from models import query_db, execute_db, init_db

class TaskManagerTestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        init_db()
        # Очистка тестовых данных перед всеми тестами
        try:
            execute_db("DELETE FROM task_checklist WHERE task_id IN (SELECT id FROM tasks WHERE code LIKE 'TEST%')")
            execute_db("DELETE FROM comments WHERE task_id IN (SELECT id FROM tasks WHERE code LIKE 'TEST%')")
            execute_db("DELETE FROM tasks WHERE code LIKE 'TEST%'")
            execute_db("DELETE FROM projects WHERE code LIKE 'TEST%'")
        except:
            pass

    def test_01_create_project(self):
        """Создание проекта"""
        execute_db("""
            INSERT INTO projects (name, code, created_by, status)
            VALUES (%s, %s, %s, %s)
        """, ['Тестовый проект', 'TEST-PROJ-01', 1, 'active'])
        result = query_db("SELECT id FROM projects WHERE code = 'TEST-PROJ-01'", one=True)
        self.assertIsNotNone(result)

    def test_02_create_subproject(self):
        """Создание подпроекта"""
        parent = query_db("SELECT id FROM projects WHERE code = 'TEST-PROJ-01'", one=True)
        self.assertIsNotNone(parent)
        execute_db("""
            INSERT INTO projects (name, code, parent_id, created_by, status)
            VALUES (%s, %s, %s, %s, %s)
        """, ['Подпроект', 'TEST-PROJ-02', parent['id'], 1, 'active'])
        result = query_db("SELECT id FROM projects WHERE code = 'TEST-PROJ-02'", one=True)
        self.assertIsNotNone(result)

    def test_03_create_task(self):
        """Создание задачи"""
        project = query_db("SELECT id FROM projects WHERE code = 'TEST-PROJ-01'", one=True)
        self.assertIsNotNone(project)
        execute_db("""
            INSERT INTO tasks (title, code, project_id, created_by, status)
            VALUES (%s, %s, %s, %s, %s)
        """, ['Тестовая задача', 'TEST-TASK-01', project['id'], 1, 'new'])
        result = query_db("SELECT id FROM tasks WHERE code = 'TEST-TASK-01'", one=True)
        self.assertIsNotNone(result)

    def test_04_assign_executor(self):
        """Назначение исполнителя"""
        task = query_db("SELECT id FROM tasks WHERE code = 'TEST-TASK-01'", one=True)
        self.assertIsNotNone(task)
        execute_db("UPDATE tasks SET assigned_to = 1 WHERE id = %s", [task['id']])
        result = query_db("SELECT assigned_to FROM tasks WHERE id = %s", [task['id']], one=True)
        self.assertEqual(result['assigned_to'], 1)

    def test_05_change_status(self):
        """Изменение статуса задачи"""
        task = query_db("SELECT id FROM tasks WHERE code = 'TEST-TASK-01'", one=True)
        self.assertIsNotNone(task)
        execute_db("UPDATE tasks SET status = 'in_progress' WHERE id = %s", [task['id']])
        result = query_db("SELECT status FROM tasks WHERE id = %s", [task['id']], one=True)
        self.assertEqual(result['status'], 'in_progress')

    def test_06_add_checklist(self):
        """Добавление пункта чек-листа"""
        task = query_db("SELECT id FROM tasks WHERE code = 'TEST-TASK-01'", one=True)
        self.assertIsNotNone(task)
        execute_db("""
            INSERT INTO task_checklist (task_id, item_text, position)
            VALUES (%s, %s, %s)
        """, [task['id'], 'Проверить работу', 1])
        result = query_db("SELECT id FROM task_checklist WHERE task_id = %s", [task['id']], one=True)
        self.assertIsNotNone(result)

    def test_07_complete_checklist(self):
        """Отметка пункта чек-листа"""
        item = query_db("SELECT id FROM task_checklist WHERE item_text = 'Проверить работу'", one=True)
        self.assertIsNotNone(item)
        execute_db("UPDATE task_checklist SET is_completed = TRUE WHERE id = %s", [item['id']])
        result = query_db("SELECT is_completed FROM task_checklist WHERE id = %s", [item['id']], one=True)
        self.assertTrue(result['is_completed'])

    def test_08_add_comment(self):
        """Добавление комментария"""
        task = query_db("SELECT id FROM tasks WHERE code = 'TEST-TASK-01'", one=True)
        self.assertIsNotNone(task)
        execute_db("""
            INSERT INTO comments (task_id, author_id, content)
            VALUES (%s, %s, %s)
        """, [task['id'], 1, 'Тестовый комментарий'])
        result = query_db("SELECT id FROM comments WHERE content = 'Тестовый комментарий'", one=True)
        self.assertIsNotNone(result)

    def test_09_add_project_member(self):
        """Добавление участника проекта"""
        project = query_db("SELECT id FROM projects WHERE code = 'TEST-PROJ-01'", one=True)
        self.assertIsNotNone(project)
        user = query_db("SELECT id FROM users LIMIT 1", one=True)
        self.assertIsNotNone(user)
        execute_db("""
            INSERT INTO project_members (project_id, user_id, role)
            VALUES (%s, %s, %s)
            ON CONFLICT (project_id, user_id) DO NOTHING
        """, [project['id'], user['id'], 'member'])
        result = query_db("SELECT * FROM project_members WHERE project_id = %s AND user_id = %s", 
                          [project['id'], user['id']], one=True)
        self.assertIsNotNone(result)

    def test_10_create_notification(self):
        """Создание уведомления"""
        execute_db("""
            INSERT INTO notifications (user_id, type, title, message)
            VALUES (%s, %s, %s, %s)
        """, [1, 'test', 'Тест', 'Тестовое уведомление'])
        result = query_db("SELECT id FROM notifications WHERE title = 'Тест'", one=True)
        self.assertIsNotNone(result)


if __name__ == '__main__':
    unittest.main(verbosity=2)