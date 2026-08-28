from flask import Flask, render_template, request, jsonify
import os
import sqlite3
from datetime import datetime
from werkzeug.utils import secure_filename

from google import genai


# =========================================================
# APP SETUP
# =========================================================

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DOCUMENTS_FOLDER = os.path.join(
    BASE_DIR,
    "documents"
)

DATABASE = os.path.join(
    BASE_DIR,
    "chat_history.db"
)

os.makedirs(
    DOCUMENTS_FOLDER,
    exist_ok=True
)


# =========================================================
# GEMINI SETUP
# =========================================================

API_KEY = os.environ.get("GEMINI_API_KEY")

client = None

if API_KEY:
    client = genai.Client(
        api_key=API_KEY
    )

MODEL = "gemini-3.5-flash-lite"


# =========================================================
# DATABASE
# =========================================================

def get_db():

    connection = sqlite3.connect(
        DATABASE
    )

    connection.row_factory = sqlite3.Row

    return connection


def init_database():

    connection = get_db()

    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            source TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(chat_id) REFERENCES chats(id)
        )
    """)

    connection.commit()
    connection.close()


# =========================================================
# CHAT FUNCTIONS
# =========================================================

def create_chat(title="New Chat"):

    connection = get_db()

    now = datetime.now().isoformat()

    cursor = connection.cursor()

    cursor.execute(
        """
        INSERT INTO chats
        (title, created_at, updated_at)
        VALUES (?, ?, ?)
        """,
        (
            title,
            now,
            now
        )
    )

    chat_id = cursor.lastrowid

    connection.commit()
    connection.close()

    return chat_id


def add_message(
    chat_id,
    role,
    content,
    source=""
):

    connection = get_db()

    now = datetime.now().isoformat()

    connection.execute(
        """
        INSERT INTO messages
        (chat_id, role, content, source, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            chat_id,
            role,
            content,
            source,
            now
        )
    )

    connection.execute(
        """
        UPDATE chats
        SET updated_at = ?
        WHERE id = ?
        """,
        (
            now,
            chat_id
        )
    )

    connection.commit()
    connection.close()


def get_chat_messages(chat_id):

    connection = get_db()

    rows = connection.execute(
        """
        SELECT role, content, source, created_at
        FROM messages
        WHERE chat_id = ?
        ORDER BY id ASC
        """,
        (
            chat_id,
        )
    ).fetchall()

    connection.close()

    return rows


# =========================================================
# HOME
# =========================================================

@app.route("/")
def index():

    return render_template(
        "index.html"
    )


# =========================================================
# NEW CHAT
# =========================================================

@app.route(
    "/new-chat",
    methods=["POST"]
)
def new_chat():

    chat_id = create_chat()

    return jsonify({
        "chat_id": chat_id
    })


# =========================================================
# GET ALL CHATS
# =========================================================

