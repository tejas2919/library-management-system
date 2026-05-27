DROP TABLE IF EXISTS transactions;
DROP TABLE IF EXISTS books;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'student'))
);

CREATE TABLE books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    category TEXT NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1,
    available_quantity INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    issue_date TEXT NOT NULL,
    due_date TEXT NOT NULL,
    return_date TEXT,
    status TEXT NOT NULL CHECK(status IN ('issued', 'returned')),
    fine REAL DEFAULT 0,
    FOREIGN KEY(book_id) REFERENCES books(id),
    FOREIGN KEY(user_id) REFERENCES users(id)
);

INSERT INTO users (name, email, password_hash, role) VALUES
('Librarian Admin', 'admin@lms.com', 'admin123', 'admin'),
('Aarav Student', 'aarav@lms.com', 'student123', 'student'),
('Isha Student', 'isha@lms.com', 'student123', 'student');

INSERT INTO books (title, author, category, quantity, available_quantity) VALUES
('Introduction to Algorithms', 'Thomas H. Cormen', 'Computer Science', 5, 5),
('Deep Learning', 'Ian Goodfellow', 'Artificial Intelligence', 4, 4),
('Python Crash Course', 'Eric Matthes', 'Programming', 6, 6),
('Clean Code', 'Robert C. Martin', 'Software Engineering', 3, 3),
('Hands-On Machine Learning', 'Aurelien Geron', 'Artificial Intelligence', 4, 4),
('Operating System Concepts', 'Abraham Silberschatz', 'Computer Science', 5, 5),
('Data Science from Scratch', 'Joel Grus', 'Data Science', 4, 4),
('Database System Concepts', 'Henry F. Korth', 'Database', 5, 5);

INSERT INTO transactions (book_id, user_id, issue_date, due_date, return_date, status, fine) VALUES
(2, 2, '2026-04-20', '2026-04-27', '2026-04-29', 'returned', 4),
(5, 2, '2026-04-25', '2026-05-02', NULL, 'issued', 0),
(3, 3, '2026-04-22', '2026-04-29', '2026-04-28', 'returned', 0),
(2, 3, '2026-04-30', '2026-05-07', NULL, 'issued', 0),
(1, 2, '2026-05-01', '2026-05-08', NULL, 'issued', 0);

UPDATE books SET available_quantity = quantity - (
    SELECT COUNT(*) FROM transactions t WHERE t.book_id = books.id AND t.status = 'issued'
);
