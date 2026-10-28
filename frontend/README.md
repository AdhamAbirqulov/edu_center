# IELTS CAMP frontend

Responsive React dashboard for the education center API. The visual identity follows the supplied IELTS CAMP badge: deep red, white, circular crest details, and the “Dream · Prepare · Achieve” tagline. The SVG brand asset lives in `public/ielts-camp-logo.svg`.

## Run locally

1. Start the Django API from the project root:

   ```powershell
   .\venv\Scripts\python.exe manage.py runserver
   ```

2. In another terminal, open this folder and install the frontend packages once:

   ```powershell
   cd frontend
   npm install
   Copy-Item .env.example .env
   npm run dev
   ```

3. Add the Vite origin to `DJANGO_CORS_ALLOWED_ORIGINS` in the backend `.env`:

   ```text
   DJANGO_CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
   ```

The default API address is `http://127.0.0.1:8000/api/v1`. Set `VITE_API_URL` in `frontend/.env` to change it. The frontend stores JWT access and refresh tokens in local storage, refreshes access tokens when needed, and uses the current backend roles and endpoints.

## Included screens

- Login for phone number and password
- Role-aware overview and group list
- Admin directories for students and teachers, with account creation
- Subject listing and admin subject creation
- Admin group creation and teacher assignment
- Group attendance marking for present, late, absent, and excused

