# Azure Face API + React Frontend Setup

A full-stack application for user registration and login using Azure Face API with a React frontend supporting Windows, Android, and iOS.

## Quick Start

### Prerequisites
- Python 3.8+
- Node.js 14+
- Azure subscription with Face API resource
- ngrok (for mobile testing with HTTPS)

### 1. Backend Setup

**Set environment variables (PowerShell):**
```powershell
$env:AZURE_FACE_ENDPOINT = 'https://your-resource.cognitiveservices.azure.com'
$env:AZURE_FACE_KEY = 'YOUR_AZURE_FACE_SUBSCRIPTION_KEY'
$env:DEFAULT_MODEL = 'claude-haiku-4.5'
```

Replace values with your actual Azure Face API credentials from Azure Portal.

**Start the backend:**
```powershell
cd C:\Users\mirza\OneDrive\Desktop\Azure_API
uvicorn Azure_API:app --reload --host 0.0.0.0 --port 8000
```

Verify it's working:
```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/model
# Should return: {"default_model":"claude-haiku-4.5"}
```

### 2. Frontend Setup

**Start the frontend (PowerShell):**
```powershell
cd C:\Users\mirza\OneDrive\Desktop\Azure_API\my_frontend\my_frontend
$env:REACT_APP_API_BASE_URL = 'http://10.200.101.242:8000'
$env:HOST = '0.0.0.0'
npm start
```

Replace `10.200.101.242` with your actual PC IP address (find it with `ipconfig`).

**On your PC browser:**
- Desktop/localhost: http://localhost:3000 (camera works, secure)
- LAN IP: http://10.200.101.242:3000 (file input fallback, "Not Secure" warning)

### 3. Mobile Testing

#### Option A: LAN HTTP (Simple, no camera on iOS)
Works on Android with file-input fallback.

1. Ensure backend running:
   ```powershell
   uvicorn Azure_API:app --reload --host 0.0.0.0 --port 8000
   ```

2. Ensure frontend running with LAN IP:
   ```powershell
   $env:REACT_APP_API_BASE_URL = 'http://10.200.101.242:8000'
   $env:HOST = '0.0.0.0'
   npm start
   ```

3. On your phone (same Wi-Fi):
   - Open: `http://10.200.101.242:3000`
   - Use file input to capture/upload photos
   - Ignore "Not Secure" warning (HTTP is OK for local testing)

#### Option B: ngrok HTTPS (Recommended for iOS, if free tier allows)
Serves over HTTPS so iOS/Android getUserMedia works.

**Limitation:** ngrok free tier only allows one tunnel at a time. For simultaneous frontend + backend, use a paid plan.

1. Install ngrok: https://ngrok.com/download
2. Get auth token: https://dashboard.ngrok.com/get-started/your-authtoken
3. Configure ngrok:
   ```powershell
   cd C:\Users\mirza\OneDrive\Desktop\ngrok
   .\ngrok.exe config add-authtoken YOUR_AUTH_TOKEN
   ```

4. Expose backend (or frontend):
   ```powershell
   .\ngrok.exe http 8000
   # or
   .\ngrok.exe http 3000
   ```

5. Use the printed `https://...` URL on your phone.

**Note:** If you need both frontend and backend over HTTPS simultaneously, upgrade ngrok to a paid plan.

## Troubleshooting

### Phone shows "took too long to respond"
- Confirm PC and phone are on **same Wi-Fi network**
- Confirm frontend is bound to `0.0.0.0` (check `$env:HOST = '0.0.0.0'`)
- Allow firewall: Run as Admin:
  ```powershell
  New-NetFirewallRule -DisplayName "Allow Port 3000" -Direction Inbound -LocalPort 3000 -Protocol TCP -Action Allow
  New-NetFirewallRule -DisplayName "Allow Port 8000" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow
  ```

### Camera not opening on phone
- **HTTP LAN:** Shows file-input fallback (no live camera). This is by design — browsers block camera on insecure HTTP contexts.
- **HTTPS (ngrok):** Camera should work. Ensure frontend URL uses `https://...`
- **iOS Safari:** Requires HTTPS (ngrok) for camera access.

