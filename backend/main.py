"""Unified FastAPI backend for the AI Customer Support Coaching Assistant.

Combines the existing LangGraph simulator/intent/knowledge workflow with the
RAG knowledge-base and saved-session API. Existing agent, database, and Chroma
files are intentionally not modified by this module.
"""
from backend.intent_agent import analyze_customer
from backend.knowledge_agent import recommend_knowledge
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.answer_generator import generate_answer
from backend.customer_simulator import generate_customer_message
from backend.graph import support_graph
from backend.knowledge_base import (
    add_pdf_to_knowledge_base,
    search_knowledge_base,
    collection,
)
from backend.session_store import (
    SessionCreate,
    SessionUpdate,
    create_session,
    get_session,
    list_sessions,
    update_session,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = PROJECT_ROOT / "docs"
MAX_PDF_BYTES = 20 * 1024 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI):
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="AI Customer Support Coaching Assistant",
    description=(
        "Customer conversation simulation, intent and sentiment analysis, "
        "policy-grounded RAG, and saved practice sessions."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    errors = []
    for error in exc.errors():
        location = [str(part) for part in error.get("loc", [])]
        field = ".".join(location[1:]) or "input"
        errors.append({"field": field, "message": error.get("msg", "Invalid value.")})
    summary = errors[0]["message"] if errors else "Please check your input."
    return JSONResponse(
        status_code=422,
        content={"detail": f"Invalid input: {summary}", "errors": errors},
    )


class CustomerRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    session_id: str = Field(default="test-001", min_length=1, max_length=100)
    mode: str = Field(default="Simulator", min_length=1, max_length=30)
    scenario: str = Field(min_length=1, max_length=500)
    persona: str = Field(default="Frustrated customer", min_length=1, max_length=100)
    conversation_history: list[dict[str, str]] = Field(default_factory=list)


class SearchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    query: str = Field(min_length=1, max_length=5000)
    top_k: int = Field(default=3, ge=1, le=3)

    @field_validator("query")
    @classmethod
    def query_must_not_be_blank(cls, value):
        if not value.strip():
            raise ValueError("Query cannot be empty.")
        return value


class StartConversationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    session_id: str = Field(min_length=1, max_length=100)


class CustomerReplyRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    session_id: str = Field(min_length=1, max_length=100)
    trainee_message: str = Field(min_length=1, max_length=5000)

    @field_validator("trainee_message")
    @classmethod
    def trainee_message_must_not_be_blank(cls, value):
        if not value.strip():
            raise ValueError("Reply cannot be empty.")
        return value


class ManualAnswerRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=5000)

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value):
        if not value.strip():
            raise ValueError("Question cannot be empty.")
        return value


class ManualReplyRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    reply: str = Field(min_length=1, max_length=5000)

    @field_validator("reply")
    @classmethod
    def reply_must_not_be_blank(cls, value):
        if not value.strip():
            raise ValueError("Reply cannot be empty.")
        return value

class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    customer_message: str = Field(min_length=1, max_length=3000)

    @field_validator("customer_message")
    @classmethod
    def message_must_not_be_blank(cls, value):
        if not value.strip():
            raise ValueError("Customer message cannot be empty.")
        return value

# -------------------- Basic status --------------------

@app.get("/")
def home():
    return {"message": "AI Customer Support Coaching Assistant is running"}


@app.get("/health")
def health():
    return {"status": "healthy"}


# -------------------- Three-agent LangGraph workflow --------------------
@app.post("/analyze")
def analyze_manual_message(request: AnalyzeRequest):
    """Analyse a manually entered customer message."""

    try:
        state = {
            "customer_message": request.customer_message,
            "conversation_history": [],
            "intent": "",
            "sentiment": "",
            "emotion": "",
            "frustration_level": 0,
            "satisfaction_trend": "Unknown",
            "retrieved_knowledge": [],
        }

        # Run intent and sentiment analysis
        analysis_result = analyze_customer(state)
        state.update(analysis_result)

        # Retrieve relevant policy knowledge
        knowledge_result = recommend_knowledge(state)
        state.update(knowledge_result)

        return {
            "customer_message": request.customer_message,
            "intent": state.get("intent", ""),
            "sentiment": state.get("sentiment", ""),
            "emotion": state.get("emotion", ""),
            "frustration_level": state.get("frustration_level", 0),
            "satisfaction_trend": state.get(
                "satisfaction_trend", "Unknown"
            ),
            "retrieved_knowledge": state.get(
                "retrieved_knowledge", []
            ),
        }

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Manual analysis failed: {str(exc)}",
        ) from exc
        
