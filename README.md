# AI Customer Support Coaching Assistant 🤖

An AI-powered customer support training and coaching platform designed to help support representatives practise customer interactions, retrieve relevant company-policy information, receive response guidance, and review conversation performance.

## 🚀 Overview

The **AI Customer Support Coaching Assistant** combines conversational AI, Retrieval-Augmented Generation (RAG), and a multi-agent workflow to support realistic customer-service training.

The current application uses **Streamlit for the frontend** and **FastAPI for the backend**. It supports three interaction modes:

- **Simulator Mode:** Practise conversations with an AI-generated customer based on a selected scenario and persona.
- **Manual Mode:** Enter customer messages manually and receive analysis, knowledge recommendations, and coaching.
- **Replay Mode:** Review an existing conversation or transcript and analyse it turn by turn.

The assistant is designed to help an agent understand the customer's concern, find relevant support information, prepare an appropriate response, and recognise possible escalation risks. Post-interaction analysis can be used to review the overall conversation and identify areas for improvement.

## ✨ Key Features

- **Multiple Training Modes:** Simulator, Manual, and Replay.
- **Customer Simulation:** Generate customer messages for practice scenarios.
- **Intent and Emotion Analysis:** Analyse customer intent, sentiment, emotion, and frustration signals.
- **Knowledge Base and RAG:** Upload support documents, process their text, and retrieve relevant information.
- **AI Coaching and Suggested Replies:** Generate context-aware response suggestions and coaching feedback.
- **Escalation Monitoring:** Identify signals such as repeated complaints, unresolved issues, strong dissatisfaction, or requests for senior assistance.
- **Post-Interaction Analysis:** Review a conversation summary, resolution quality, frustration indicators, high-risk turns, and improvement recommendations.
- **Session Review:** Review previous session information where session persistence is configured.
- **Knowledge Sources:** Display retrieved passages and source information where available.
- **Analytics and Reporting:** Present session-level insights; report export and visual analytics depend on the enabled implementation.

## 🛠️ Technology Stack

| Component | Technology |
|---|---|
| Frontend | Streamlit |
| Backend | Python, FastAPI |
| API Server | Uvicorn |
| LLM Provider | Groq API |
| Configured Language Model | `openai/gpt-oss-20b` |
| Agent Workflow Orchestration | LangGraph |
| Data Validation | Pydantic |
| PDF Processing | PyPDF |
| Text Embeddings | Sentence Transformers |
| Embedding Model | `all-MiniLM-L6-v2` |
| Vector Database | ChromaDB |
| Environment Configuration | Python dotenv |
| Development Tools | Git, GitHub, Visual Studio Code |

## 🧠 AI Agents and Main Components

The application separates tasks into focused components so that each part of the workflow has a clear responsibility.

| Component / Agent | Responsibility |
|---|---|
| Customer Simulator Agent | Generates customer messages based on the selected scenario and persona. |
| Intent and Emotion Analysis | Estimates the customer's intent, sentiment, emotion, and frustration from conversation turns. |
| Knowledge Agent | Searches the ChromaDB knowledge collection and returns relevant policy or FAQ passages. |
| AI Coaching and Response Assistant | Uses the conversation context and available knowledge to suggest a suitable reply and provide coaching feedback. |
| Escalation Monitor | Checks for escalation indicators and provides risk-related guidance. |
| Summary Agent | Produces a concise summary of the completed conversation. |
| Interaction Analysis | Reviews resolution quality, frustration patterns, high-risk turns, and areas for improvement. |

The exact sequence of components depends on the selected interaction mode and the workflow configured in the application.

## 📚 Knowledge Base and RAG

The knowledge base allows the assistant to use company-specific information instead of relying only on the language model's general knowledge.

### RAG workflow

1. Upload a support-policy or FAQ PDF.
2. Extract text from the document using PyPDF.
3. Split the extracted text into smaller, overlapping chunks.
4. Generate vector embeddings using Sentence Transformers (`all-MiniLM-L6-v2`).
5. Store the chunks and their embeddings in ChromaDB.
6. Convert a user's query into an embedding.
7. Retrieve the most relevant passages from the vector database.
8. Provide the retrieved context to the language model to support a grounded response.
9. Display relevant knowledge passages and source information where supported.

The current project configuration uses a chunk size of approximately **800 characters**, an overlap of approximately **120 characters**, and retrieves up to **three relevant chunks**. These values can be adjusted in the implementation.

## 🔄 Application Workflow

