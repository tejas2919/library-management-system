# Library Management System (LMS) with AI

A simple and impressive full-stack **Library Management System** for a B.Tech AIML mini-project.

## Tech Stack

- Frontend: HTML, CSS, JavaScript, Bootstrap
- Backend: Python Flask
- Database: SQLite
- AI Features: Recommendation engine, chatbot, demand prediction

## Project Structure

```text
library/
├── backend/
│   ├── app.py
│   ├── ai_engine.py
│   └── init_db.py
├── database/
│   ├── schema.sql
│   └── lms.db (created after initialization)
├── frontend/
│   ├── static/
│   │   ├── app.js
│   │   └── style.css
│   └── templates/
│       ├── admin_dashboard.html
│       ├── base.html
│       ├── login.html
│       ├── signup.html
│       └── student_dashboard.html
└── requirements.txt
```

## Features

### Core LMS
- Admin + Student login/signup
- Add, delete, issue, return books
- Search by title, author, category
- Transaction history tracking
- Overdue detection with fine calculation
- Separate admin and student dashboards

### AI Features
- **Book Recommendations**: Collaborative filtering style logic based on borrowed history
- **AI Chat Assistant**: Basic NLP/rule-based chatbot for book queries
- **Predictive Analytics**: Linear regression to predict book demand from borrowing patterns

## Setup Instructions

1. Create and activate a virtual environment:
   - Windows (PowerShell):
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Initialize database:
   ```bash
   python backend/init_db.py
   ```

4. Run application:
   ```bash
   python backend/app.py
   ```
python backend\app.py
5. Open:
   [http://127.0.0.1:5000](http://127.0.0.1:5000)

## Demo Credentials

- Admin:
  - Email: `admin@lms.com`
  - Password: `admin123`
- Student:
  - Email: `aarav@lms.com`
  - Password: `student123`

## Notes

- New signups use secure password hashing.
- Seed users in `schema.sql` are kept simple for demonstration.
- You can extend chatbot with Hugging Face transformers later for richer NLP.
