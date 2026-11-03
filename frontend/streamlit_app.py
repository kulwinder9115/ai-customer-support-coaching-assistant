import html
import os
from datetime import datetime

import requests
import streamlit as st

st.set_page_config(
    page_title="AI Customer Support Coaching Assistant",
    page_icon="C",
    layout="wide",
    initial_sidebar_state="expanded"
)

DEFAULT_API_URL = os.getenv(
    "SUPPORT_API_URL",
    "http://127.0.0.1:8000"
)


# ---------------------------- State ----------------------------

def init_state():
    defaults = {
        "api_url": DEFAULT_API_URL,
        "mode": "Simulator",
        "active_session_id": None,
        "active_session": None,
        "conversation_messages": [],
        "analysis_result": {},
        "knowledge_results": [],
        "suggested_reply": "",
        "reply_input": "",
        "scenario": "A customer's parcel is seven days late and they want a refund.",
        "persona": "Frustrated customer",
        "notice": "",
        "replay_id": None,
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


init_state()


# ---------------------------- API ----------------------------

def api(path, method="GET", **kwargs):
    try:
        response = requests.request(
            method,
            st.session_state.api_url.rstrip("/") + path,
            timeout=kwargs.pop("timeout", 90),
            **kwargs
        )
    except requests.RequestException as exc:
        raise RuntimeError(
            f"Cannot connect to FastAPI at {st.session_state.api_url}. "
            "Start the backend first."
        ) from exc

    if not response.ok:
        try:
            detail = response.json().get("detail", response.text)
        except Exception:
            detail = response.text

        raise RuntimeError(f"API {response.status_code}: {detail}")

    return response.json() if response.content else {}


# ---------------------------- Helpers ----------------------------

def navigate_to(page_name):
    st.session_state.active_page = page_name


def insert_suggested_reply():
    st.session_state["reply_input"] = st.session_state.get(
        "suggested_reply", ""
    )


def open_saved_session(session_id):
    loaded = api(f"/sessions/{session_id}")

    st.session_state.active_session_id = session_id
    st.session_state.active_session = loaded

    st.session_state.conversation_messages = (
        loaded.get("conversation_history", [])
        or (
            [{"role": "customer", "content": loaded.get("customer_message", "")}]
            if loaded.get("customer_message")
            else []
        )
    )

    st.session_state.knowledge_results = (
        loaded.get("retrieved_chunks", []) or []
    )

    st.session_state.mode = "Replay"
    st.session_state.active_page = "Live Coach"


def safe(value, fallback="Not available"):
    if value is None or str(value).strip() == "":
        return fallback
    return str(value).strip()


def esc(value):
    return html.escape(str(value)).replace("\n", "<br>")


# ---------------------------- Session Management ----------------------------

def create_session(mode, scenario, persona="Frustrated customer"):
    created = api(
        "/sessions",
        "POST",
        json={
            "session_name": f"{mode} - {datetime.now().strftime('%d %b %Y %H:%M')}",
            "mode": mode,
            "scenario": scenario or "Customer support practice",
            "customer_message": "",
            "persona": persona,
            "difficulty": "Medium",
            "conversation_history": [],
            "retrieved_chunks": [],
        },
        timeout=20
    )

    st.session_state.active_session_id = created["id"]
    st.session_state.active_session = created
    st.session_state.conversation_messages = []
    st.session_state.analysis_result = {}
    st.session_state.knowledge_results = []
    st.session_state.suggested_reply = ""
    st.session_state["reply_input"] = ""

    return created


def run_first_simulation():
    if not st.session_state.scenario.strip():
        st.warning("Enter a customer situation first.")
        return

    with st.spinner(
        "Starting customer simulator and analysing the message..."
    ):
        session = create_session(
            "Simulator",
            st.session_state.scenario.strip(),
            st.session_state.persona
        )

        result = api(
            "/simulate",
            "POST",
            json={
                "session_id": session["id"],
                "mode": "Simulator",
                "scenario": st.session_state.scenario.strip(),
                "persona": st.session_state.persona,
                "conversation_history": [],
            },
            timeout=150
        )

        message = safe(result.get("customer_message"), "")

        history = (
            [{"role": "customer", "content": message}]
            if message else []
        )

        api(
            f"/sessions/{session['id']}",
            "PATCH",
            json={
                "customer_message": message,
                "conversation_history": history,
                "retrieved_chunks": result.get("retrieved_knowledge", []),
            },
            timeout=20
        )

        st.session_state.conversation_messages = history
        st.session_state.analysis_result = result
        st.session_state.knowledge_results = (
            result.get("retrieved_knowledge", []) or []
        )

        st.session_state.notice = "Customer conversation started."


def send_simulator_reply(reply):
    sid = st.session_state.active_session_id

    if not sid:
        st.warning("Start a new simulator session first.")
        return

    with st.spinner("Generating the customer's next response..."):
        result = api(
            "/conversation/reply",
            "POST",
            json={
                "session_id": sid,
                "trainee_message": reply.strip()
            },
            timeout=150
        )

        st.session_state.conversation_messages = (
            result.get("conversation_history", [])
        )

        st.session_state.suggested_reply = ""
        st.session_state.active_session = api(f"/sessions/{sid}")

        latest_customer = next(
            (
                m.get("content", "")
                for m in reversed(st.session_state.conversation_messages)
                if m.get("role") == "customer"
            ),
            ""
        )

        if latest_customer:
            try:
                kb = api(
                    "/knowledge-base/search",
                    "POST",
                    json={
                        "query": latest_customer,
                        "top_k": 3
                    },
                    timeout=60
                )

                st.session_state.knowledge_results = kb.get("results", [])

            except RuntimeError:
                pass

        st.session_state.notice = (
            "Reply sent. Customer response generated."
        )


def send_manual_message(message):
    if not message.strip():
        st.warning("Enter a customer message first.")
        return

    sid = st.session_state.active_session_id

    if (
        not sid
        or st.session_state.active_session.get("mode") != "Manual"
    ):
        create_session("Manual", "Manual customer conversation")
        sid = st.session_state.active_session_id

    with st.spinner(
        "Retrieving policy knowledge and preparing a suggested answer..."
    ):
        result = api(
            f"/sessions/{sid}/manual-answer",
            "POST",
            json={"question": message.strip()},
            timeout=150
        )

        st.session_state.conversation_messages = (
            result.get("session", {}).get("conversation_history", [])
        )

        st.session_state.knowledge_results = result.get("results", [])
        st.session_state.suggested_reply = result.get("answer", "")

        st.session_state.analysis_result = {
            "intent": "Manual message — intent analysis not returned by this endpoint",
            "sentiment": "Not analysed",
            "emotion": "Not analysed",
            "frustration_level": None,
            "satisfaction_trend": "Unknown",
        }

        st.session_state.active_session = result.get("session", {})

        st.session_state.notice = (
            "Suggested response generated from retrieved knowledge."
        )


# ---------------------------- Styling ----------------------------

st.markdown("""
<style>

:root {
    --ink:#292638;
    --muted:#777486;
    --plum:#574078;
    --plum2:#745d98;
    --bg:#e8e7e1;
    --surface:#f0efe9;
    --surface2:#e5e4dc;
    --lav:#e6e0ef;
    --sage:#dfe7dc;
    --sand:#e9e5da;
    --line:#d4d1c8;
}

.stApp {
    background:linear-gradient(
        135deg,
        #e8e7e1 0%,
        #eeede7 55%,
        #e3e5df 100%
    );
    color:var(--ink);
}

header[data-testid="stHeader"] {
    background:transparent;
}

.block-container {
    max-width:1740px;
    padding-top:2rem;
    padding-bottom:1rem;
    padding-left:2rem;
    padding-right:2rem;
}


/* ---------------- Sidebar ---------------- */

section[data-testid="stSidebar"] {
    background:#292738;
    border-right:1px solid #454153;
}

section[data-testid="stSidebar"] * {
    color:#f0edf5;
}

.sidebar-brand {
    font-family:Georgia,serif;
    font-size:22px;
    font-weight:700;
    line-height:1.2;
    color:#fff;
    padding:10px 2px 4px;
}

.sidebar-sub {
    font-size:10px;
    letter-spacing:2px;
    color:#bcb4d1!important;
    margin-bottom:25px;
}

.workspace-heading {
    font-size:11px;
    font-weight:800;
    letter-spacing:2px;
    color:#c8bddc!important;
    margin:0 0 12px 3px;
}

/* Equal-width sidebar navigation */

section[data-testid="stSidebar"] [data-testid="stRadio"],
section[data-testid="stSidebar"] [data-testid="stRadio"] > div,
section[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] {
    width:100%!important;
    box-sizing:border-box!important;
}

section[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] {
    display:flex!important;
    flex-direction:column!important;
    align-items:stretch!important;
    gap:10px!important;
    background:transparent!important;
    border:none!important;
    padding:0!important;
    box-shadow:none!important;
}

section[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] > label,
section[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] label {
    background:#39364a!important;
    border:1px solid #4b465e!important;
    border-radius:12px!important;
    padding:11px 14px!important;
    margin:0!important;
    width:100%!important;
    min-width:100%!important;
    max-width:100%!important;
    flex:0 0 100%!important;
    align-self:stretch!important;
    height:54px!important;
    min-height:54px!important;
    max-height:54px!important;
    display:flex!important;
    align-items:center!important;
    box-sizing:border-box!important;
    overflow:hidden;
    box-shadow:0 3px 9px rgba(0,0,0,.13);
    transition:background .2s ease,
               border-color .2s ease,
               transform .2s ease,
               box-shadow .2s ease;
}

section[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] > label:hover,
section[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {
    background:#4a4560!important;
    border-color:#a99ac4!important;
    transform:translateY(-2px);
    box-shadow:0 7px 16px rgba(0,0,0,.24);
}

section[data-testid="stSidebar"] [data-testid="stRadio"] label p {
    margin:0!important;
    line-height:1.25;
    color:#f0edf5!important;
    white-space:nowrap;
}

section[data-testid="stSidebar"] [data-testid="stRadio"] label:focus-within {
    outline:2px solid #b8a7d4;
    outline-offset:2px;
}


/* ---------------- Header ---------------- */

.brand-title {
    font-family:Georgia,serif;
    font-size:30px;
    font-weight:700;
    line-height:1.12;
    color:#302a3d;
    letter-spacing:-.35px;
}

.brand-sub {
    font-size:11px;
    letter-spacing:3px;
    color:#777386;
    margin-top:8px;
}

.pill {
    display:inline-block;
    padding:9px 14px;
    border:1px solid #d5d2ca;
    border-radius:22px;
    background:#e9e8e1;
    color:#403b4d;
    font-size:13px;
}


/* ---------------- Panels ---------------- */

.panel-head {
    font-size:19px;
    font-weight:750;
    color:#342d43;
    padding-bottom:11px;
    margin-bottom:12px;
    border-bottom:1px solid #d9d6ce;
}

.chat-area {
    background:#e7e5df;
    border:1px solid #d4d1c8;
    border-radius:15px;
    padding:12px;
    height:440px;
    overflow-y:auto;
}

.bubble {
    padding:12px 15px;
    margin:10px 0;
    max-width:88%;
    border-radius:17px;
    font-size:14px;
    line-height:1.5;
    box-shadow:0 2px 7px rgba(40,38,48,.06);
    overflow-wrap:anywhere;
}

.customer {
    background:#e2dced;
    color:#302a3d;
    border-bottom-left-radius:5px;
    margin-right:auto;
}

.trainee {
    background:#dce6d9;
    color:#29372d;
    border-bottom-right-radius:5px;
    margin-left:auto;
}

.role {
    font-size:10px;
    letter-spacing:1px;
    font-weight:800;
    opacity:.68;
    margin-bottom:5px;
}

.suggestion {
    background:#e9e3d8;
    border:1px solid #d7d0c2;
    border-radius:14px;
    padding:14px;
    color:#302b3b;
    line-height:1.55;
}

.policy {
    background:#e5e5dc;
    border:1px solid #d2d3c8;
    border-radius:13px;
    padding:12px;
    margin:10px 0;
    color:#343344;
}

.metric {
    background:#e5e1eb;
    border:1px solid #d5cfdf;
    border-radius:12px;
    padding:12px;
    margin-bottom:8px;
    min-height:82px;
}

.analysis-panel {
    background:#e7e6df;
    border:1px solid #d4d1c8;
    border-radius:14px;
    padding:13px;
    margin-top:10px;
}

.summary-strip {
    background:#e5e4dc;
    border:1px solid #d4d1c8;
    border-radius:15px;
    padding:15px 18px;
    margin-top:14px;
}


/* ---------------- Welcome banner ---------------- */

.top-decoration {
    background:linear-gradient(
        110deg,
        #e9e5da,
        #e2e5df 58%,
        #e7e0ed
    );
    border:1px solid #d4d1c8;
    border-radius:18px;
    padding:20px 23px;
    margin:8px 0 18px;
    box-shadow:0 7px 20px rgba(43,40,50,.10);
    transition:transform .22s ease,
               box-shadow .22s ease;
}

.top-decoration:hover {
    transform:translateY(-2px);
    box-shadow:0 11px 24px rgba(43,40,50,.14);
}


/* ---------------- Dashboard statistics ---------------- */

.dashboard-stat {
    background:linear-gradient(145deg,#39364f,#51436d);
    border:1px solid #62547e;
    border-radius:15px;
    padding:17px 18px;
    min-height:104px;
    box-shadow:0 5px 14px rgba(42,35,61,.12);
    transition:transform .2s ease,box-shadow .2s ease;
}

.dashboard-stat:hover {
    transform:translateY(-2px);
    box-shadow:0 8px 18px rgba(43,40,50,.12);
}

.dashboard-stat-label {
    font-size:11px;
    letter-spacing:.7px;
    text-transform:uppercase;
    font-weight:800;
    color:#d9d1e8;
}

.dashboard-stat-value {
    font-size:25px;
    line-height:1.2;
    font-weight:800;
    color:#fff;
    margin-top:9px;
}

.dashboard-stat-note {
    font-size:11px;
    color:#e5dfef;
    margin-top:5px;
}


/* ---------------- Buttons ---------------- */

.stButton > button {
    border-radius:11px;
    border:1px solid #c9c4cf;
    background:#e5e2e9;
    color:#3d3548;
    font-weight:650;
    min-height:40px;
    box-shadow:0 3px 9px rgba(43,40,50,.07);
    transition:transform .2s ease,
               box-shadow .2s ease,
               border-color .2s ease,
               background .2s ease;
}

.stButton > button[kind="primary"] {
    background:#574078;
    color:#f5f2f8;
    border:1px solid #574078;
}

.stButton > button:hover {
    border-color:#745d98;
    color:#30283b;
    transform:translateY(-2px);
    box-shadow:0 7px 16px rgba(43,40,50,.14);
}


/* ---------------- Inputs ---------------- */

.stTextArea textarea,
.stTextInput input,
.stSelectbox div[data-baseweb="select"] {
    background:#e9e8e1!important;
    color:#302b3d!important;
    border:1px solid #d0cdc4!important;
    border-radius:11px!important;
}

.stRadio [role="radiogroup"] {
    gap:8px;
    background:#e5e3dc;
    border:1px solid #d4d1c8;
    padding:7px;
    border-radius:13px;
}

.stRadio label {
    background:#e9e7e0;
    border-radius:10px;
    padding:7px 11px;
}


/* ---------------- Expanders and bordered containers ---------------- */

div[data-testid="stExpander"] {
    background:#e9e8e1;
    border:1px solid #d4d1c8;
    border-radius:12px;
}

div[data-testid="stVerticalBlockBorderWrapper"] {
    background:#eeede7;
    border:1px solid #d4d1c8;
    border-radius:18px;
    padding:13px 14px;
    box-shadow:0 6px 18px rgba(43,40,50,.075);
    transition:transform .22s ease,
               box-shadow .22s ease,
               border-color .22s ease;
}

div[data-testid="stVerticalBlockBorderWrapper"]:hover {
    transform:translateY(-3px);
    box-shadow:0 11px 25px rgba(43,40,50,.13);
    border-color:#bcb3ca;
}

div[data-testid="stVerticalBlockBorderWrapper"] > div {
    gap:.55rem;
}


/* =====================================================
   DASHBOARD CARD SIZE FIX

   All three Dashboard cards are given the same height.
   The inner vertical block is also stretched.
   ===================================================== */

div[data-testid="stVerticalBlockBorderWrapper"]:has(.dashboard-card-marker) {
    height:260px!important;
    min-height:260px!important;
    max-height:260px!important;
    box-sizing:border-box!important;
    display:flex!important;
    flex-direction:column!important;
}

div[data-testid="stVerticalBlockBorderWrapper"]:has(.dashboard-card-marker) > div {
    height:100%!important;
    min-height:100%!important;
    max-height:100%!important;
    flex:1 1 auto!important;
    display:flex!important;
    flex-direction:column!important;
    box-sizing:border-box!important;
}

/* Marker used to identify the three Dashboard cards */

.dashboard-card-marker {
    display:block!important;
    height:0!important;
    min-height:0!important;
    max-height:0!important;
    overflow:hidden!important;
    margin:0!important;
    padding:0!important;
}


/* ---------------- Other hover effects ---------------- */

.metric,
.analysis-panel,
.policy,
.summary-strip {
    box-shadow:0 4px 13px rgba(43,40,50,.07);
    transition:transform .2s ease,box-shadow .2s ease;
}

.metric:hover,
.analysis-panel:hover,
.policy:hover,
.summary-strip:hover {
    transform:translateY(-2px);
    box-shadow:0 8px 18px rgba(43,40,50,.12);
}

.stCaption,
small {
    color:#777486!important;
}


/* ---------------- Responsive layout ---------------- */

@media(max-width:1100px) {
    .block-container {
        padding-left:1rem;
        padding-right:1rem;
        padding-top:2rem;
    }

    .chat-area {
        height:350px;
    }
}

</style>
""", unsafe_allow_html=True)


# ---------------------------- Sidebar navigation ----------------------------

with st.sidebar:

    st.markdown(
        '<div class="sidebar-brand">AI Customer<br>Support Coach</div>'
        '<div class="sidebar-sub">TRAIN · ANALYSE · IMPROVE</div>',
        unsafe_allow_html=True
    )

    if "active_page" not in st.session_state:
        st.session_state.active_page = "Dashboard"

    st.markdown(
        '<div class="workspace-heading">WORKSPACE</div>',
        unsafe_allow_html=True
    )

    page = st.radio(
        "WORKSPACE",
        [
            "Dashboard",
            "Live Coach",
            "Session Analysis",
            "Knowledge Base",
            "Session History"
        ],
        key="active_page",
        label_visibility="collapsed"
    )


# ---------------------------- Header ----------------------------

try:
    health = api("/health", timeout=3)
    connected = health.get("status") == "healthy"
except Exception:
    connected = False


head_l, head_r = st.columns(
    [3.2, 1.4],
    vertical_alignment="center"
)

with head_l:
    st.markdown(
        '<div class="brand-title">'
        'AI Customer Support Coaching Assistant'
        '</div>'
        '<div class="brand-sub">'
        'TRAIN&nbsp;&nbsp; · &nbsp;&nbsp;ANALYSE&nbsp;&nbsp; · &nbsp;&nbsp;IMPROVE'
        '</div>',
        unsafe_allow_html=True
    )

with head_r:
    st.markdown(
        f'<div style="text-align:right">'
        f'<span class="pill">● {"Backend connected" if connected else "Backend offline"}</span>'
        f'</div>',
        unsafe_allow_html=True
    )


# ---------------------------- Dashboard ----------------------------

if page == "Dashboard":

    st.markdown(
        '<div class="top-decoration">'
        '<span style="font-family:Georgia,serif;font-size:21px;'
        'font-weight:700;color:#342d43">'
        'Welcome to your Coaching Workspace'
        '</span>'
        '</div>',
        unsafe_allow_html=True
    )

    st.caption(
        "Practise customer conversations, understand customer emotions "
        "and find policy-grounded guidance."
    )

    a, b, c = st.columns(3)

    try:
        saved_sessions = api("/sessions").get("sessions", [])
    except RuntimeError:
        saved_sessions = []

    try:
        kb_status = api("/knowledge-base/status")
        chunk_count = kb_status.get("stored_chunks", 0)
    except RuntimeError:
        chunk_count = "—"

    with a:
        st.markdown(
            f'<div class="dashboard-stat">'
            f'<div class="dashboard-stat-label">Knowledge Chunks Indexed</div>'
            f'<div class="dashboard-stat-value">{esc(chunk_count)}</div>'
            f'<div class="dashboard-stat-note">Searchable policy knowledge</div>'
            f'</div>',
            unsafe_allow_html=True
        )

    with b:
        st.markdown(
            f'<div class="dashboard-stat">'
            f'<div class="dashboard-stat-label">Saved Practice Sessions</div>'
            f'<div class="dashboard-stat-value">{len(saved_sessions)}</div>'
            f'<div class="dashboard-stat-note">Your previous conversations</div>'
            f'</div>',
            unsafe_allow_html=True
        )

    with c:
        workspace_status = "Ready" if connected else "Backend offline"

        st.markdown(
            f'<div class="dashboard-stat">'
            f'<div class="dashboard-stat-label">Current Workspace</div>'
            f'<div class="dashboard-stat-value">{esc(workspace_status)}</div>'
            f'<div class="dashboard-stat-note">Live coaching environment</div>'
            f'</div>',
            unsafe_allow_html=True
        )

    st.markdown("### Your workspace")

    d1, d2, d3 = st.columns(3, gap="medium")

    # Live Coach card

    with d1:
        with st.container(border=True):

            st.markdown(
                '<div class="dashboard-card-marker"></div>',
                unsafe_allow_html=True
            )

            st.markdown("#### ◉ Live Coach")

            st.write(
                "Practise realistic customer conversations "
                "with live AI assistance."
            )

            st.button(
                "Open Live Coach →",
                key="dash_live",
                type="primary",
                use_container_width=True,
                on_click=navigate_to,
                args=("Live Coach",)
            )

    # Knowledge Base card

    with d2:
        with st.container(border=True):

            st.markdown(
                '<div class="dashboard-card-marker"></div>',
                unsafe_allow_html=True
            )

            st.markdown("#### ▤ Knowledge Base")

            st.write(
                "Upload policy PDFs, index documents "
                "and search grounded answers."
            )

            st.button(
                "Open Knowledge Base →",
                key="dash_kb",
                use_container_width=True,
                on_click=navigate_to,
                args=("Knowledge Base",)
            )

    # Session History card

    with d3:
        with st.container(border=True):

            st.markdown(
                '<div class="dashboard-card-marker"></div>',
                unsafe_allow_html=True
            )

            st.markdown("#### ◷ Session History")

            st.write(
                "Browse and reopen previous practice conversations."
            )

            st.button(
                "Open Session History →",
                key="dash_history",
                use_container_width=True,
                on_click=navigate_to,
                args=("Session History",)
            )

    st.markdown("### Recent practice sessions")

    if saved_sessions:
        for item in saved_sessions[:5]:
            st.write(
                f"**{item.get('session_name', 'Untitled')}**  ·  "
                f"{item.get('mode', '')}  ·  "
                f"{str(item.get('created_at', ''))[:16]}"
            )
    else:
        st.info(
            "Your recent sessions will appear here "
            "after your first practice conversation."
        )

    st.stop()


# ---------------------------- Knowledge Base ----------------------------

if page == "Knowledge Base":

    st.markdown("## Knowledge Base")

    st.caption(
        "Upload policy documents and retrieve relevant passages "
        "for customer conversations."
    )

    try:
        status = api("/knowledge-base/status")
        st.metric(
            "Indexed knowledge chunks",
            status.get("stored_chunks", 0)
        )
    except RuntimeError as e:
        st.warning(str(e))

    uploaded = st.file_uploader(
        "Upload a policy PDF",
        type=["pdf"]
    )

    if uploaded and st.button(
        "Upload and index PDF",
        type="primary"
    ):
        try:
            with st.spinner("Indexing PDF..."):
                response = requests.post(
                    st.session_state.api_url.rstrip("/")
                    + "/knowledge-base/upload",
                    files={
                        "file": (
                            uploaded.name,
                            uploaded.getvalue(),
                            "application/pdf"
                        )
                    },
                    timeout=180
                )

            if response.ok:
                st.success(
                    response.json().get("message", "PDF indexed.")
                )
            else:
                st.error(
                    response.json().get("detail", response.text)
                )

        except requests.RequestException as e:
            st.error(str(e))

    query = st.text_input(
        "Search policy knowledge",
        placeholder="e.g. refund for delayed parcel"
    )

    if st.button("Search knowledge", type="primary") and query.strip():
        try:
            found = api(
                "/knowledge-base/search",
                "POST",
                json={
                    "query": query,
                    "top_k": 5
                }
            )

            for i, item in enumerate(found.get("results", []), 1):
                st.markdown(
                    f"**{i}. {safe(item.get('source') or item.get('filename'), 'Knowledge base')}**"
                )
                st.write(
                    safe(item.get("text") or item.get("content"))
                )

        except RuntimeError as e:
            st.error(str(e))

    st.stop()


# ---------------------------- Session History ----------------------------

if page == "Session History":

    st.markdown("## Session History")

    st.caption("Open a saved conversation in Replay mode.")

    try:
        saved = api("/sessions").get("sessions", [])

        if not saved:
            st.info("No saved sessions yet.")

        for item in saved:
            with st.container(border=True):

                left, right = st.columns([4, 1])

                with left:
                    st.markdown(
                        f"**{item.get('session_name', 'Untitled')}**"
                    )

                    st.caption(
                        f"{item.get('mode', '')} · "
                        f"{str(item.get('created_at', ''))[:16]} · "
                        f"{item.get('id', '')}"
                    )

                with right:
                    st.button(
                        "Open",
                        key=f"open_{item.get('id')}",
                        on_click=open_saved_session,
                        args=(item["id"],)
                    )

    except RuntimeError as e:
        st.error(str(e))

    st.stop()


# ---------------------------- Live Coach / Session Analysis ----------------------------

if page == "Session Analysis":
    st.info(
        "Live analysis is shown in the AI Intent & Emotion Analysis Agent "
        "panel beside the conversation."
    )

st.write("")


# ---------------------------- Mode bar ----------------------------

mode_col, scenario_col, action_col = st.columns(
    [1.35, 2.0, 1.0],
    vertical_alignment="center"
)

with mode_col:
    st.session_state.mode = st.radio(
        "Workspace mode",
        ["Simulator", "Manual", "Replay"],
        horizontal=True,
        label_visibility="collapsed",
        index=["Simulator", "Manual", "Replay"].index(
            st.session_state.mode
        )
    )

with scenario_col:
    if st.session_state.mode == "Simulator":
        st.session_state.scenario = st.text_input(
            "Scenario",
            st.session_state.scenario,
            label_visibility="collapsed",
            placeholder="Describe the customer situation"
        )
    else:
        st.caption(
            "Manual mode: enter a customer message in the conversation panel"
        )

with action_col:
    if st.session_state.mode == "Simulator":
        if st.button(
            "▶  New session",
            type="primary",
            use_container_width=True
        ):
            try:
                run_first_simulation()
                st.rerun()
            except RuntimeError as e:
                st.error(str(e))

    elif st.session_state.mode == "Manual":
        if st.button(
            "＋  New session",
            use_container_width=True
        ):
            try:
                create_session(
                    "Manual",
                    "Manual customer conversation"
                )
                st.rerun()
            except RuntimeError as e:
                st.error(str(e))

    else:
        if st.button(
            "↻  Refresh sessions",
            use_container_width=True
        ):
            st.rerun()


# ---------------------------- Scenario settings ----------------------------

if st.session_state.mode == "Simulator":

    with st.expander("Scenario settings", expanded=False):

        personas = [
            "Frustrated customer",
            "Angry customer",
            "Confused customer",
            "Worried customer",
            "Calm customer"
        ]

        st.session_state.persona = st.selectbox(
            "Customer persona",
            personas,
            index=personas.index(st.session_state.persona)
        )


# ---------------------------- Replay loader ----------------------------

if st.session_state.mode == "Replay":

    try:
        sessions = api("/sessions").get("sessions", [])

        if sessions:
            choices = {
                f"{s.get('session_name', 'Untitled')} · "
                f"{s.get('created_at', '')[:16]} · "
                f"{s.get('id')}": s
                for s in sessions
            }

            selected = st.selectbox(
                "Choose a saved session",
                list(choices.keys())
            )

            if st.button("Open replay", type="primary"):

                item = choices[selected]
                sid = item["id"]

                loaded = api(f"/sessions/{sid}")

                st.session_state.active_session_id = sid
                st.session_state.active_session = loaded

                st.session_state.conversation_messages = (
                    loaded.get("conversation_history", [])
                    or (
                        [{
                            "role": "customer",
                            "content": loaded.get("customer_message", "")
                        }]
                        if loaded.get("customer_message")
                        else []
                    )
                )

                st.session_state.knowledge_results = (
                    loaded.get("retrieved_chunks", []) or []
                )

                st.session_state.notice = "Saved conversation loaded."

                st.rerun()

        else:
            st.info(
                "No saved sessions yet. Start a Simulator "
                "or Manual session first."
            )

    except RuntimeError as e:
        st.error(str(e))


# ---------------------------- Notifications ----------------------------

if st.session_state.notice:
    st.success(st.session_state.notice)
    st.session_state.notice = ""


# ---------------------------- Three-column workspace ----------------------------

chat_col, coach_col, kb_col = st.columns(
    [1.32, .92, 1.00],
    gap="medium"
)


# ---------------------------- Conversation ----------------------------

with chat_col:

    with st.container(border=True):

        st.markdown(
            '<div class="panel-head">▣ &nbsp; Conversation</div>',
            unsafe_allow_html=True
        )

        sid = st.session_state.active_session_id

        if sid:
            st.caption(f"SESSION  ·  {sid}")

        messages = st.session_state.conversation_messages

        chat_html = '<div class="chat-area">'

        if messages:
            for msg in messages:

                if not isinstance(msg, dict):
                    continue

                role = str(msg.get("role", "customer")).lower()

                is_agent = role in (
                    "trainee",
                    "agent",
                    "assistant",
                    "support_agent"
                )

                label = "YOUR REPLY" if is_agent else "CUSTOMER"
                cls = "trainee" if is_agent else "customer"

                chat_html += (
                    f'<div class="bubble {cls}">'
                    f'<div class="role">{label}</div>'
                    f'{esc(msg.get("content", ""))}'
                    f'</div>'
                )

        else:
            chat_html += (
                '<div style="text-align:center;padding:95px 15px;'
                'color:#8a7b86">'
                'Your conversation will appear here.<br>'
                'Start a new session or load a replay.'
                '</div>'
            )

        chat_html += '</div>'

        st.markdown(
            chat_html,
            unsafe_allow_html=True
        )

        if st.session_state.mode == "Manual":

            with st.form(
                "manual_customer_form",
                clear_on_submit=True
            ):
                manual_text = st.text_area(
                    "Customer message",
                    placeholder="Type or paste the customer's message...",
                    height=90,
                    label_visibility="collapsed"
                )

                submit_manual = st.form_submit_button(
                    "Analyse & suggest response  ",
                    type="primary",
                    use_container_width=True
                )

            if submit_manual:
                try:
                    send_manual_message(manual_text)
                    st.rerun()
                except RuntimeError as e:
                    st.error(str(e))

        elif st.session_state.mode == "Simulator":

            with st.form(
                "trainee_reply_form",
                clear_on_submit=True
            ):
                trainee_text = st.text_area(
                    "Your reply",
                    key="reply_input",
                    placeholder="Type your response to the customer...",
                    height=90,
                    label_visibility="collapsed"
                )

                send = st.form_submit_button(
                    "Send reply  ➤",
                    type="primary",
                    use_container_width=True,
                    disabled=not bool(sid and messages)
                )

            if send:
                try:
                    send_simulator_reply(trainee_text)
                    st.rerun()
                except RuntimeError as e:
                    st.error(str(e))

        else:
            st.info(
                "Replay mode is read-only. Select a saved session above."
            )


# ---------------------------- AI Intent & Emotion Analysis ----------------------------

with coach_col:

    with st.container(border=True):

        st.markdown(
            '<div class="panel-head">'
            '▥ &nbsp; AI Intent &amp; Emotion Analysis Agent'
            '</div>',
            unsafe_allow_html=True
        )

        analysis = st.session_state.analysis_result or {}

        m1, m2 = st.columns(2)

        with m1:
            st.markdown(
                f'<div class="metric">'
                f'<div class="metric-label">Intent</div>'
                f'<div class="metric-value">{esc(safe(analysis.get("intent")))}</div>'
                f'</div>',
                unsafe_allow_html=True
            )

            st.markdown(
                f'<div class="metric">'
                f'<div class="metric-label">Emotion</div>'
                f'<div class="metric-value">{esc(safe(analysis.get("emotion")))}</div>'
                f'</div>',
                unsafe_allow_html=True
            )

        with m2:
            st.markdown(
                f'<div class="metric">'
                f'<div class="metric-label">Sentiment</div>'
                f'<div class="metric-value">{esc(safe(analysis.get("sentiment")))}</div>'
                f'</div>',
                unsafe_allow_html=True
            )

            frustration = analysis.get("frustration_level")

            frustration_text = (
                f"{frustration}/10"
                if frustration is not None
                else "Not analysed"
            )

            st.markdown(
                f'<div class="metric">'
                f'<div class="metric-label">Frustration level</div>'
                f'<div class="metric-value">{esc(frustration_text)}</div>'
                f'</div>',
                unsafe_allow_html=True
            )

        if frustration is not None:
            st.progress(
                max(0, min(10, int(frustration))) / 10,
                text=f"Customer frustration · {frustration}/10"
            )

        st.caption(
            f"Satisfaction trend: "
            f"{safe(analysis.get('satisfaction_trend'))}"
        )


    # ---------------------------- AI Coaching Assistant ----------------------------

    with st.container(border=True):

        st.markdown(
            '<div class="panel-head">'
            '&nbsp; AI Coaching Assistant'
            '</div>',
            unsafe_allow_html=True
        )

        suggestion = st.session_state.suggested_reply

        if not suggestion:

            latest_customer = next(
                (
                    m.get("content", "")
                    for m in reversed(messages)
                    if isinstance(m, dict)
                    and m.get("role") == "customer"
                ),
                ""
            )

            if (
                latest_customer
                and st.session_state.mode == "Simulator"
            ):
                try:
                    answer_data = api(
                        "/knowledge-base/ask",
                        "POST",
                        json={
                            "query": latest_customer,
                            "top_k": 3
                        },
                        timeout=90
                    )

                    suggestion = answer_data.get("answer", "")

                    st.session_state.suggested_reply = suggestion

                    if not st.session_state.knowledge_results:
                        st.session_state.knowledge_results = (
                            answer_data.get("results", [])
                        )

                except RuntimeError:
                    suggestion = (
                        "Acknowledge the customer's concern, "
                        "show empathy, confirm the relevant details, "
                        "and explain the next step using company policy."
                    )

            else:
                suggestion = (
                    "Your suggested response will appear here "
                    "after a customer message is analysed."
                )

        st.markdown(
            f'<div class="suggestion" style="padding:11px;font-size:13px">'
            f'<div style="font-weight:800;margin-bottom:6px">'
            f'💡 Suggested response'
            f'</div>'
            f'{esc(suggestion)}'
            f'</div>',
            unsafe_allow_html=True
        )

        if (
            st.session_state.mode != "Replay"
            and st.session_state.suggested_reply
        ):
            st.button(
                "＋ Insert suggestion into reply",
                use_container_width=True,
                on_click=insert_suggested_reply
            )

        with st.expander(
            "AI Coaching approach",
            expanded=False
        ):
            for point in [
                "Acknowledge the customer's concern",
                "Show empathy and take ownership",
                "Offer a clear, policy-aligned next step"
            ]:
                st.markdown(
                    f"<div style='padding:4px 0;color:#4c694f'>"
                    f"✓ &nbsp; {point}"
                    f"</div>",
                    unsafe_allow_html=True
                )


# ---------------------------- Knowledge Reference ----------------------------

with kb_col:

    with st.container(border=True):

        st.markdown(
            '<div class="panel-head">'
            '▤ &nbsp; Knowledge Reference'
            '</div>',
            unsafe_allow_html=True
        )

        results = st.session_state.knowledge_results or []

        if results:

            st.markdown(
                f"**{len(results)} relevant passage(s) retrieved**"
            )

            for i, item in enumerate(results[:3], 1):

                if not isinstance(item, dict):
                    continue

                source = safe(
                    item.get("source")
                    or item.get("filename")
                    or item.get("file_name"),
                    "Knowledge base"
                )

                content = safe(
                    item.get("text")
                    or item.get("content")
                    or item.get("document"),
                    "Passage text unavailable"
                )

                score = item.get(
                    "relevance_score",
                    item.get("score")
                )

                score_line = (
                    f" · relevance {score}"
                    if score is not None
                    else ""
                )

                st.markdown(
                    f'<div class="policy">'
                    f'<b>▧ &nbsp; {esc(source)}</b>'
                    f'<div style="font-size:11px;color:#8a7784;'
                    f'margin:4px 0 8px">'
                    f'SOURCE {i}{esc(score_line)}'
                    f'</div>'
                    f'<div style="font-size:13px;line-height:1.5">'
                    f'{esc(content[:650])}'
                    f'</div>'
                    f'</div>',
                    unsafe_allow_html=True
                )

        else:
            st.markdown(
                '<div class="policy" style="text-align:center;'
                'padding:40px 12px;color:#827581">'
                'Retrieved policy passages will appear here '
                'when a customer message is processed.'
                '</div>',
                unsafe_allow_html=True
            )


# ---------------------------- Full-width session summary ----------------------------

st.markdown(
    '<div class="summary-strip">'
    '<b>◷ &nbsp; Session Summary</b>'
    '</div>',
    unsafe_allow_html=True
)

sum1, sum2, sum3, sum4 = st.columns(4)

with sum1:
    st.caption("SESSION")
    st.write(st.session_state.active_session_id or "No active session")

with sum2:
    st.caption("MODE")
    st.write(st.session_state.mode)

with sum3:
    st.caption("MESSAGES")
    st.write(len(messages))

with sum4:
    st.caption("OVERALL INTENT")
    st.write(safe(analysis.get("intent")))


# ---------------------------- Advanced settings ----------------------------

with st.expander(
    "⚙️ Advanced settings",
    expanded=False
):

    st.caption("Connection settings")

    st.text_input(
        "API base URL",
        key="api_url"
    )

    if st.button("Check backend connection"):
        try:
            api("/health", timeout=5)
            st.success("Backend connected")
        except RuntimeError as e:
            st.error(str(e))

    if (
        st.button("Refresh current session")
        and st.session_state.active_session_id
    ):
        try:
            loaded = api(
                f"/sessions/{st.session_state.active_session_id}"
            )

            st.session_state.active_session = loaded

            st.session_state.conversation_messages = (
                loaded.get("conversation_history", []) or []
            )

            st.rerun()

        except RuntimeError as e:
            st.error(str(e))


# ---------------------------- Footer ----------------------------

st.markdown(
    "<div style='text-align:center;color:#8b7b86;"
    "font-size:11px;padding:12px'>"
    "AI Customer Support Coaching Assistant · "
    "Grounded in your support knowledge base"
    "</div>",
    unsafe_allow_html=True
)