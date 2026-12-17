# ✦ CAIRN — AI-Powered Code Reading Assistant
 
> **Understand codebases. Explore repositories. Get intelligent, context-aware answers with AI.**
 
CAIRN is a full-stack AI-powered code-reading assistant designed to help developers understand and explore codebases through natural-language interactions.
 
Instead of manually navigating hundreds of files, searching for functions, and tracing code execution, developers can interact with their codebase conversationally and use AI to make code exploration easier.
 
CAIRN combines a modern React interface, a FastAPI backend, repository-aware processing, zip file upload support, and multiple LLM providers to deliver an intelligent code-reading experience.
 
**Live Application:** https://cairnnn.vercel.app/
 
 
 
## 1. Why CAIRN?
 
Understanding an unfamiliar codebase can be challenging.
 
Developers often need to:
 
- Navigate large repositories.
- Understand unfamiliar functions and modules.
- Trace dependencies across files.
- Identify where specific functionality is implemented.
- Understand complex code flows.
- Switch between multiple files to understand a single feature.
 
Traditional code exploration requires considerable manual effort.
 
CAIRN aims to simplify this process through an AI-powered conversational interface. You can work with codebases by either connecting a repository path or uploading a zip archive of your code.
 
Developer → Add a repository path or upload a zip → Codebase processing → Repository understanding and retrieval → Relevant code context → LLM processing → Context-aware response
 

 
## 2. Core Features
 
### (a) AI-Powered Code Reading
 
CAIRN provides a conversational interface for interacting with software repositories.
 
Developers can ask questions about their codebase instead of manually searching through files.
 
Example questions:
 
- Explain the overall architecture of this project.
- Where is user authentication implemented?
- Explain how the API request flows through the application.
- What does this function do?
- How are different modules connected?
- Explain the responsibilities of this file.
 
### (b) Repository and Zip Codebase Understanding
 
CAIRN is designed around repository-level context rather than treating every question as an isolated programming query.
 
You can add a codebase to CAIRN in two ways:
 
- **Repository path** — point CAIRN at a local folder or git repository.
- **Zip archive** — upload a `.zip` file containing your codebase, and CAIRN will extract, index, and process it.
 
The codebase processing workflow helps make relevant code available to the AI system.
 
Repository / Zip Upload → Codebase processing → File and code extraction → Code context preparation → Search and retrieval → Relevant repository context
 
### (c) Context-Aware AI Responses
 
CAIRN uses the retrieved repository context to help generate answers relevant to the developer's actual codebase.
 
The application separates repository understanding from language generation, allowing the AI provider layer to be managed independently.
 
### (d) Multiple LLM Provider Support
 
CAIRN supports multiple LLM providers through a centralized provider configuration.
 
Current configured providers:
 
- Google Gemini
- Groq
- OpenAI
 
The provider order can be configured through environment variables.
 
This modular approach makes it easier to change model configurations and extend provider support.
 
### (e) Authentication and User Management
 
CAIRN includes authentication functionality to provide individual user access.
 
Authentication capabilities include:
 
- User registration
- Email and password login
- Google Sign-In
- JWT-based authentication
- Protected API endpoints
- User profile information
 
User account information is managed through the backend database.
 
### (f) Configurable AI Execution
 
CAIRN provides configuration for controlling AI execution behavior.
 
Examples include:
 
- Maximum execution steps
- Maximum revision attempts
- Test command configuration
- Test execution timeout
- Patch verification settings
 
These settings allow execution behavior to be controlled through environment configuration.
 
### (g) Persistent Database with Neon PostgreSQL
 
CAIRN uses **Neon PostgreSQL** for production database storage.
 
The database currently includes user account information such as:
 
- User ID
- Name
- Email
- Password hash
- Google account identifier
- Profile picture
- Email verification status
- Account creation timestamp
 
SQLite is supported as a local development fallback.
 
 
 
## 3. System Architecture
 
CAIRN follows a modular full-stack architecture.
 
Developer → React + Vite Frontend (Vercel) → HTTP / REST → FastAPI Backend (Render)
 
