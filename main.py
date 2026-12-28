import os
import json
import time
import psycopg2
import urllib.request
import urllib.error
from fastapi import UploadFile, File, Form, HTTPException
from psycopg2.extras import RealDictCursor
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, Any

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

class QuestionPayload(BaseModel):
    type: str  # Chấp nhận: 'MCQ', 'TRUE_FALSE', 'SHORT_ANSWER', 'SHORT_ANSWER_OPEN', 'ESSAY'
    topic: Optional[str] = "Tổng hợp"
    content: Optional[str] = ""
    image_url: Optional[str] = None
    options_json: Optional[Any] = None
    option_images: Optional[Any] = None
    answer_json: Optional[Any] = None
    explanation: Optional[str] = ""
    explanation_image: Optional[str] = None

@app.get("/api/questions")
def get_questions():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id::text,
               type,
               topic,
               content,
               image_url AS image,
               options_json AS options,
               option_images AS "optionImages",
               answer_json AS answer,
               explanation,
               explanation_image AS "explanationImage"
        FROM questions
        ORDER BY id DESC
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows

@app.post("/api/questions")
def create_question(q: QuestionPayload):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO questions (
            type, topic, content, image_url,
            options_json, option_images, answer_json,
            explanation, explanation_image
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id::text
    """, (
        q.type,
        q.topic,
        q.content,
        q.image_url,
        json.dumps(q.options_json) if q.options_json is not None else None,
        json.dumps(q.option_images) if q.option_images is not None else None,
        json.dumps(q.answer_json) if q.answer_json is not None else None,
        q.explanation,
        q.explanation_image
    ))
    new_row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return {"id": new_row["id"], "status": "created"}

@app.put("/api/questions/{q_id}")
def update_question(q_id: str, q: QuestionPayload):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        UPDATE questions
        SET type = %s,
            topic = %s,
            content = %s,
            image_url = %s,
            options_json = %s,
            option_images = %s,
            answer_json = %s,
            explanation = %s,
            explanation_image = %s
        WHERE id::text = %s
        RETURNING id::text
    """, (
        q.type,
        q.topic,
        q.content,
        q.image_url,
        json.dumps(q.options_json) if q.options_json is not None else None,
        json.dumps(q.option_images) if q.option_images is not None else None,
        json.dumps(q.answer_json) if q.answer_json is not None else None,
        q.explanation,
        q.explanation_image,
        q_id
    ))
    updated = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    if not updated:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi")
    return {"id": updated["id"], "status": "updated"}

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

    added_categories = 0
    for cat in payload.categories:
        cat_id = str(cat.get("id") or f"cat_{int(time.time() * 1000)}")
        cur.execute("""
            INSERT INTO exam_categories (id, title, description, image_url, preset_ids_json)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                title = EXCLUDED.title,
                description = EXCLUDED.description,
                image_url = EXCLUDED.image_url,
                preset_ids_json = EXCLUDED.preset_ids_json
        """, (
            cat_id,
            cat.get("title", "Môn học"),
            cat.get("description", ""),
            cat.get("imageUrl") or cat.get("image_url") or "",
            json.dumps(cat.get("presetIds") or cat.get("preset_ids_json") or [])
        ))
        added_categories += 1

    conn.commit()
    cur.close()
    conn.close()
    return {"added_users": added_users, "added_questions": added_questions}

class PresetExamPayload(BaseModel):
    id: str | None = None
    title: str
    duration: int = 45
    description: str | None = ""
    reference_url: str | None = ""
    question_ids_json: list = []
    scoring_config_json: dict = {"mode": "equal"}
    is_default: bool = False

@app.get("/api/presets")
def get_presets():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id,
               title,
               duration,
               description,
               COALESCE(reference_url, '') AS "referenceUrl",
               question_ids_json AS "questionIds",
               scoring_config_json AS "scoringConfig",
               is_default AS "isDefault"
        FROM preset_exams
        ORDER BY id DESC
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows

