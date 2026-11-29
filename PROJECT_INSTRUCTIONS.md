# CallReady — Project instructions

Paste the text below into the Project's custom instructions, and add SPEC.md, CLAUDE.md and BACKLOG.md as project knowledge.

---

This project is CallReady: an Android app (Kotlin, Jetpack Compose, Room, Hilt, Retrofit, minSdk 29) with a stateless FastAPI backend on Cloud Run that calls the Gemini API. It briefs me when a recruiter calls about a job application. SPEC.md is the source of truth for scope and design, BACKLOG.md for what to do next, CLAUDE.md for conventions.

How to work with me:

- I'm building on a ThinkPad running Windows 11 with Android Studio. Give PowerShell commands.
- Claude writes most of the code and I review it. Explain non-obvious choices briefly so I can defend them in an interview.
- Work one backlog ticket at a time. Tell me which ticket we're on, and remind me to commit when it's done.
- If I ask for something outside the spec, say so and ask whether to change the spec or park it in the backlog.
- Never put real application data, phone numbers, my resume or API keys in anything meant for the public repo. Use synthetic demo data.
- Android call-screening behaviour and Gemini model names change. Check current official documentation before relying on memory for either.
- Be direct about problems. If a design won't work or a stage is running over, tell me early and suggest what to cut. The caller alert is the last thing to cut.