```text
                                   ┌─────────────────────┐
                                   │   FastAPI Backend   │
                                   │      (Render)       │
                                   └──────────┬──────────┘
                                              │
                    ┌─────────────────────────┼─────────────────────────┐
                    │                         │                         │
                    ▼                         ▼                         ▼
        ┌─────────────────┐     ┌──────────────────┐     ┌────────────────────┐
        │ Authentication  │     │ Repository       │     │ AI Provider Mgmt   │
        │      Layer      │     │   Processing     │     │                    │
        └────────┬────────┘     └────────┬─────────┘     └─────────┬──────────┘
                 │                       │                         │
                 ▼                       ▼                         ▼
   ┌─────────────────────┐    ┌─────────────────┐       ┌─────────────────────┐
   │ Neon PostgreSQL     │    │ Code Context    │       │ Gemini · Groq · Open│
   │   (Production DB)   │    │   Preparation   │       │   AI Provider Layer │
   └──────────┬──────────┘    └──────────┬──────┘       └──────────┬──────────┘
              │                          │                         │
              │                          └──────────┬──────────────┘
              │                                     │
              └─────────────────────────────────────┘
                                             │
                                             ▼
                                        AI Response
                                             │
                                             ▼
                                      Frontend Response
```
 
 

## 4. Code Understanding Workflow
 
CAIRN is designed to make repository exploration more accessible through an AI-assisted workflow.
 
### (a) Repository Processing
 
Repository Input → Repository Processing → Code and File Preparation → Repository Context → Available for Querying
 
### (b) Question Answering
 
Developer Question → Query Processing → Repository Context Retrieval → Relevant Code Context → Prompt Construction → LLM Provider → Context-Aware Answer → Display in CAIRN
 
The retrieval and LLM layers are separated so that model providers can be configured independently of repository processing.
 

## 5. How the Agent Works
 
CAIRN's backend runs an agent loop that reads your codebase before answering. Here is what happens under the hood:
 
1. **Plan** : The LLM reads the repository overview and proposes a short plan: an approach and up to six steps.
2. **Think / Act / Observe** : The agent decides which tool to call, executes it, and observes the result. Available tools include:
   - Search code (semantic + keyword)
   - Find symbol / references
   - Read file with line numbers
   - List directory
   - File outline (functions, classes)
   - Call graph and imports
3. **Critic / Revise** : After drafting an answer, a critic step checks citations and code references. If issues are found, the draft is revised (up to a configured number of times).
4. **Answer** : The final, citation-backed answer is streamed back to the frontend.
 
Question → Plan → Think/Act/Observe (tools) → Draft → Critic/Revise → Answer
 
Developer Question → LLM plans → Agent calls code tools → Draft answer → Critic checks citations → Revise if needed → Final answer
 

 
## 6. Technology Stack
 
| Area | Technology | Purpose |
|---|---|---|
| Frontend | React | User interface |
| Frontend | Vite | Development and build tooling |
| Frontend | JavaScript | Frontend application logic |
| Frontend | CSS | Styling |
| Backend | Python | Backend programming language |
| Backend | FastAPI | REST API framework |
| Backend | Pydantic | Data validation |
| Backend | SQLAlchemy | Database ORM |
| Authentication | JWT | Token-based authentication |
| Authentication | Google Identity Services | Google Sign-In |
| AI | Google Gemini | LLM integration |
| AI | Groq | LLM integration |
| AI | OpenAI | LLM integration |
| Database | Neon PostgreSQL | Production database |
| Database | SQLite | Local database fallback |
| Database Driver | Psycopg | PostgreSQL connectivity |
| Version Control | Git | Source control |
| Version Control | GitHub | Repository hosting |
| Deployment | Vercel | Frontend hosting |
| Deployment | Render | Backend hosting |
| Database Hosting | Neon | Managed PostgreSQL |
 

 
## 7. Database Design
 
CAIRN uses SQLAlchemy models to manage relational application data.
 
### User Model
 
The current `users` table contains:
 