@app.route("/chats")
def chats():

    connection = get_db()

    rows = connection.execute(
        """
        SELECT id, title, created_at, updated_at
        FROM chats
        ORDER BY updated_at DESC
        """
    ).fetchall()

    connection.close()

    result = []

    for row in rows:

        result.append({
            "id": row["id"],
            "title": row["title"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"]
        })

    return jsonify({
        "chats": result
    })


# =========================================================
# GET ONE CHAT
# =========================================================

@app.route(
    "/chats/<int:chat_id>"
)
def get_chat(chat_id):

    connection = get_db()

    chat = connection.execute(
        """
        SELECT id, title, created_at, updated_at
        FROM chats
        WHERE id = ?
        """,
        (
            chat_id,
        )
    ).fetchone()

    if not chat:

        connection.close()

        return jsonify({
            "error": "Chat not found."
        }), 404

    messages = connection.execute(
        """
        SELECT role, content, source, created_at
        FROM messages
        WHERE chat_id = ?
        ORDER BY id ASC
        """,
        (
            chat_id,
        )
    ).fetchall()

    connection.close()

    message_list = []

    for message in messages:

        message_list.append({
            "role": message["role"],
            "content": message["content"],
            "source": message["source"] or "",
            "created_at": message["created_at"]
        })

    return jsonify({

        "chat": {
            "id": chat["id"],
            "title": chat["title"],
            "created_at": chat["created_at"],
            "updated_at": chat["updated_at"]
        },

        "messages": message_list

    })


# =========================================================
# DELETE ONE CHAT
# =========================================================

@app.route(
    "/chats/<int:chat_id>",
    methods=["DELETE"]
)
def delete_chat(chat_id):

    connection = get_db()

    connection.execute(
        """
        DELETE FROM messages
        WHERE chat_id = ?
        """,
        (
            chat_id,
        )
    )

    connection.execute(
        """
        DELETE FROM chats
        WHERE id = ?
        """,
        (
            chat_id,
        )
    )

    connection.commit()
    connection.close()

    return jsonify({
        "message": "Chat deleted successfully."
    })


# =========================================================
# CLEAR ALL CHATS
# =========================================================

@app.route(
    "/clear-chats",
    methods=["POST"]
)
def clear_chats():

    connection = get_db()

    connection.execute(
        "DELETE FROM messages"
    )

    connection.execute(
        "DELETE FROM chats"
    )

    connection.commit()
    connection.close()

    return jsonify({
        "message": "All chats deleted successfully."
    })


# =========================================================
# CLEAN AI ANSWER
# =========================================================

def clean_answer(text):

    if not text:
        return ""

    answer = text.strip()

    # Replace common LaTeX commands with readable text.
    replacements = {

        "\\times": "×",
        "\\cdot": "·",
        "\\div": "÷",

        "\\rightarrow": "→",
        "\\leftarrow": "←",

        "\\geq": "≥",
        "\\leq": "≤",

        "\\neq": "≠",

        "\\pm": "±",

        "\\infty": "∞",

        "\\pi": "π",

        "\\alpha": "α",
        "\\beta": "β",
        "\\gamma": "γ",
        "\\delta": "δ",

        "\\Delta": "Δ",

        "\\omega": "ω",
        "\\Omega": "Ω",

        "\\theta": "θ",

        "\\lambda": "λ",

        "\\sum": "Σ",

        "\\sqrt": "√",

    }

    for old, new in replacements.items():

        answer = answer.replace(
            old,
            new
        )

    # Remove common LaTeX wrappers.
    answer = answer.replace(
        "\\(",
        ""
    )

    answer = answer.replace(
        "\\)",
        ""
    )

    answer = answer.replace(
        "\\[",
        ""
    )

    answer = answer.replace(
        "\\]",
        ""
    )

    # Remove dollar math delimiters.
    answer = answer.replace(
        "$$",
        ""
    )

    answer = answer.replace(
        "$",
        ""
    )

    # Remove LaTeX formatting braces.
    answer = answer.replace(
        "{",
        ""
    )

    answer = answer.replace(
        "}",
        ""
    )

    # Convert common commands.
    answer = answer.replace(
        "\\text",
        ""
    )

    answer = answer.replace(
        "\\mathrm",
        ""
    )

    answer = answer.replace(
        "\\mathbf",
        ""
    )

    # Remove repeated spaces.
    while "  " in answer:

        answer = answer.replace(
            "  ",
            " "
        )

    return answer.strip()


# =========================================================
# PDF TEXT EXTRACTION
# =========================================================

def extract_pdf_text(filepath):

    try:

        from pypdf import PdfReader

        reader = PdfReader(filepath)

        pages = []

        for page in reader.pages:

            try:

                text = page.extract_text()

                if text:

                    pages.append(
                        text
                    )

            except Exception:

                continue

        return "\n\n".join(
            pages
        )

    except Exception as error:

        print(
            "PDF extraction error:",
            error
        )

        return ""


# =========================================================
# SEARCH PDFs
# =========================================================

def search_pdfs(question):

    results = []

    question_words = set(
        word.lower()
        for word in question.split()
        if len(word) > 2
    )

    if not question_words:

        return results

    if not os.path.exists(
        DOCUMENTS_FOLDER
    ):

        return results

    for filename in os.listdir(
        DOCUMENTS_FOLDER
    ):

        if not filename.lower().endswith(
            ".pdf"
        ):

            continue

        filepath = os.path.join(
            DOCUMENTS_FOLDER,
            filename
        )

        text = extract_pdf_text(
            filepath
        )

        if not text:

            continue

        text_lower = text.lower()

        score = 0

        for word in question_words:

            if word in text_lower:

                score += 1

        if score > 0:

            results.append({
                "filename": filename,
                "text": text,
                "score": score
            })

    results.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return results


# =========================================================
# CREATE PDF CONTEXT
# =========================================================

def get_pdf_context(question):

    results = search_pdfs(
        question
    )

    if not results:

        return None, None

    best = results[0]

    text = best["text"]

    # Keep prompt size reasonable.
    if len(text) > 25000:

        text = text[:25000]

    return text, best["filename"]


# =========================================================
# CHAT WITH GEMINI
# =========================================================

@app.route(
    "/chat",
    methods=["POST"]
)
def chat():

    if client is None:

        return jsonify({
            "error":
            "Gemini API key is not configured."
        }), 500

    data = request.get_json()

    if not data:

        return jsonify({
            "error":
            "Invalid request."
        }), 400

    user_message = (
        data.get("message") or ""
    ).strip()

    chat_id = data.get(
        "chat_id"
    )

    if not user_message:

        return jsonify({
            "error":
            "Please enter a message."
        }), 400

    # -----------------------------------------------------
    # CREATE CHAT IF NEEDED
    # -----------------------------------------------------

    if not chat_id:

        chat_id = create_chat()

    # -----------------------------------------------------
    # CHECK CHAT
    # -----------------------------------------------------

    connection = get_db()

    existing_chat = connection.execute(
        """
        SELECT id, title
        FROM chats
        WHERE id = ?
        """,
        (
            chat_id,
        )
    ).fetchone()

    connection.close()

    if not existing_chat:

        chat_id = create_chat()

    # -----------------------------------------------------
    # SAVE USER MESSAGE
    # -----------------------------------------------------

    add_message(
        chat_id,
        "user",
        user_message
    )

    # -----------------------------------------------------
    # CONVERSATION HISTORY
    # -----------------------------------------------------

    history = get_chat_messages(
        chat_id
    )

    conversation = []

    for message in history:

        if message["role"] == "user":

            conversation.append(
                "User: " +
                message["content"]
            )

        elif message["role"] == "assistant":

            conversation.append(
                "Assistant: " +
                message["content"]
            )

    conversation_text = "\n".join(
        conversation
    )

    if len(conversation_text) > 20000:

        conversation_text = (
            conversation_text[-20000:]
        )

    # =====================================================
    # PDF FIRST
    # =====================================================

    pdf_text, pdf_filename = get_pdf_context(
        user_message
    )

    try:

        # =================================================
        # CASE 1: PDF INFORMATION FOUND
        # =================================================

        if pdf_text:

            prompt = f"""
You are My AI Study Assistant.

IMPORTANT RULE:
The student has uploaded a PDF.

The PDF MUST be preferred over general knowledge.

Answer the student's question using the PDF content below.

Do NOT invent information that is not supported by the PDF.

If the PDF does not contain enough information to answer
the question, clearly say that the PDF does not provide
enough information.

Give a clean engineering-student-friendly answer.

VERY IMPORTANT FORMATTING RULES:

- Do NOT use LaTeX.
- Do NOT use dollar signs for equations.
- Do NOT use \\(...\\), \\[...\\], or $$...$$.
- Do NOT use LaTeX commands such as \\frac, \\times, \\pi, \\sum.
- Write equations in normal plain text.
- Use simple symbols such as ×, ÷, =, ≥, ≤ where useful.
- Avoid unnecessary mathematical formatting.
- Use headings and bullet points when helpful.
- Keep the answer reasonably concise.
- If the question asks for a definition, give the definition first.

PDF SOURCE:

{pdf_text}

CONVERSATION HISTORY:

{conversation_text}

STUDENT'S LATEST QUESTION:

{user_message}
"""

            response = client.models.generate_content(
                model=MODEL,
                contents=prompt
            )

            answer = response.text or ""

            answer = clean_answer(
                answer
            )

            source = (
                "PDF-first • " +
                pdf_filename +
                " • Gemini AI"
            )

        # =================================================
        # CASE 2: PDF NOT FOUND → INTERNET FALLBACK
        # =================================================

        else:

            prompt = f"""
You are My AI Study Assistant.

The student's uploaded PDFs do not appear to contain
the information needed for this question.

Therefore, answer using your general knowledge.

If the question requires current or changing information,
use web/internet search if available.

For normal engineering academic questions, answer from
your knowledge.

VERY IMPORTANT FORMATTING RULES:

- Do NOT use LaTeX.
- Do NOT use dollar signs for equations.
- Do NOT use \\(...\\), \\[...\\], or $$...$$.
- Do NOT use LaTeX commands such as \\frac, \\times, \\pi, \\sum.
- Write equations in normal plain text.
- Use simple symbols such as ×, ÷, =, ≥, ≤ where useful.
- Use headings and bullet points when helpful.
- Keep the answer reasonably concise.
- For definitions, give the definition first.
- For numerical problems, show the steps clearly.

CONVERSATION HISTORY:

{conversation_text}

STUDENT'S LATEST QUESTION:

{user_message}
"""

            response = client.models.generate_content(
                model=MODEL,
                contents=prompt
            )

            answer = response.text or ""

            answer = clean_answer(
                answer
            )

            source = (
                "Internet/General Knowledge • Gemini AI"
            )

        # =================================================
        # EMPTY RESPONSE
        # =================================================

        if not answer:

            answer = (
                "I could not generate an answer."
            )

        # =================================================
        # SAVE ANSWER
        # =================================================

        add_message(
            chat_id,
            "assistant",
            answer,
            source
        )

        # =================================================
        # AUTO CHAT TITLE
        # =================================================

        connection = get_db()

        current_chat = connection.execute(
            """
            SELECT title
            FROM chats
            WHERE id = ?
            """,
            (
                chat_id,
            )
        ).fetchone()

        if current_chat:

            old_title = current_chat["title"]

            if old_title == "New Chat":

                title = user_message[:40]

                if len(user_message) > 40:

                    title += "..."

                connection.execute(
                    """
                    UPDATE chats
                    SET title = ?
                    WHERE id = ?
                    """,
                    (
                        title,
                        chat_id
                    )
                )

        connection.commit()
        connection.close()

        return jsonify({

            "answer": answer,

            "source": source,

            "chat_id": chat_id

        })

    except Exception as error:

        print()
        print(
            "GEMINI ERROR:"
        )
        print(
            error
        )
        print()

        return jsonify({

            "error":
            str(error)

        }), 500


# =========================================================
# LIST PDFs
# =========================================================

@app.route("/files")
def files():

    result = []

    if os.path.exists(
        DOCUMENTS_FOLDER
    ):

        for filename in os.listdir(
            DOCUMENTS_FOLDER
        ):

            filepath = os.path.join(
                DOCUMENTS_FOLDER,
                filename
            )

            if os.path.isfile(
                filepath
            ) and filename.lower().endswith(
                ".pdf"
            ):

                result.append({
                    "filename": filename
                })

    result.sort(
        key=lambda item:
        item["filename"].lower()
    )

    return jsonify({
        "files": result
    })


# =========================================================
# UPLOAD PDF
# =========================================================

@app.route(
    "/upload",
    methods=["POST"]
)
def upload():

    if "file" not in request.files:

        return jsonify({
            "error":
            "No file selected."
        }), 400

    file = request.files["file"]

    if not file.filename:

        return jsonify({
            "error":
            "No file selected."
        }), 400

    original_filename = file.filename

    if not original_filename.lower().endswith(
        ".pdf"
    ):

        return jsonify({
            "error":
            "Only PDF files are allowed."
        }), 400

    filename = secure_filename(
        original_filename
    )

    if not filename:

        return jsonify({
            "error":
            "Invalid filename."
        }), 400

    filepath = os.path.join(
        DOCUMENTS_FOLDER,
        filename
    )

    try:

        file.save(filepath)

    except Exception as error:

        return jsonify({
            "error":
            str(error)
        }), 500

    return jsonify({

        "message":
        filename +
        " uploaded successfully."

    })


# =========================================================
# DELETE ONE PDF
# =========================================================

@app.route(
    "/delete-file",
    methods=["POST"]
)
def delete_file():

    data = request.get_json()

    if not data:

        return jsonify({
            "error":
            "Invalid request."
        }), 400

    filename = data.get(
        "filename"
    )

    if not filename:

        return jsonify({
            "error":
            "Filename missing."
        }), 400

    filename = os.path.basename(
        filename
    )

    filepath = os.path.join(
        DOCUMENTS_FOLDER,
        filename
    )

    if not os.path.exists(
        filepath
    ):

        return jsonify({
            "error":
            "File not found."
        }), 404

    try:

        os.remove(filepath)

    except Exception as error:

        return jsonify({
            "error":
            str(error)
        }), 500

    return jsonify({

        "message":
        filename +
        " deleted successfully."

    })


# =========================================================
# DELETE ALL PDFs
# =========================================================

@app.route(
    "/delete-all-files",
    methods=["POST"]
)
def delete_all_files():

    deleted = 0

    if os.path.exists(
        DOCUMENTS_FOLDER
    ):

        for filename in os.listdir(
            DOCUMENTS_FOLDER
        ):

            filepath = os.path.join(
                DOCUMENTS_FOLDER,
                filename
            )

            if (
                os.path.isfile(filepath)
                and filename.lower().endswith(".pdf")
            ):

                try:

                    os.remove(filepath)

                    deleted += 1

                except Exception as error:

                    print(
                        "Could not delete:",
                        filename,
                        error
                    )

    return jsonify({

        "message":
        f"{deleted} PDF file(s) deleted."

    })


# =========================================================
# START SERVER
# =========================================================

if __name__ == "__main__":

    init_database()

    print()
    print("==========================================")
    print("       MY AI STUDY ASSISTANT MARK 2")
    print("==========================================")
    print()
    print("Model:")
    print(MODEL)
    print()
    print("Database:")
    print(DATABASE)
    print()
    print("Documents:")
    print(DOCUMENTS_FOLDER)
    print()
    print("Mode:")
    print("PDF FIRST -> INTERNET FALLBACK")
    print()
    print("Features:")
    print("PDF DELETE -> ENABLED")
    print("DELETE ALL PDFs -> ENABLED")
    print("CHAT DELETE -> ENABLED")
    print("CLEAR ALL CHATS -> ENABLED")
    print("CLEAN ANSWERS -> ENABLED")
    print()
    print("Server:")
    print("http://127.0.0.1:5000")
    print()

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )