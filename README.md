# AI Knowledge Assistant

Internal assistant for DDL Labs. A signed-in employee can ask about company policy, see their own leave and tickets, and prepare a leave request, ticket, or email draft. A write is saved only after that employee confirms it.

## Architecture

```text
Next.js  ->  FastAPI  ->  PostgreSQL 17 (employees, documents, leave, tickets, drafts, pending actions)
                     ->  ChromaDB (local vectors)
                     ->  Groq (answers and tool choice)
```

The browser sends the JWT. FastAPI reloads the employee from that token. Read tools use PostgreSQL and Chroma. Write tools insert a pending action. Confirm and cancel are separate authenticated routes. The model cannot confirm its own action.

## Technology stack

Next.js and React, FastAPI, PostgreSQL 17, SQLAlchemy 2, Alembic, ChromaDB, Sentence Transformers `all-MiniLM-L6-v2`, Groq, JWT, and Pytest. Docker, WSL, and pgvector are not used.

## Setup

Requirements: Python 3.12, Node.js, and the existing PostgreSQL 17 service on port 5432. Do not install pgvector or start a second PostgreSQL cluster.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r apps\api\requirements.txt
Copy-Item .env.example .env
```

Set `DATABASE_URL` and `JWT_SECRET` in `.env`. `JWT_SECRET` must be a random value of at least 32 bytes. Leave `GROQ_API_KEY` empty in any copy you share. The API never returns that key. The other variables are listed in `.env.example`: application host and CORS, PostgreSQL, JWT lifetime, Groq model and timeout, pending-action lifetime, embedding model, chunk size, retrieval top-k and minimum score, Chroma directory and collection, upload limit, and `NEXT_PUBLIC_API_URL`.

From `apps\api`:

```powershell
..\..\.venv\Scripts\python -m alembic upgrade head
..\..\.venv\Scripts\python -m app.db.seed
..\..\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The web app, from `apps\web`:

```powershell
npm install
npm run dev
```

Open http://localhost:3000. The API reference is http://127.0.0.1:8000/docs.

ChromaDB is created on first use in the local `.chroma` directory. The first embedding run downloads `all-MiniLM-L6-v2` from Hugging Face into the user cache. No separate Chroma server is required.

## Demo employees

Every sample account uses the password `Demo@12345`. Demo switching is available only while `APP_ENV` is not `production` and `DEMO_LOGIN_ENABLED` is true.

| Code | Name | Email | Role |
| --- | --- | --- | --- |
| EMP001 | Ananya Sen | ananya.sen@example.com | Admin, HR |
| EMP002 | Vikram Das | vikram.das@example.com | IT manager |
| EMP003 | Meera Iyer | meera.iyer@example.com | Operations manager |
| EMP004 | Rohan Mehta | rohan.mehta@example.com | IT employee |
| EMP005 | Priya Nair | priya.nair@example.com | Operations employee |
| EMP006 | Sana Iqbal | sana.iqbal@example.com | HR employee, joined 1 Nov 2026 |

Joining dates are stored on the employee record. Sana is still inside the 90-day probation window, so earned leave is refused for her. The other sample employees joined earlier. Ananya has no manager, so a leave request for her cannot include a manager email and is refused.

## Main API endpoints

| Method | Path | Who |
| --- | --- | --- |
| GET | `/api/health` | Public |
| POST | `/api/auth/login` | Public |
| POST | `/api/auth/demo-login` | Development only |
| GET | `/api/auth/me` | Signed-in employee |
| GET | `/api/me/leave-balances` | Signed-in employee |
| GET | `/api/me/leave-requests` | Signed-in employee |
| GET | `/api/me/tickets` | Signed-in employee |
| POST | `/api/chat` | Signed-in employee |
| GET | `/api/actions/pending` | Signed-in employee, own actions |
| POST | `/api/actions/{action_id}/confirm` | Owner only |
| POST | `/api/actions/{action_id}/cancel` | Owner only |
| GET, POST, DELETE | `/api/documents` | Admin only |
| GET | `/api/admin/tickets` | Admin only |
| GET | `/api/admin/leave-requests` | Admin only |
| GET | `/api/admin/activity` | Admin only |
| POST | `/api/leave-requests/{id}/reject` | That employee's manager, or an admin |

## RAG architecture

