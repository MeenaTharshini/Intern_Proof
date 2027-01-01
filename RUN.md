# Run without Docker (Windows)
1. Install Python 3.12, Node.js 20+, and MongoDB Community Server (keep "Install as a Service" ticked).
2. Double-click `start.bat`, then open http://localhost:5173.

For MongoDB Atlas, put your connection string in `backend/.env` as `MONGODB_URL` and restart.

Flow: register, create cohort, submit project, analyse, approve questions, create answer link,
student answers, review evidence, finalise, download PDF.
