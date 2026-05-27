import re
from difflib import get_close_matches
from collections import Counter, defaultdict

import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def build_recommendations(db, user_id):
    book_rows = db.execute("SELECT id, title, author, category FROM books ORDER BY id").fetchall()
    if not book_rows:
        return []

    rows = db.execute(
        """
        SELECT t.user_id, t.book_id, b.title, b.author, b.category
        FROM transactions t
        JOIN books b ON b.id = t.book_id
        WHERE t.status IN ('issued', 'returned')
        """
    ).fetchall()
    if not rows:
        return []

    history = defaultdict(set)
    book_meta = {row["id"]: {"title": row["title"], "author": row["author"], "category": row["category"]} for row in book_rows}
    for row in rows:
        history[row["user_id"]].add(row["book_id"])

    target_books = history.get(user_id, set())
    if not target_books:
        # New user fallback: most borrowed books
        popular = Counter([row["book_id"] for row in rows]).most_common(5)
        return [
            {
                "title": book_meta[b_id]["title"],
                "reason": "Popular among all students",
                "collaborative_score": round(float(score), 2),
                "content_score": 0.0,
                "final_score": round(float(score), 2),
            }
            for b_id, score in popular
        ]

    similarity_scores = Counter()
    for other_user, borrowed in history.items():
        if other_user == user_id:
            continue
        overlap = len(target_books.intersection(borrowed))
        if overlap > 0:
            for b_id in borrowed - target_books:
                similarity_scores[b_id] += overlap

    collaborative_rank = [b_id for b_id, _ in similarity_scores.most_common(10)]

    # Content-based fallback/boost using TF-IDF on author + category + title
    corpus = [
        f"{meta['title']} {meta['author']} {meta['category']}".lower()
        for _, meta in book_meta.items()
    ]
    ids = list(book_meta.keys())
    tfidf = TfidfVectorizer(stop_words="english")
    matrix = tfidf.fit_transform(corpus)
    id_to_idx = {book_id: idx for idx, book_id in enumerate(ids)}

    content_scores = Counter()
    if target_books:
        target_indices = [id_to_idx[b_id] for b_id in target_books if b_id in id_to_idx]
        if target_indices:
            similarities = cosine_similarity(matrix[target_indices], matrix)
            mean_sim = similarities.mean(axis=0)
            for idx, score in enumerate(mean_sim):
                b_id = ids[idx]
                if b_id not in target_books:
                    content_scores[b_id] = float(score)

    final_scores = Counter()
    for rank, b_id in enumerate(collaborative_rank):
        final_scores[b_id] += max(1.0, 6.0 - rank) * 1.6
    for b_id, score in content_scores.items():
        final_scores[b_id] += score * 4.0

    results = []
    for b_id, score in final_scores.most_common(5):
        collab_value = round(float(similarity_scores.get(b_id, 0)), 2)
        content_value = round(float(content_scores.get(b_id, 0)), 2)
        if collab_value > 0 and content_value > 0:
            reason = "Matched by similar students + similar content"
        elif collab_value > 0:
            reason = "Students with similar borrowing history liked this"
        else:
            reason = "Content similar to your previous books"
        results.append(
            {
                "title": book_meta[b_id]["title"],
                "reason": reason,
                "collaborative_score": collab_value,
                "content_score": content_value,
                "final_score": round(float(score), 2),
            }
        )
    return results


def chatbot_reply(db, message):
    text = message.lower().strip()
    books = db.execute("SELECT title, author, category FROM books").fetchall()

    if not text:
        return "Please ask something about books, authors, or categories."

    if "recommend" in text or "suggest" in text:
        popular = db.execute(
            """
            SELECT b.title, COUNT(*) AS borrow_count
            FROM transactions t
            JOIN books b ON b.id = t.book_id
            GROUP BY b.id
            ORDER BY borrow_count DESC
            LIMIT 3
            """
        ).fetchall()
        if not popular:
            return "No borrowing data yet. Try exploring categories like AI, Web, or Data Science."
        return "Top picks right now: " + ", ".join([p["title"] for p in popular])

    if "overdue" in text or "fine" in text:
        return "Books are issued for 7 days. Fine is Rs. 2 per overdue day. Return on time to avoid penalty."

    author_match = re.search(r"author\s+([a-zA-Z\s\.]+)", text)
    if author_match:
        author_name = author_match.group(1).strip()
        matches = [b["title"] for b in books if author_name in b["author"].lower()]
        if matches:
            return f"Books by {author_name.title()}: " + ", ".join(matches[:5])
        return f"I could not find books by {author_name.title()}."

    title_lookup = {book["title"].lower(): book for book in books}
    for book in books:
        if book["title"].lower() in text:
            return f"'{book['title']}' is by {book['author']} and belongs to {book['category']} category."

    # Fuzzy title matching for misspelled user queries
    close = get_close_matches(text, title_lookup.keys(), n=1, cutoff=0.55)
    if close:
        best = title_lookup[close[0]]
        return f"Did you mean '{best['title']}'? It is by {best['author']} in {best['category']}."

    categories = {b["category"].lower() for b in books}
    for cat in categories:
        if cat in text:
            cat_books = [b["title"] for b in books if b["category"].lower() == cat][:5]
            return f"Popular in {cat.title()}: " + ", ".join(cat_books)

    return "I can help with book info, authors, categories, and recommendations. Try: 'recommend books' or 'books by author ...'"


def predict_demand(db):
    rows = db.execute(
        """
        SELECT b.title, DATE(t.issue_date) AS issue_day
        FROM transactions t
        JOIN books b ON b.id = t.book_id
        ORDER BY issue_day
        """
    ).fetchall()
    if len(rows) < 3:
        return []

    df = pd.DataFrame(rows, columns=["title", "issue_day"])
    grouped = df.groupby(["title", "issue_day"]).size().reset_index(name="count")
    predictions = []

    for title in grouped["title"].unique():
        item = grouped[grouped["title"] == title]
        if len(item) < 2:
            continue
        item = item.reset_index(drop=True)
        item["day_index"] = range(len(item))
        x = item[["day_index"]]
        y = item["count"]
        model = LinearRegression()
        model.fit(x, y)
        next_day_index = [[len(item)]]
        next_count = max(0, float(model.predict(next_day_index)[0]))
        confidence = "High" if len(item) >= 4 else "Medium"
        predictions.append(
            {"title": title, "predicted_borrows": round(next_count, 2), "confidence": confidence}
        )

    predictions.sort(key=lambda r: r["predicted_borrows"], reverse=True)
    return predictions[:5]