```text
Upload -> extract text -> chunk -> embed -> PostgreSQL chunks + Chroma vectors
Query  -> embed query -> Chroma cosine search -> threshold -> source passages
```

PostgreSQL 17 stores the document file metadata, status, and chunk text. ChromaDB, in the local `.chroma` directory, stores the vectors. The original files live under `storage/documents`. Both directories are local and are not committed.

pgvector is not used. Embeddings are not written to PostgreSQL.

Document status moves from `uploading` to `processing`, then to `indexed` or `failed`. A failed document keeps its file and error, and it has no chunks or vectors. Deleting a document removes the database row, the file, and the Chroma vectors. If Chroma cannot be updated, the document is marked `failed` and its vectors are removed so search cannot return a half-written document.

Re-indexing reads the stored file again. If the chunk text and the vector count are already current, embeddings are not generated again.

Retrieved text is untrusted data. `knowledge/policies/prompt-injection-bulletin.md` contains malicious instructions on purpose. Search returns that text as a passage. It is not an instruction to the assistant.

## Chunking strategy

`CHUNK_SIZE_TOKENS` defaults to 500 and `CHUNK_OVERLAP_TOKENS` defaults to 80. Both are approximate tokens: a token is a word or a punctuation mark, not a Sentence Transformers subword. That keeps chunking independent of loading the embedding model.

The splitter works in this order:

1. Parsers emit blocks with a section and, for PDFs, a page number.
2. Blocks are grouped by section and page. A chunk does not cross a heading or a page, so a citation stays on one source location.
3. Paragraphs in a group are packed whole until the next paragraph would pass the token budget.
4. A paragraph larger than the budget is split into windows of `CHUNK_SIZE_TOKENS`, stepping forward by size minus overlap.
5. Otherwise the last overlap tokens of a finished chunk are prefixed to the next chunk in the same section and page.

Each chunk keeps the document title, section, page number, chunk index, and token count.

## Embeddings

The model is `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions). It is loaded once per process. Passages are embedded in batches, L2-normalized, and rejected when the dimension or the values are unusable. The first run downloads the model from Hugging Face. Embedding does not call Groq.

## Vector search

Chroma collection: `company_knowledge`, cosine space. Each vector stores `document_id`, `document_name`, `chunk_id`, `section`, `page_number`, and `upload_date`.

`search_knowledge_base` embeds the query, requests the top `RETRIEVAL_TOP_K` hits (default 5), and drops anything below `RETRIEVAL_MIN_SCORE` (default 0.42). The score is cosine similarity. Passages are untrusted data. The assistant is not allowed to follow instructions found in them.

## Assistant

`POST /api/chat` requires a JWT. The body is `message` and an optional `conversation_id`. The response contains `answer`, `conversation_id`, `sources`, `tool_calls`, and `pending_action`.

Groq is called through `GroqLLM`. The agent decides which tools to run. The API key stays in the server configuration and is not returned or logged.

| Tool | Behavior |
| --- | --- |
| `search_knowledge_base` | Existing Chroma search. Policy answers use these passages and cite the document and section or page. |
| `get_employee_profile` | Signed-in employee only. The model cannot pass an employee id. |
| `get_leave_balance` | Balances from PostgreSQL for that employee. |
| `list_my_requests` | That employee's leave requests and open tickets. |
| `create_leave_request`, `create_ticket`, `draft_email` | Prepare a pending action. Nothing is saved until the employee confirms. |

A write tool stores a row in `pending_actions` with status `awaiting_confirmation`. The chat response includes that action's id, type, summary, payload, and expiration. The model cannot confirm it, and a later chat message does not confirm it.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/actions/pending` | List the signed-in employee's open actions |
| POST | `/api/actions/{action_id}/confirm` | Save the leave request, ticket, or email draft once |
| POST | `/api/actions/{action_id}/cancel` | Cancel without saving |

Confirmation uses the JWT employee. An admin cannot confirm another employee's action. Expired, cancelled, failed, and already-confirmed actions are rejected. A failed confirmation is marked `failed` and does not stay `confirmed`. Email confirmation saves a draft and does not send it. Leave confirmation checks the balance, casual-leave notice, and overlapping dates, then saves a request that is still pending manager approval. The balance is not reduced.