@app.post("/simulate")
def simulate_customer(request: CustomerRequest):
    """Run customer simulation -> intent/sentiment analysis -> knowledge agent."""
    try:
        initial_state = {
            "session_id": request.session_id,
            "mode": request.mode,
            "scenario": request.scenario,
            "persona": request.persona,
            "conversation_history": request.conversation_history,
            "customer_message": "",
            "intent": "",
            "sentiment": "",
            "emotion": "",
            "frustration_level": 0,
            "satisfaction_trend": "Unknown",
            "retrieved_knowledge": [],
        }
        result = support_graph.invoke(initial_state)
        return {
            "session_id": result.get("session_id", request.session_id),
            "mode": result.get("mode", request.mode),
            "scenario": result.get("scenario", request.scenario),
            "customer_message": result.get("customer_message", ""),
            "intent": result.get("intent", ""),
            "sentiment": result.get("sentiment", ""),
            "emotion": result.get("emotion", ""),
            "frustration_level": result.get("frustration_level"),
            "satisfaction_trend": result.get("satisfaction_trend", "Unknown"),
            "retrieved_knowledge": result.get("retrieved_knowledge", []),
        }
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Customer simulation workflow failed: {str(exc)}",
        ) from exc


# -------------------- Knowledge base / RAG --------------------

@app.get("/knowledge-base/status")
def knowledge_base_status():
    try:
        return {"stored_chunks": collection.count()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Could not read knowledge-base status.") from exc


@app.post("/knowledge-base/upload")
async def upload_and_ingest(file: UploadFile = File(...)):
    filename = Path(file.filename or "").name
    if not filename or filename in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid filename. Choose a PDF file.")
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Only PDF files are accepted.")

    pdf_path = DOCS_DIR / filename
    try:
        content = await file.read(MAX_PDF_BYTES + 1)
        if not content:
            raise HTTPException(status_code=400, detail="The uploaded file is empty.")
        if len(content) > MAX_PDF_BYTES:
            raise HTTPException(status_code=413, detail="PDF is too large. Maximum upload size is 20 MB.")
        if not content.startswith(b"%PDF-"):
            raise HTTPException(status_code=400, detail="This file does not appear to be a PDF.")
        if pdf_path.exists():
            raise HTTPException(status_code=409, detail=f"{filename} already exists in docs. Rename it first.")

        pdf_path.write_bytes(content)
        try:
            result = add_pdf_to_knowledge_base(pdf_path)
        except Exception:
            pdf_path.unlink(missing_ok=True)
            raise
        return {"message": "PDF uploaded and ingested successfully.", **result}
    except HTTPException:
        raise
    except ValueError as exc:
        pdf_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        pdf_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="PDF ingestion failed. Check backend logs.") from exc
    finally:
        await file.close()


@app.post("/knowledge-base/ingest")
def ingest_existing_pdf(filename: str = Query(min_length=5, max_length=255)):
    if Path(filename).name != filename or not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Provide a PDF filename stored in the docs folder.")
    pdf_path = DOCS_DIR / filename
    if not pdf_path.is_file():
        raise HTTPException(status_code=404, detail="PDF not found in the docs folder.")
    try:
        result = add_pdf_to_knowledge_base(pdf_path)
        return {"message": "PDF ingested successfully.", **result}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="PDF ingestion failed. Check backend logs.") from exc