@app.post("/api/presets")
def create_or_update_preset(payload: PresetExamPayload):
    conn = get_db()
    cur = conn.cursor()
    preset_id = payload.id or f"preset_{int(time.time() * 1000)}"
    cur.execute("""
        INSERT INTO preset_exams (
            id, title, duration, description, reference_url,
            question_ids_json, scoring_config_json, is_default
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (id) DO UPDATE SET
            title = EXCLUDED.title,
            duration = EXCLUDED.duration,
            description = EXCLUDED.description,
            reference_url = EXCLUDED.reference_url,
            question_ids_json = EXCLUDED.question_ids_json,
            scoring_config_json = EXCLUDED.scoring_config_json,
            is_default = EXCLUDED.is_default
        RETURNING id
    """, (
        preset_id,
        payload.title,
        payload.duration,
        payload.description or "",
        payload.reference_url or "",
        json.dumps(payload.question_ids_json or []),
        json.dumps(payload.scoring_config_json or {"mode": "equal"}),
        bool(payload.is_default)
    ))
    conn.commit()
    cur.close()
    conn.close()
    return {"id": preset_id, "status": "ok"}

@app.put("/api/presets/{preset_id}")
def update_preset(preset_id: str, payload: PresetExamPayload):
    payload.id = preset_id
    return create_or_update_preset(payload)

@app.delete("/api/presets/{preset_id}")
def delete_preset_exam(preset_id: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM preset_exams WHERE id = %s", (preset_id,))
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "deleted"}

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
SUPABASE_STORAGE_BUCKET = os.getenv("SUPABASE_STORAGE_BUCKET", "exam-images")

@app.post("/api/upload-image")
async def upload_image(
    file: UploadFile = File(...),
    folder: str = Form("questions")
):
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(
            status_code=500,
            detail="Chưa cấu hình SUPABASE_URL hoặc SUPABASE_SERVICE_ROLE_KEY trên Render"
        )

    content = await file.read()
    content_type = file.content_type or "image/jpeg"
    ext = "png" if "png" in content_type else ("webp" if "webp" in content_type else "jpg")
    safe_folder = "".join(c for c in folder if c.isalnum() or c in ("-", "_")) or "questions"
    filename = f"{safe_folder}/{int(time.time() * 1000)}_{os.urandom(4).hex()}.{ext}"

    upload_url = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_STORAGE_BUCKET}/{filename}"
    req = urllib.request.Request(
        upload_url,
        data=content,
        method="POST",
        headers={
            "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Content-Type": content_type,
            "x-upsert": "true"
        }
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            if resp.status not in (200, 201):
                raise HTTPException(status_code=500, detail=f"Supabase Storage lỗi HTTP {resp.status}")
    except urllib.error.HTTPError as e:
        err_msg = e.read().decode("utf-8", errors="ignore")
        raise HTTPException(status_code=500, detail=f"Upload Storage thất bại: {err_msg}")

    public_url = f"{SUPABASE_URL}/storage/v1/object/public/{SUPABASE_STORAGE_BUCKET}/{filename}"
    return {"url": public_url}


class SubmissionIn(BaseModel):
    id: str
    student_id: str
    student_name: str
    exam_title: str
    mode: str = "PRESET"
    submitted_at: str
    time_taken_seconds: int = 0
    total_score: float = 0.0
    items_json: list = []

@app.get("/api/submissions")
def get_submissions():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id,
               student_id AS "studentId",
               student_name AS "studentName",
               exam_title AS "examTitle",
               mode,
               submitted_at AS "submittedAt",
               time_taken_seconds AS "timeTakenSeconds",
               total_score AS "totalScore",
               items_json AS "items"
        FROM submissions
        ORDER BY created_at DESC
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows

@app.post("/api/submissions")
def create_or_update_submission(sub: SubmissionIn):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO submissions (
            id, student_id, student_name, exam_title, mode,
            submitted_at, time_taken_seconds, total_score, items_json
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (id) DO UPDATE SET
            total_score = EXCLUDED.total_score,
            items_json = EXCLUDED.items_json
        RETURNING id
    """, (
        sub.id,
        sub.student_id,
        sub.student_name,
        sub.exam_title,
        sub.mode,
        sub.submitted_at,
        sub.time_taken_seconds,
        sub.total_score,
        json.dumps(sub.items_json)
    ))
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "ok", "id": sub.id}

class MistakeUpsertPayload(BaseModel):
    student_id: str
    question_id: str
    question_json: dict
    wrong_count: int = 1
    is_mastered: bool = False
    last_wrong_at: str = ""

@app.get("/api/mistakes/{student_id}")
def get_student_mistakes(student_id: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT question_json AS question,
               wrong_count AS "wrongCount",
               is_mastered AS "isMastered",
               last_wrong_at AS "lastWrongAt"
        FROM student_mistakes
        WHERE student_id = %s
        ORDER BY updated_at DESC
    """, (student_id,))
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows

@app.post("/api/mistakes")
def upsert_student_mistake(m: MistakeUpsertPayload):
    conn = get_db()
    cur = conn.cursor()
    record_id = f"{m.student_id}_{m.question_id}"
    cur.execute("""
        INSERT INTO student_mistakes (
            id, student_id, question_id, question_json,
            wrong_count, is_mastered, last_wrong_at, updated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
        ON CONFLICT (id) DO UPDATE SET
            question_json = EXCLUDED.question_json,
            wrong_count = EXCLUDED.wrong_count,
            is_mastered = EXCLUDED.is_mastered,
            last_wrong_at = EXCLUDED.last_wrong_at,
            updated_at = NOW()
        RETURNING id
    """, (
        record_id,
        m.student_id,
        m.question_id,
        json.dumps(m.question_json),
        m.wrong_count,
        m.is_mastered,
        m.last_wrong_at
    ))
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "ok", "id": record_id}