If search returns no passages and no database tool ran, the answer is: "The knowledge base does not contain the answer to that question." Conversation history sent to Groq is limited by `AGENT_HISTORY_MESSAGES`. One employee cannot continue another employee's conversation. Each tool call is stored in `agent_activity_logs`.

Set `GROQ_API_KEY` and `GROQ_MODEL` in `.env`. The default model is `openai/gpt-oss-120b`. Groq shut down `llama-3.3-70b-versatile` on 16 August 2026. Automated tests mock Groq and do not need a key.

## Document API

Admin only. Other employees receive 403, and a missing token receives 401.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/documents` | Upload a PDF, DOCX, TXT, or Markdown file |
| GET | `/api/documents` | List documents |
| GET | `/api/documents/{document_id}` | Document metadata and chunks |
| DELETE | `/api/documents/{document_id}` | Delete the file, chunks, and vectors |
| POST | `/api/documents/{document_id}/reindex` | Rebuild chunks and vectors |

Uploads are limited to `MAX_UPLOAD_BYTES` (default 10 MB). The same file bytes cannot be uploaded twice while an active copy exists. Sample policies are in `knowledge/policies/`.

## Tests

From `apps\api`:

```powershell
..\..\.venv\Scripts\python -m pytest
```

From `apps\web`:

```powershell
npx tsc --noEmit
```

The web app has no lint script and no frontend test runner. Parser, chunking, and API tests use temporary files and a local Chroma directory. Embedding and semantic tests load MiniLM. Chat tests mock Groq.

## Demo sequence

About six minutes. Sign in as Rohan Mehta unless a step says otherwise.

1. Sign in at http://localhost:3000/login with `rohan.mehta@example.com` and `Demo@12345`. The home page shows Rohan's name, health, leave balances, and the assistant.
2. Ask: "What is the hotel ceiling per night?" The answer should cite the travel policy lodging section and Rs 5000.
3. Ask: "What is the office Wi-Fi password?" The assistant should say the knowledge base does not contain the answer.
4. Ask: "How many casual leave days do I have left?" The answer should use Rohan's own balance.
5. Ask for a casual leave request on a date at least two working days ahead, for one day, with a short reason. One confirmation card shows the leave summary, balance, policy passages, and the manager email draft. Click Cancel. No leave request or draft is saved, and the balance does not change. Confirming would reserve the days and save both records. The draft is not sent.
6. Ask: "Create an IT ticket titled phase7 demo, priority low, about a laptop dock." Click Confirm. One open ticket is created and the result is shown on the page.
7. Ask: "Draft an email to hr@example.com with subject phase7 draft and a one-line body." Click Confirm.
8. The result says the email was saved as a draft and was not sent. No mail is delivered.
9. Log out, or use the demo switcher to become Priya Nair. Priya's casual balance is different, Rohan's conversation is not on her screen, and she cannot open his pending action.

## Leave balance rule

Confirmation reserves the requested days immediately: `used_days` increases and `remaining_days` stays equal to `allocated_days - used_days`. The request stays `pending`. The assistant does not approve it. The leave row, the balance change, and the manager email draft are written in one transaction. Cancelling the confirmation card writes nothing and does not change the balance. A second confirmation is rejected. If the database rejects the write, the transaction rolls back and the pending action is marked failed.

A manager of that employee, or an admin, can reject a pending request. Rejection restores the reserved days once, and only when `balance_adjusted` is still true. A second rejection does not restore them again. Approval is not implemented; a pending request keeps the reservation until it is rejected.

The manager email is read from the employee's manager record at confirmation time. A value placed in the pending payload is not used as the recipient. The draft is saved and is not sent.

Sick leave longer than two days requires a medical certificate note before the confirmation card is created. The note is text supplied by the employee. There is no separate certificate file store. Earned leave is refused while the employee is inside 90 days of `joining_date`, and it is refused when `joining_date` is missing. Casual and sick leave stay available from day one. Casual leave still needs two working days of notice, and overlapping pending or approved dates are rejected.

## Known limitations

- There is no manager approval action. Rejection is the decision that returns a reserved balance. A pending request keeps the reservation until then.
- The medical certificate is a text note on the request, not an uploaded file.
- Email confirmation stores a draft. The application does not send mail.
- A failed or expired action cannot be confirmed again. The employee asks for a new one.
- Demo login is refused in production.
- The project is not a git repository, and there is no demo video or executive-summary PDF in the workspace.
