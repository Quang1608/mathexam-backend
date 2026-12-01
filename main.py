import os
import json
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI()

# 1. Cấu hình CORS chuẩn
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 2. Bộ bắt lỗi toàn cục: Nếu Server có lỗi 500, vẫn gắn header CORS để trình duyệt đọc được lỗi thật!
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": f"Lỗi Server: {str(exc)}"},
        headers={"Access-Control-Allow-Origin": "*"},
    )

# DÁN LINK TRANSACTION POOLER (CỔNG 6543) CỦA SUPABASE VÀO ĐÂY:
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres.cfihhjjqqwktggfuhxbs:meomeovadhauchuche@aws-1-ap-southeast-1.pooler.supabase.com:6543/postgres"
)

def get_db():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor, sslmode="require")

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

@app.get("/")
def health_check():
    return {"status": "Backend MathExam đang hoạt động!"}

@app.post("/api/login")
def login(data: LoginRequest):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, username, full_name, role FROM users WHERE username = %s AND password = %s",
        (data.username, data.password)
    )
    user = cur.fetchone()
    cur.close()
    conn.close()
    if not user:
        raise HTTPException(status_code=401, detail="Sai tài khoản hoặc mật khẩu")
    return user

@app.get("/api/questions")
def get_questions(role: str = "student"):
    conn = get_db()
    cur = conn.cursor()
    if role == "admin":
        cur.execute("SELECT * FROM questions ORDER BY id DESC")
    else:
        cur.execute("SELECT id, type, topic, content, image_url, options_json FROM questions ORDER BY id DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows

@app.post("/api/questions")
def create_question(q: QuestionCreate):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO questions (type, topic, content, image_url, options_json, answer_json, explanation)
           VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (q.type, q.topic, q.content, q.image_url, json.dumps(q.options_json), json.dumps(q.answer_json), q.explanation)
    )
    new_id = cur.fetchone()["id"]
    conn.commit()
    cur.close()
    conn.close()
    return {"message": "Đã lưu thành công!", "id": new_id}