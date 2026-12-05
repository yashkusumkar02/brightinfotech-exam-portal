# BrightInfoTech Python Examination Portal — Complete Beginner's Guide (From Zero to Conducting Exams)

This guide is written in plain, simple steps so **anyone**—even with zero prior cloud or database experience—can set up everything from scratch, connect **Supabase**, **Gemini AI**, and **Email**, create batches & students, generate unique question papers from the same syllabus, and conduct a real online Python exam.

---

## Part 1: What You Need Installed on Your Laptop

1. **Python 3.10 or newer** (https://www.python.org/downloads/ — during install on Windows, check **"Add Python to PATH"**).
2. **Node.js 18 or newer** (https://nodejs.org/ — choose LTS).
3. **pnpm** (run once in PowerShell after installing Node.js):
   ```powershell
   npm install -g pnpm
   ```

Verify everything in PowerShell:
```powershell
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal
.\check-setup.ps1
```

---

## Part 2: Setup Database (Choose Option A: Local SQLite OR Option B: Supabase Cloud)

### Option A — Easiest for Local Laptop Testing (SQLite)
No extra account needed. Your `.env` file already uses:
```env
DATABASE_URL=sqlite:///./brightinfotech_local.db
```
Tables are created automatically when you start the backend.

---

### Option B — Production / Cloud Database with Supabase (PostgreSQL + RLS)

Follow these exact steps to connect **Supabase**:

1. **Create a free Supabase account & project**
   - Go to https://supabase.com and click **Start your project**.
   - Click **New Project**, name it `brightinfotech-exams`, create a **Database Password** (save this password somewhere safe!), pick the region closest to you, and click **Create new project**.
   - Wait ~1–2 minutes until the project status says **Active**.

2. **Create All 17 Tables & Security Policies in Supabase**
   - In the left sidebar of your Supabase project, click **SQL Editor** -> **New query**.
   - Open each file below from your project folder, copy all its SQL text, paste into Supabase SQL Editor, and click **Run** **in this exact order**:
     1. `database/migrations/001_schema.sql` (creates all 17 tables and indexes)
     2. `database/migrations/002_rls_policies.sql` (enables Row Level Security policies)
     3. `database/migrations/003_admin_ai_key_settings.sql` (adds encrypted AI key & verification columns)
     4. `database/seed/seed_admin.sql` (inserts default institute settings)
   - Click **Table Editor** in the left sidebar to confirm you see tables like `admins`, `students`, `batches`, `exams`, `question_bank`, `exam_access_codes`, etc.

3. **Get Your Supabase Connection String**
   - Click **Project Settings** (gear icon at bottom-left) -> **Database** (or click the **Connect** button at the top of the dashboard).
   - Select **Transaction pooler** (recommended for FastAPI/Render) or **Session pooler**.
   - Copy the URI, which looks like:
     `postgresql://postgres.abcdefghijkl:[YOUR-PASSWORD]@aws-0-ap-south-1.pooler.supabase.com:6543/postgres`
   - Change the start from `postgresql://` to `postgresql+psycopg://` and replace `[YOUR-PASSWORD]` with your Supabase database password!
   - Example:
     ```env
     DATABASE_URL=postgresql+psycopg://postgres.abcdefghijkl:MyRealDbPass123@aws-0-ap-south-1.pooler.supabase.com:6543/postgres
     ```

4. **Optional Supabase Keys (for reference/deployment)**
   - In **Project Settings -> API**, copy:
     - `Project URL` -> `SUPABASE_URL`
     - `anon public` key -> `SUPABASE_ANON_KEY`
     - `service_role` key -> `SUPABASE_SERVICE_ROLE_KEY`

---

## Part 3: Setup Email Invitations (Resend) & Python Sandbox

### 1. Email Invitations with Resend (Optional — Has Built-In Manual Fallback!)
- **If you want automated emails sent to students:**
  1. Create a free account at https://resend.com (free tier: 3,000 emails/month).
  2. Go to **API Keys** -> **Create API Key** -> copy the key (`re_...`).
  3. Put it in your `.env`:
     ```env
     EMAIL_PROVIDER=resend
     RESEND_API_KEY=re_your_actual_resend_key
     EMAIL_FROM=BrightInfoTech Exams <exams@yourdomain.com>
     ```
     > **Important:** Resend requires you to verify your domain under **Domains** in Resend before emailing arbitrary student email addresses. Without a verified domain, Resend only allows sending to your own Resend account email (`onboarding@resend.dev` test sender).
- **If you don't have a domain or Resend key yet:**
  - Leave `RESEND_API_KEY=` blank in `.env`.
  - Everything still works! When you generate invitations, the portal shows every student's **Exam Link** and **Unique Access Code** with a one-click **Copy Invite** button so you can send it on WhatsApp/Telegram/email manually.

### 2. Python Code Execution Sandbox
- **On your laptop (`SANDBOX_MODE=local_isolated`):** Works immediately! Student Python code runs in an isolated `python -I` child process with restricted modules (`os`, `subprocess`, `socket`, `open`, `eval`, `exec` blocked), timeouts, and output caps.
- **For live cloud deployment (`SANDBOX_MODE=judge0` or `remote_sandbox`):**
  - **Option 1 (Judge0 CE via RapidAPI):** Subscribe at RapidAPI Judge0 CE, set `SANDBOX_MODE=judge0`, `JUDGE0_API_URL=https://judge0-ce.p.rapidapi.com`, `JUDGE0_API_KEY=<your-key>`.
  - **Option 2 (Self-hosted Docker Sandbox):** Deploy `sandbox/Dockerfile` (e.g., on Render/Fly.io/VPS), set `SANDBOX_MODE=remote_sandbox`, `SANDBOX_SERVICE_URL=https://your-sandbox-url`, and `SANDBOX_API_TOKEN=<random-token>`.

---

## Part 4: Configure `.env` & Install From Scratch

If setting up on a brand-new laptop:

1. **Create `.env` from template**:
   ```powershell
   cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal
   copy .env.example .env
   ```

2. **Install Backend packages**:
   ```powershell
   cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\backend
   python -m venv .venv
   .venv\Scripts\pip.exe install -r requirements-dev.txt
   ```

3. **Install Frontend packages**:
   ```powershell
   cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\frontend
   pnpm install
   ```

4. **Generate strong secret keys** (run and paste into `.env`):
   ```powershell
   cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\backend
   .venv\Scripts\python.exe -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(36)); print('ACCESS_CODE_HMAC_SECRET=' + secrets.token_urlsafe(36))"
   ```
   Open `.env` and replace `JWT_SECRET_KEY=...`, `ACCESS_CODE_HMAC_SECRET=...`, and `DATABASE_URL=...` (SQLite or Supabase URI).
   *(Note: You do **NOT** put your Gemini API key in `.env` — you upload it securely inside the Admin Settings page!)*

5. **Create your Admin Login Account (Run Once)**:
   ```powershell
   cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\backend
   .venv\Scripts\python.exe scripts\seed_admin.py --email admin@brightinfotech.com --name "BrightInfoTech Admin"
   ```
   Type a strong password (minimum 8 characters) when prompted.

---

## Part 5: Run the Backend and Frontend

Open **two PowerShell windows**:

**Terminal 1 — Backend API (`http://localhost:8000`)**
```powershell
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend Website (`http://localhost:5173`)**
```powershell
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\frontend
pnpm dev
```

Quick health check in your browser:
- Open `http://localhost:8000/health` -> should show `{"status":"healthy", ...}`.
- Open `http://localhost:5173/admin/login` -> Admin Login page.
- Open `http://localhost:5173/login` -> Student Login page.

---

## Part 6: Step-by-Step Guide to Conducting Your First Exam

### Step 1: Log In as Admin & Connect Grok AI
1. Go to `http://localhost:5173/admin/login` and log in with your Admin email and password.
2. Click **Settings** in the left sidebar.
3. Get an API key from **xAI Grok** (`https://console.x.ai`, key starts with `xai-...`) or **Groq** (`https://console.groq.com`, key starts with `gsk_...`).
4. Under **AI Provider & API Key Configuration**:
   - **AI Provider**: `xAI Grok (Responses API)` (or `Groq (Fast LPU Inference)` if using a `gsk_` key)
   - **AI Model**: `grok-4.7` (or `llama-3.3-70b-versatile` for Groq)
   - Paste your API key into **Upload or Paste API Key** (or click **Load from `.txt` / `.env` file**).
   - Click **Test Entered Key** to check it immediately, or **Save & Test Connection** to store it encrypted in the database and verify it.
   - Wait for the green badge: **`Connected (Verified)`**. *(Your key is encrypted inside the database and never exposed back to the browser.)*

---

### Step 2: Create a Batch
1. Click **Batches** in the left sidebar.
2. Click **+ New Batch**.
3. Enter:
   - **Batch Name**: e.g. `Python Morning Batch - Dec 2026`
   - **Course Name**: `Python Programming`
   - **Start Date** & optional description.
4. Click **Save**.

---

### Step 3: Add Students (One-by-One or Bulk CSV)
> Students **cannot** register themselves on the website. Only you (Admin) can create student accounts.

#### Method A — Add One Student
1. Click **Students** in the left sidebar -> **+ Add Student**.
2. Fill in **Full Name**, **Username** (e.g. `aarav_s`), and **Email** (this is where their exam invite email is sent!).
3. Click **Generate** next to Password to auto-create a strong temporary password.
4. Under **Assign Batches**, check `Python Morning Batch - Dec 2026`.
5. Click **Create Student**.
6. A green banner appears at the top showing the student's **Username** and **Temporary Password** with a **Copy** button — share these login credentials with your student!

#### Method B — Bulk Import from Excel / CSV
1. Create a `.csv` file with columns:
   ```csv
   full_name,username,email,phone
   Aarav Sharma,aarav_s,aarav@example.com,9876543210
   Priya Patel,priya_p,priya@example.com,9876543211
   Rohan Verma,rohan_v,rohan@example.com,9876543212
   ```
2. Click **Import CSV**, choose your batch, upload the `.csv` file, and click **Upload & Import**.

---

### Step 4: Generate Questions for Your Syllabus (So Every Student Gets Different Questions!)

**Important Tip for Different Question Papers on the Same Syllabus:**
If an exam gives each student **5 MCQs + 2 Output + 2 Debugging + 1 Coding**, and you have **10 students**, your Question Bank should have **more** than 5 MCQs (for example, **15–20 MCQs, 5–6 Output, 5–6 Debugging, 3–4 Coding**) on those completed topics! That way, the allocator picks a **unique combination** for each student from the same syllabus!

1. Click **AI Question Gen** in the left sidebar.
2. Paste your syllabus prompt from ChatGPT (or edit the sample prompt), for example:
   ```text
   Course: Python Programming
   Completed Topics:
   1. Variables
   2. Data Types
   3. Conditional Statements
   4. For Loops
   5. Functions
   Difficulty: Medium
   MCQ: 15
   Output-Based: 6
   Debugging: 6
   Coding Questions: 3
   Total Marks: 50
   ```
3. Click **Auto-Parse Prompt** -> **Generate Questions for Review**.
4. Review every generated question: edit text, delete unwanted ones, or click **Regenerate** on individual questions.
5. Click **Approve & Save All to Bank**. *(Nothing is ever shown to students until you approve it!)*
6. You can also view, filter, or manually add questions with custom test cases anytime in **Question Bank**.

---

### Step 5: Create the Examination & Allocate Different Papers per Student

1. Click **Examinations** -> **+ Create Exam**.
2. Fill in:
   - **Exam Title**: e.g. `Python Fundamentals Assessment 1`
   - **Course Name**: `Python Programming`
   - **Assign Batch**: select `Python Morning Batch - Dec 2026`
   - **Syllabus Topics**: e.g. `Variables, Data Types, Conditional Statements, For Loops, Functions`
   - **Date**, **Start Time**, **End Time**, **Duration (m)** (e.g. `45`), **Total Marks** (e.g. `30`), **Passing Marks** (e.g. `12`)
   - **Question Counts per Student**: e.g. `MCQs: 5`, `Output: 2`, `Debugging: 2`, `Coding: 1`
   - Keep **Randomize Question Order** and **Randomize MCQ Options** checked.
3. Click **Save Draft**.
4. On the exam card, click **Allocate Papers**:
   - The backend deterministically assigns each student in the batch a **different question combination** covering the same syllabus topics, same difficulty, and exact same total marks (`30`).
   - If the Question Bank doesn't have enough approved questions, the portal alerts you with the exact shortfall (e.g., `mcq: need 5, have 3`).
5. Click **Preview** to inspect Student A's paper vs Student B's paper and confirm each student has a unique paper saved before the exam begins!

---

### Step 6: Publish Exam & Send Unique Access Codes by Email

1. Click **Go Live** (for immediate exam) or **Schedule** (for a scheduled window).
2. Click **Invitations & Codes**.
3. What happens automatically:
   - For **every assigned student**, the backend generates a cryptographically random, single-use access code (e.g. `BIT-7K9P-M2Q4`), stores **only its HMAC-SHA256 hash** in `exam_access_codes`, and links it strictly to that student + that exam.
   - If `RESEND_API_KEY` is configured in `.env`, Resend sends each student an individual branded email containing:
     - Exam Title, Date, Time, Duration, Marks
     - Direct **Exam Link** (`http://localhost:5173/student/exams/<exam_id>`)
     - Their **personal single-use Access Code**
   - In the popup modal, you also see each student's email status (`sent` or `skipped_no_credentials`) and a **Copy Invite** button for manual sharing if needed.

---

### Step 7: How a Student Logs In & Takes Their Individual Exam

1. Student opens the **Exam Link** from their email (or visits `http://localhost:5173/login`).
2. Student signs in with the **Username/Email** and **Password** you gave them in Step 3.
3. On their **Student Dashboard**, they see their Student ID, Batch, and the Live/Upcoming Exam card -> they click **Start Examination**.
4. On the **Pre-Exam Check** screen:
   - They click **Enable Camera Preview** (browser asks for **Camera ONLY — microphone is NEVER requested**).
   - They enter **their unique Access Code** from their email (if Student B tries Student A's code, the backend rejects it with `403`).
   - They check the privacy consent box and click **Start Examination Now**.
5. Inside the **3-Panel Exam Room**:
   - **Left Panel**: Question numbers with status colors (Answered, Marked for Review, Not Answered, Not Visited).
   - **Center Panel**: MCQs/Output/Debugging questions, OR the **Monaco Python 3 Editor** with custom `stdin` input, **Run Code** console, and **Submit Answer** (evaluates against public + hidden test cases).
   - **Right Panel**: Server-synced countdown timer (refreshing the page keeps the exact remaining time and the exact same allocated paper!), live camera preview, progress bar, and **Submit Examination**.
   - If the timer hits `00:00`, the exam auto-submits automatically.

---

### Step 8: Review Results, Release to Students & Download PDF Reports

1. In the Admin Dashboard, click **Results & Analytics**.
2. Review every student's MCQ score, Coding score, Total %, Pass/Fail, and time taken.
3. Click the exam's visibility pill at the top (**Hidden** -> **Released**) when you want students to see their scores.
4. Click **PDF** on any row (or students can click **Download PDF Report** from their dashboard) to download the official BrightInfoTech result sheet.
