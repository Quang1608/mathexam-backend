from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import psycopg2
from psycopg2.extras import RealDictCursor
import json

app = FastAPI()

# Cho phép trang web (Frontend) gọi được vào Backend này
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# DÁN ĐƯỜNG LINK DATABASE CỦA BẠN Ở CHẶNG 1 VÀO ĐÂY:
DATABASE_URL = "postgresql://postgres:meomeovadhauchuche@db.cfihhjjqqwktggfuhxbs.supabase.co:5432/postgres"

def get_db():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)

# Khuôn mẫu dữ liệu nhận từ Frontend
class LoginRequest(BaseModel):
    username: str
    password: str

class QuestionCreate(BaseModel):
    type: str
    topic: str
    content: str
    image_url: str | None = None
    options_json: dict | None = None
    answer_json: dict
    explanation: str

# 1. API Đăng nhập
@app.post("/api/login")
def login(data: LoginRequest):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, username, full_name, role FROM users WHERE username = %s AND password = %s", 
                (data.username, data.password))
    user = cur.fetchone()
    cur.close()
    conn.close()
    if not user:
        raise HTTPException(status_code=401, detail="Sai tài khoản hoặc mật khẩu")
    return user

# 2. API Lấy danh sách câu hỏi (Tự động giấu đáp án nếu là học sinh)
@app.get("/api/questions")
def get_questions(role: str = "student"):
    conn = get_db()
    cur = conn.cursor()
    if role == "admin":
        cur.execute("SELECT * FROM questions ORDER BY id DESC")
    else:
        # Không lấy cột answer_json để học sinh không xem trộm được bằng F12!
        cur.execute("SELECT id, type, topic, content, image_url, options_json FROM questions ORDER BY id DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows

# 3. API Thêm câu hỏi mới (Dành cho Admin)
@app.post("/api/questions")
def create_question(q: QuestionCreate):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO questions (type, topic, content, image_url, options_json, answer_json, explanation)
           VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (q.type, q.topic, q.content, q.image_url, json.dumps(q.options_json), json.dumps(q.answer_json), q.explanation)
    )
    new_id = cur.fetchone()['id']
    conn.commit()
    cur.close()
    conn.close()
    return {"message": "Đã lưu thành công!", "id": new_id}