1. The user opens the Streamlit application.
2. The user selects Simulator, Manual, or Replay mode.
3. A customer message is generated, entered, or loaded from a conversation.
4. The backend processes the turn through the relevant workflow components.
5. Intent, sentiment, emotion, and frustration signals are analysed.
6. The Knowledge Agent retrieves relevant passages from ChromaDB when required.
7. The coaching component prepares a suggested response and practical guidance.
8. The Escalation Monitor checks for risk indicators and recommends an intervention when appropriate.
9. The Streamlit interface displays the conversation and the available AI insights.
10. After the conversation, the summary and interaction-analysis components prepare post-session feedback.

## 🏗️ Project Structure

The structure below is a guide to the main application components. File and directory names may differ slightly in the working repository.

```text
ai-coaching-assistant/
├── backend/
│   ├── main.py
│   ├── agents/
│   │   ├── conversation_agent.py
│   │   ├── knowledge_agent.py
│   │   ├── coaching_agent.py
│   │   ├── intent_emotion_agent.py
│   │   ├── escalation_agent.py
│   │   └── summary_agent.py
│   ├── knowledge_base/
│   └── ...
├── frontend/
│   └── streamlit_app_tabs.py
├── support_knowledge/
├── .env
├── .gitignore
├── requirements.txt
└── README.md
```

> **Note:** This is an illustrative structure, not a guarantee that every listed folder or filename exists in the current branch. Refer to the repository for the actual file layout.

## ⚙️ Prerequisites

Before running the application, ensure that you have:

- Python 3.13 or a compatible Python version.
- Git.
- A Groq API key for language-model functionality.
- Internet connectivity for hosted LLM inference.
- A modern web browser.

Node.js and npm are **not required for the current Streamlit frontend**.

## 💻 Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/kulwinder9115/ai-customer-support-coaching-assistant.git
cd ai-customer-support-coaching-assistant
```

If your repository uses a different URL or directory name, use the URL and folder name shown on your GitHub repository page.

### 2. Create and activate a virtual environment

**Windows PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

If the repository contains a `requirements.txt` file, run:

```powershell
pip install -r requirements.txt
```

If dependencies are managed differently in your current branch, follow that branch's dependency configuration.

### 4. Configure environment variables

Create a `.env` file in the project root and add your Groq API key:

```env
GROQ_API_KEY=your_groq_api_key
```

Do not publish your real API key. Keep `.env` out of version control.

### 5. Start the FastAPI backend

From the project root, run:

```powershell
uvicorn backend.main:app --reload
```

The backend API documentation should be available at:

```text
http://127.0.0.1:8000/docs
```

### 6. Start the Streamlit frontend

Open a **separate terminal**, activate the same virtual environment, and run the Streamlit application:

```powershell
streamlit run frontend/streamlit_app_tabs.py
```

If the Streamlit entry-point file is located elsewhere in your current branch, replace the path with its actual location.

Streamlit will display a local application URL in the terminal, usually:

```text
http://localhost:8501
```

## 🧪 Testing

Test the main application workflows using sample, non-confidential data:

- Start the FastAPI backend and check that its API documentation opens.
- Start the Streamlit frontend and verify that the application loads.
- Check the frontend-to-backend connection.
- Run a sample conversation in Simulator mode.
- Enter a sample customer message in Manual mode.
- Load or review a sample transcript in Replay mode.
- Upload a sample support-policy PDF and verify that its text is processed and indexed.
- Ask a question that is answered by the uploaded document and check the retrieved passages.
- Check whether the suggested reply uses the conversation context and relevant knowledge.
- Test repeated complaints or a request for senior assistance to review escalation monitoring.
- Complete a conversation and inspect the post-interaction summary and analysis.
- Review previous-session information where persistence is enabled.

## 🔐 Security and Best Practices

- Store API keys and credentials in environment variables.
- Never commit `.env`, `.venv/`, or other sensitive local files to GitHub.
- Keep `.gitignore` updated to exclude secrets, virtual environments, caches, and local databases.
- Use sample or anonymised conversations during development and demonstrations.
- Do not upload confidential company policies or real customer information to a public repository.
- Validate uploaded files and handle unsupported or invalid documents safely.
- Treat AI-generated sentiment, frustration, and escalation assessments as decision-support signals, not as guaranteed facts.

## ⚠️ Project Status

**Development in progress.**

The project is being developed as part of the **Infosys Springboard Internship 7.0**. Features, agent workflows, analytics, and implementation details may evolve as development continues. Refer to the current development branch for the latest implementation.

## 👥 Contributors

Developed collaboratively as an AI/ML project focused on customer-support training, conversational AI, retrieval-augmented generation, and agent-based workflows.

## 📌 Acknowledgement

This project was developed as part of the Infosys Springboard Internship 7.0. It provided practical experience in integrating language models, building a RAG pipeline, orchestrating AI components, and developing an interactive application using Streamlit and FastAPI.