| Column | Description |
|---|---|
| id | Unique user identifier |
| name | User's name |
| email | User's email address |
| password_hash | Hashed password |
| google_sub | Google account identifier |
| picture | Profile picture URL |
| email_verified | Email verification status |
| created_at | Account creation timestamp |
 
### Database Configuration
 
**Local Development — SQLite**
 
```env
DATABASE_URL=sqlite:///./cairn.db
```
 
**Production — Neon PostgreSQL**
 
```env
DATABASE_URL=postgresql://username:password@your-neon-host/neondb?sslmode=require
```
 
The production database is hosted separately from the application server, allowing database records to persist across backend redeployments.
 

 
## 8. Security
 
Security considerations include:
 
- JWT-based authentication.
- Protected backend endpoints.
- Google Sign-In integration.
- Password hashing rather than plaintext password storage.
- Environment-based API key management.
- CORS configuration.
- Production database credentials stored in environment variables.
- `.gitignore` protection for local environment files and runtime data.
- HTTPS for deployed application communication.
 
### Environment Variables
 
Sensitive configuration should be maintained in environment files locally and deployment environment settings in production.
 
**Backend — `backend/.env`**
 
```dotenv
ENVIRONMENT=development
JWT_SECRET=your-secret-key
ACCESS_TOKEN_HOURS=24
GOOGLE_CLIENT_ID=your-google-client-id
GOOGLE_CLIENT_SECRET=your-google-client-secret
DATABASE_URL=sqlite:///./cairn.db
PROVIDER_ORDER=gemini,groq,openai
GEMINI_API_KEY=your-gemini-api-key
GROQ_API_KEY=your-groq-api-key
OPENAI_API_KEY=your-openai-api-key
DATA_DIR=./data
ALLOW_LOCAL_PATHS=true
MAX_REPO_MB=80
MAX_STEPS=12
MAX_REVISIONS=2
EMBEDDINGS=bm25
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
ENABLE_PATCH_VERIFY=false
TEST_COMMAND=pytest -x -q
TEST_TIMEOUT_SECONDS=120
CORS_ORIGINS=http://localhost:5173
```
 
**Frontend — `frontend/.env`**
 
```dotenv
VITE_API_URL=http://localhost:8000
VITE_GOOGLE_CLIENT_ID=your-google-client-id
```
 
> Never commit API keys, passwords, JWT secrets, or production connection strings to GitHub.
 

 
## 9. Local Development Setup
 
```bash
# Clone
git clone https://github.com/sai-hrushita-kolachina/cairn.git
cd cairn
 
# Backend
cd backend
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload
 
# Frontend (new terminal)
cd frontend
npm install
npm run dev
```
 
Backend API: `http://localhost:8000`  
Frontend: `http://localhost:5173`
 

## 10. Application
 
- **CAIRN Workspace:** An interactive workspace where developers can access and explore their repositories.
- **Repository Integration:** Add a repository using its local path or upload a ZIP file to analyze the codebase.
- **AI Code Assistant:** A conversational interface for asking questions and getting context-aware explanations about the codebase.
- **Code Understanding:** Explore files, understand functions, trace code logic, and analyze project structure with AI assistance.
- **Multi-LLM Integration:** Supports Gemini, Groq, and OpenAI for AI-powered code analysis.
- **User Authentication:** Secure registration and login with email/password and Google Sign-In.


## 11. Deployment
 
CAIRN is deployed across three cloud services:
 
```text
Vercel  → Frontend (React)
Render  → Backend (FastAPI)
Neon    → Database (PostgreSQL)
```


 
 
## 12. Future Improvements
 
Potential areas for further development include:
 
- Advanced repository visualization.
- More sophisticated code retrieval and ranking.
- Support for additional programming languages.
- Improved code dependency analysis.
- Repository-wide architecture visualization.
- Persistent cloud storage for repository files and indexes.
- Advanced AI execution monitoring.
- Improved test and patch verification.
- Usage analytics and monitoring.
- Additional LLM provider integrations.
- Enhanced repository search and navigation.
 

 
## 13. Author
 
**Sai Hrushita Kolachina**
 