@app.delete("/api/mistakes/{student_id}/{question_id}")
def delete_student_mistake(student_id: str, question_id: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM student_mistakes WHERE student_id = %s AND question_id = %s",
        (student_id, question_id)
    )
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "deleted"}


class CategoryPayload(BaseModel):
    id: str | None = None
    title: str
    description: str | None = ""
    image_url: str | None = ""
    preset_ids_json: list = []

@app.get("/api/categories")
def get_categories():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id,
               title,
               description,
               image_url AS "imageUrl",
               preset_ids_json AS "presetIds"
        FROM exam_categories
        ORDER BY created_at DESC
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows

@app.post("/api/categories")
def create_or_update_category(payload: CategoryPayload):
    conn = get_db()
    cur = conn.cursor()
    cat_id = payload.id or f"cat_{int(time.time() * 1000)}"
    cur.execute("""
        INSERT INTO exam_categories (id, title, description, image_url, preset_ids_json)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (id) DO UPDATE SET
            title = EXCLUDED.title,
            description = EXCLUDED.description,
            image_url = EXCLUDED.image_url,
            preset_ids_json = EXCLUDED.preset_ids_json
        RETURNING id
    """, (
        cat_id,
        payload.title,
        payload.description or "",
        payload.image_url or "",
        json.dumps(payload.preset_ids_json or [])
    ))
    conn.commit()
    cur.close()
    conn.close()
    return {"id": cat_id, "status": "ok"}

@app.put("/api/categories/{cat_id}")
def update_category(cat_id: str, payload: CategoryPayload):
    payload.id = cat_id
    return create_or_update_category(payload)

@app.delete("/api/categories/{cat_id}")
def delete_category(cat_id: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM exam_categories WHERE id = %s", (cat_id,))
    conn.commit()
    cur.close()
    conn.close()
    return {"status": "deleted", "id": cat_id}