from fastapi import FastAPI, UploadFile, File, Form
import bcrypt
import json
import requests
import os
import logging
from requests.exceptions import RequestException
from dotenv import load_dotenv
load_dotenv()

from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # allow all for testing
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ================================
# Azure Face API Config
# ================================
# Use environment variables for sensitive values. Falls back to previous values for convenience,
# but you should set `AZURE_FACE_ENDPOINT` and `AZURE_FACE_KEY` in production or CI.
ENDPOINT = os.getenv("AZURE_FACE_ENDPOINT")
KEY = os.getenv("AZURE_FACE_KEY")
PERSON_GROUP_ID = os.getenv("AZURE_PERSON_GROUP", "users-group")

# Default model configuration (used to signal clients which model to use)
DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "claude-haiku-4.5")


def headers(content_type: str):
    return {
        "Ocp-Apim-Subscription-Key": KEY,
        "Content-Type": content_type,
    }

# configure simple logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Warn if credentials are missing (safer than hard-coding secrets in source)
if not ENDPOINT or not KEY:
    logger.warning("AZURE_FACE_ENDPOINT or AZURE_FACE_KEY is not set. Azure Face API calls will fail until these are configured as environment variables.")

# ================================
# Users Storage (JSON File)
# ================================
USERS_FILE = "users.json"

if not os.path.exists(USERS_FILE):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        f.write(json.dumps({"users": []}, indent=4))


def load_users():
    with open(USERS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_users(data):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)


# ================================
# Create Person Group (Run Once)
# ================================
@app.get("/create-group")
def create_group():
    check_url = f"{ENDPOINT}/face/v1.0/persongroups/{PERSON_GROUP_ID}"

    # Check if group exists
    try:
        check = requests.get(check_url, headers=headers("application/json"))
    except RequestException as e:
        logger.exception("Network error while checking person group")
        return {"status": "error", "msg": "Network error", "details": str(e)}

    if check.status_code == 200:
        return {"status": "exists", "msg": "Person Group already exists"}

    # Create new group if not exists
    create_url = f"{ENDPOINT}/face/v1.0/persongroups/{PERSON_GROUP_ID}"
    body = {"name": PERSON_GROUP_ID}
    try:
        r = requests.put(create_url, json=body, headers=headers("application/json"))
    except RequestException as e:
        logger.exception("Network error while creating person group")
        return {"status": "error", "msg": "Network error", "details": str(e)}

    if 200 <= r.status_code < 300:
        return {"status": "created", "msg": "New Person Group created"}
    else:
        # return raw text to avoid json() exceptions
        return {"status": "error", "code": r.status_code, "details": r.text}


@app.get("/model")
def get_default_model():
    """Return the configured default model for clients."""
    return {"default_model": DEFAULT_MODEL}



# ================================
# REGISTER (username + password + face)
# ================================
@app.post("/register")
async def register(
    username: str = Form(...),
    password: str = Form(...),
    file: UploadFile = File(...)
):
    users = load_users()

    # check if user exists
    if any(u["username"] == username for u in users["users"]):
        return {"status": "error", "msg": "User already exists"}

    # hash password
    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

    # 1. Create Azure person
    url = f"{ENDPOINT}/face/v1.0/persongroups/{PERSON_GROUP_ID}/persons"
    try:
        person_res = requests.post(url, json={"name": username}, headers=headers("application/json"))
    except RequestException as e:
        logger.exception("Network error creating person")
        return {"status": "error", "msg": "Network error", "details": str(e)}

    try:
        data = person_res.json()
    except Exception:
        return {"status": "error", "msg": "Azure did not return JSON", "raw": person_res.text, "code": person_res.status_code}

    if not (200 <= person_res.status_code < 300) or "personId" not in data:
        return {"status": "error", "msg": "Azure error creating person", "code": person_res.status_code, "details": data}

    person_id = data["personId"]

    # 2. Add face to the person
    img_bytes = await file.read()
    url_face = f"{ENDPOINT}/face/v1.0/persongroups/{PERSON_GROUP_ID}/persons/{person_id}/persistedFaces"
    try:
        face_resp = requests.post(url_face, data=img_bytes, headers=headers("application/octet-stream"))
        if not (200 <= face_resp.status_code < 300):
            return {"status": "error", "msg": "Failed to add face", "code": face_resp.status_code, "details": face_resp.text}
    except RequestException as e:
        logger.exception("Network error adding face")
        return {"status": "error", "msg": "Network error", "details": str(e)}

    # 3. Train
    train_url = f"{ENDPOINT}/face/v1.0/persongroups/{PERSON_GROUP_ID}/train"
    try:
        train_resp = requests.post(train_url, headers=headers("application/json"))
        if not (200 <= train_resp.status_code < 300):
            logger.warning("Train request returned non-2xx: %s", train_resp.text)
    except RequestException as e:
        logger.exception("Network error training person group")
        return {"status": "error", "msg": "Network error", "details": str(e)}

    # 4. Save user
    users["users"].append({
        "username": username,
        "password_hash": hashed,
        "person_id": person_id
    })
    save_users(users)

    return {"status": "success", "person_id": person_id}