@app.post("/knowledge-base/search")
def search_pdf(request: SearchRequest):
    try:
        results = search_knowledge_base(request.query, top_k=request.top_k)
        return {"query": request.query, "results": results, "result_count": len(results)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Knowledge-base search failed. Check backend logs.") from exc


@app.post("/knowledge-base/ask")
def ask_question(request: SearchRequest):
    try:
        matches = search_knowledge_base(request.query, top_k=request.top_k)
        result = generate_answer(request.query, matches)
        relevant_results = result.get("relevant_results", matches)
        return {
            "query": request.query,
            "results": relevant_results,
            "result_count": len(relevant_results),
            "answer": result.get("answer", ""),
            "sources": result.get("sources", []),
        }
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Answer generation failed. Check API configuration and logs.") from exc


# -------------------- Saved sessions --------------------

@app.post("/sessions", status_code=201)
def create_saved_session(request: SessionCreate):
    return create_session(request)


@app.get("/sessions")
def get_saved_sessions():
    return {"sessions": list_sessions()}


@app.get("/sessions/{session_id}")
def load_saved_session(session_id: str):
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Saved session not found.")
    return session


@app.patch("/sessions/{session_id}")
def update_saved_session(session_id: str, request: SessionUpdate):
    session = update_session(session_id, request)
    if session is None:
        raise HTTPException(status_code=404, detail="Saved session not found.")
    return session


@app.post("/sessions/{session_id}/manual-answer")
def answer_manual_session(session_id: str, request: ManualAnswerRequest):
    """Analyse a customer message and prepare a suggestion without sending it."""
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Saved session not found.")
    if session["mode"] != "Manual":
        raise HTTPException(status_code=400, detail="Manual answers are only available in Manual mode.")

    try:
        previous_history = list(session.get("conversation_history") or [])
        state = {
            "customer_message": request.question,
            "conversation_history": previous_history,
            "intent": "",
            "sentiment": "",
            "emotion": "",
            "frustration_level": 0,
            "satisfaction_trend": "Unknown",
            "retrieved_knowledge": [],
        }

        analysis = analyze_customer(state)
        state.update(analysis)

        knowledge = recommend_knowledge(state)
        state.update(knowledge)
        matches = state.get("retrieved_knowledge", []) or []

        # The generated answer remains a suggestion, not a sent trainee turn.
        answer_result = generate_answer(
            request.question,
            matches,
            history=previous_history,
        )
        suggested_answer = answer_result.get("answer", "")

        updated = update_session(
            session_id,
            SessionUpdate(
                customer_message=request.question,
                last_answer=suggested_answer,
                retrieved_chunks=matches,
                conversation_history=state.get("conversation_history", previous_history),
            ),
        )

        return {
            "session_id": session_id,
            "mode": "Manual",
            "question": request.question,
            "intent": state.get("intent", ""),
            "sentiment": state.get("sentiment", ""),
            "emotion": state.get("emotion", ""),
            "frustration_level": state.get("frustration_level", 0),
            "satisfaction_trend": state.get("satisfaction_trend", "Unknown"),
            "results": matches,
            "result_count": len(matches),
            "answer": suggested_answer,
            "sources": answer_result.get("sources", []),
            "session": updated,
        }
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Manual analysis and suggestion failed. Check backend logs.") from exc


@app.post("/sessions/{session_id}/manual-reply")
def save_manual_reply(session_id: str, request: ManualReplyRequest):
    """Save a trainee reply only after the user explicitly chooses to send it."""
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Saved session not found.")
    if session["mode"] != "Manual":
        raise HTTPException(status_code=400, detail="Manual replies are only available in Manual mode.")

    history = list(session.get("conversation_history") or [])
    if not history or history[-1].get("role") != "customer":
        raise HTTPException(
            status_code=409,
            detail="Analyse a customer message before sending a reply.",
        )

    history.append({"role": "trainee", "content": request.reply.strip()})
    updated = update_session(
        session_id,
        SessionUpdate(
            last_answer=request.reply.strip(),
            conversation_history=history,
        ),
    )
    return {
        "session_id": session_id,
        "mode": "Manual",
        "trainee_message": request.reply.strip(),
        "conversation_history": (updated or {}).get("conversation_history", history),
        "session": updated,
    }


@app.get("/sessions/{session_id}/replay")
def replay_session(session_id: str):
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Saved session not found.")
    if session["mode"] != "Replay":
        raise HTTPException(status_code=400, detail="Replay is only available for Replay-mode sessions.")
    history = session.get("conversation_history") or []
    if not history and not session.get("customer_message"):
        raise HTTPException(status_code=409, detail="This Replay session has no saved conversation yet.")
    return {
        "session_id": session_id,
        "mode": "Replay",
        "session_name": session["session_name"],
        "scenario": session["scenario"],
        "customer_message": session.get("customer_message", ""),
        "conversation_history": history,
        "last_answer": session.get("last_answer", ""),
        "retrieved_chunks": session.get("retrieved_chunks", []),
    }


# -------------------- Multi-turn customer conversation --------------------

@app.post("/conversation/start")
def start_conversation(request: StartConversationRequest):
    session = get_session(request.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Saved session not found.")
    if session["mode"] != "Simulator":
        raise HTTPException(status_code=400, detail="Conversation can only start in Simulator mode.")
    if session.get("conversation_history"):
        raise HTTPException(status_code=409, detail="This session already has conversation history.")

    try:
        customer_message = generate_customer_message(
            scenario=session["scenario"],
            persona=session.get("persona", "Frustrated customer"),
            conversation_history=[],
        )
        history = [{"role": "customer", "content": customer_message}]
        update_session(
            session["id"],
            SessionUpdate(customer_message=customer_message, conversation_history=history),
        )
        return {"session_id": session["id"], "customer_message": customer_message, "conversation_history": history}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Could not start customer simulation. Check backend logs.") from exc


@app.post("/conversation/reply")
def reply_to_customer(request: CustomerReplyRequest):
    session = get_session(request.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Saved session not found.")
    if session["mode"] != "Simulator":
        raise HTTPException(status_code=400, detail="Conversation replies are only available in Simulator mode.")

    history = list(session.get("conversation_history") or [])
    if not history:
        raise HTTPException(status_code=409, detail="Start the conversation before sending a reply.")

    try:
        updated_history = history + [{"role": "trainee", "content": request.trainee_message}]
        customer_message = generate_customer_message(
            scenario=session["scenario"],
            persona=session.get("persona", "Frustrated customer"),
            conversation_history=updated_history,
        )
        updated_history.append({"role": "customer", "content": customer_message})
        updated_session = update_session(
            session["id"],
            SessionUpdate(customer_message=customer_message, conversation_history=updated_history),
        )
        return {
            "session_id": session["id"],
            "trainee_message": request.trainee_message,
            "customer_message": customer_message,
            "conversation_history": (updated_session or {}).get("conversation_history", updated_history),
        }
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Could not generate customer reply. Check backend logs.") from exc
