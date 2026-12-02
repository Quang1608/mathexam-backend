# --- BỔ SUNG VÀO FILE main.py TRÊN RENDER ---

class RegisterRequest(BaseModel):
    fullName: str
    username: str
    password: str

class QuestionUpdate(BaseModel):
    type: str
    topic: str
    content: str
    image_url: str | None = None
    options_json: dict | None = None
    answer_json: dict
    explanation: str

class BulkSyncRequest(BaseModel):
    users: list[dict] = []
    questions: list[dict] = []

@app.post("/api/register")
def register_student(data: RegisterRequest):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id FROM users WHERE username = %s", (data.username,))
    if cur.fetchone():
        cur.close()
        conn.close()
        raise HTTPException(status_code=400, detail="Tên đăng nhập đã tồn tại!")
    cur.execute(
        """INSERT INTO users (username, password, full_name, role)
           VALUES (%s, %s, %s, 'student') RETURNING id::text, username, full_name AS "fullName", role""",
        (data.username, data.password, data.fullName)
    )
    new_user = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return new_user

@app.put("/api/questions/{q_id}")
def update_question(q_id: str, q: QuestionUpdate):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """UPDATE questions
           SET type=%s, topic=%s, content=%s, image_url=%s, options_json=%s, answer_json=%s, explanation=%s
           WHERE id::text = %s""",
        (q.type, q.topic, q.content, q.image_url, json.dumps(q.options_json), json.dumps(q.answer_json), q.explanation, q_id)
    )
    conn.commit()
    cur.close()
    conn.close()
    return {"message": "Đã cập nhật câu hỏi trên Supabase!"}

@app.delete("/api/questions/{q_id}")
def delete_question(q_id: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM questions WHERE id::text = %s", (q_id,))
    conn.commit()
    cur.close()
    conn.close()
    return {"message": "Đã xóa câu hỏi trên Supabase!"}

# API Đẩy toàn bộ dữ liệu cũ từ LocalStorage lên Supabase một lần duy nhất
@app.post("/api/sync-bulk")
def sync_bulk_from_local(payload: BulkSyncRequest):
    conn = get_db()
    cur = conn.cursor()
    added_users = 0
    added_questions = 0

    for u in payload.users:
        uname = u.get("username")
        if not uname:
            continue
        cur.execute("SELECT id FROM users WHERE username = %s", (uname,))
        if not cur.fetchone():
            cur.execute(
                "INSERT INTO users (username, password, full_name, role) VALUES (%s, %s, %s, %s)",
                (uname, u.get("password", "123456"), u.get("fullName", uname), u.get("role", "student"))
            )
            added_users += 1

    for q in payload.questions:
        content = q.get("content", "")
        cur.execute("SELECT id FROM questions WHERE content = %s", (content,))
        if not cur.fetchone():
            cur.execute(
                """INSERT INTO questions (type, topic, content, image_url, options_json, answer_json, explanation)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (
                    q.get("type", "MCQ"),
                    q.get("topic", "Toán tổng hợp"),
                    content,
                    q.get("image"),
                    json.dumps(q.get("options")),
                    json.dumps(q.get("answer", {})),
                    q.get("explanation", "")
                )
            )
            added_questions += 1

    conn.commit()
    cur.close()
    conn.close()
    return {"added_users": added_users, "added_questions": added_questions}