### Backend returns "Network error"
- Verify `AZURE_FACE_ENDPOINT` and `AZURE_FACE_KEY` are set:
  ```powershell
  echo $env:AZURE_FACE_ENDPOINT
  echo $env:AZURE_FACE_KEY
  ```
- Test connectivity to Azure:
  ```powershell
  Invoke-WebRequest -Uri $env:AZURE_FACE_ENDPOINT -UseBasicParsing
  ```

### Frontend won't compile / ESLint errors
- Check React version compatibility in `package.json`
- Clear node_modules and reinstall:
  ```powershell
  rm -r node_modules
  npm install
  npm start
  ```

## API Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/model` | GET | Returns default model (e.g., "claude-haiku-4.5") |
| `/create-group` | GET | Create/check Azure Face person group |
| `/register` | POST | Register user with face + password |
| `/login-password` | POST | Login with username + password |
| `/login-face` | POST | Login with face recognition |

## Environment Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `AZURE_FACE_ENDPOINT` | Azure Face API endpoint | `https://myresource.cognitiveservices.azure.com` |
| `AZURE_FACE_KEY` | Azure Face subscription key | Your API key from Azure Portal |
| `AZURE_PERSON_GROUP` | Person group ID in Azure | `users-group` (default) |
| `DEFAULT_MODEL` | Default AI model for clients | `claude-haiku-4.5` (default) |
| `REACT_APP_API_BASE_URL` | Frontend API base URL | `http://10.200.101.242:8000` or ngrok HTTPS URL |
| `HOST` | React dev server bind address | `0.0.0.0` (listen on all interfaces) |

## File Structure

```
Azure_API/
├── Azure_API.py              # FastAPI backend
├── users.json                # User storage
├── my_frontend/
│   └── my_frontend/
│       ├── package.json
│       ├── src/
│       │   ├── api.js        # Axios client (uses REACT_APP_API_BASE_URL)
│       │   ├── App.js
│       │   ├── components/
│       │   │   └── WebcamCapture.js  # Camera + file input component
│       │   ├── pages/
│       │   │   ├── Login.js
│       │   │   └── Register.js
```

## Development Notes

### Camera Component (`WebcamCapture.js`)
- Uses `navigator.mediaDevices.getUserMedia()` when available + in secure context (HTTPS or localhost)
- Falls back to file input (`<input type="file" capture="environment">`) for insecure contexts
- Supports front/back camera switching on mobile
- Shows helpful error messages if permissions denied

### Backend (`Azure_API.py`)
- Uses Azure Face API for face recognition and liveness detection
- Stores user data in `users.json` (not production-grade; use a real database)
- Passwords hashed with bcrypt
- CORS enabled for all origins (`["*"]`) for dev; restrict in production
- All external API calls wrapped with error handling

### API Base URL Configuration
The frontend reads `REACT_APP_API_BASE_URL` environment variable:
- Not set: defaults to `http://127.0.0.1:8000` (localhost)
- Set to LAN IP: `http://10.200.101.242:8000` (LAN testing)
- Set to ngrok URL: `https://abc-1234.ngrok.io` (HTTPS testing)

## Next Steps

1. **For production:**
   - Move user data to a proper database (PostgreSQL, MongoDB)
   - Use HTTPS + valid SSL certificate (not ngrok)
   - Restrict CORS to specific origins
   - Add input validation and rate limiting
   - Deploy backend to Azure App Service or similar
   - Deploy frontend to Azure Static Web Apps or Vercel

2. **For native apps:**
   - Convert to React Native for iOS/Android App Store
   - Or wrap as PWA (Progressive Web App) for installable web app

3. **For Anthropic Claude integration:**
   - Add `/chat` endpoint that proxies requests to Anthropic API
   - Use `DEFAULT_MODEL` environment variable to select model version

## Support

For issues, check:
- Backend logs: Watch the uvicorn console for errors
- Frontend console: Open DevTools in browser (F12) and check Console/Network tabs
- Phone browser console: Android Chrome DevTools can be accessed via `chrome://inspect`