# ================================
# LOGIN — Username + Password
# ================================
@app.post("/login-password")
async def login_password(
    username: str = Form(...),
    password: str = Form(...)
):
    users = load_users()

    user = next((u for u in users["users"] if u["username"] == username), None)
    if not user:
        return {"status": "error", "msg": "User not found"}

    if bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
        return {"status": "success", "msg": "Login success"}
    else:
        return {"status": "error", "msg": "Wrong password"}


# ================================
# LOGIN — Face with Liveness
# ================================
@app.post("/login-face")
async def login_face(file: UploadFile = File(...)):
    img = await file.read()

    # 1. Liveness check
    url_live = f"{ENDPOINT}/face/v1.0/liveness/verify"
    try:
        live_resp = requests.post(url_live, data=img, headers=headers("application/octet-stream"))
        try:
            live_res = live_resp.json()
        except Exception:
            return {"status": "error", "msg": "Liveness returned non-JSON", "raw": live_resp.text, "code": live_resp.status_code}
    except RequestException as e:
        logger.exception("Network error during liveness check")
        return {"status": "error", "msg": "Network error", "details": str(e)}

    if not live_res.get("livenessResult", {}).get("isLive", False):
        return {"status": "error", "msg": "Liveness failed", "details": live_res}

    # 2. Detect Face
    url_detect = f"{ENDPOINT}/face/v1.0/detect?returnFaceId=true"
    try:
        detect_resp = requests.post(url_detect, data=img, headers=headers("application/octet-stream"))
        try:
            detect_res = detect_resp.json()
        except Exception:
            return {"status": "error", "msg": "Detect returned non-JSON", "raw": detect_resp.text, "code": detect_resp.status_code}
    except RequestException as e:
        logger.exception("Network error during face detect")
        return {"status": "error", "msg": "Network error", "details": str(e)}

    if not detect_res:
        return {"status": "error", "msg": "No face detected", "details": detect_res}

    face_id = detect_res[0]["faceId"]

    # 3. Identify
    url_identify = f"{ENDPOINT}/face/v1.0/identify"
    body = {
        "personGroupId": PERSON_GROUP_ID,
        "faceIds": [face_id],
        "maxNumOfCandidatesReturned": 1,
        "confidenceThreshold": 0.65
    }

    try:
        id_resp = requests.post(url_identify, json=body, headers=headers("application/json"))
        try:
            id_res = id_resp.json()
        except Exception:
            return {"status": "error", "msg": "Identify returned non-JSON", "raw": id_resp.text, "code": id_resp.status_code}
    except RequestException as e:
        logger.exception("Network error during identify")
        return {"status": "error", "msg": "Network error", "details": str(e)}

    if not id_res or not id_res[0].get("candidates"):
        return {"status": "error", "msg": "Face not recognized", "details": id_res}

    person_id = id_res[0]["candidates"][0]["personId"]

    # 4. Map person to username
    users = load_users()
    username = next(u["username"] for u in users["users"] if u["person_id"] == person_id)

    return {"status": "success", "username": username}
