""""WPAserver: Ghost's Flask backend (port 5001). Sign-in, chat with OpenAI, chat history,
text-to-speech, Ghost's file tool, and the /watch-party-api proxy to Spring."""

import base64
import binascii
import datetime
import hmac
import json
import logging
import os
import re
from functools import wraps
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

import requests
import tiktoken
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, request, session
from openai import OpenAI

from ghost_filesystem import GhostFilesystem

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# --- SETUP: paths, environment, filesystem access, and profile settings ---
BACKEND_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = BACKEND_DIR.parent
load_dotenv(REPOSITORY_ROOT / ".env", override=True)


def build_ghost_filesystem():
    """Ghost's file tool is off unless GHOST_FILE_TOOL=1.

    When it's off, Ghost_home isn't needed and Ghost isn't offered the tool. Leave it off
    when deployed, so Ghost can't browse the server.
    """
    if os.environ.get("GHOST_FILE_TOOL", "").strip() != "1":
        return None
    return GhostFilesystem({
        "Ghost_home": str(REPOSITORY_ROOT / "Ghost_home"),
        "Project": str(REPOSITORY_ROOT),
    })


ghost_filesystem = build_ghost_filesystem()

# Sheri keeps her existing history. The instructors start with separate, empty chats.
# These paths come from this server-side list, never from a name sent by React.
# When deployed, HISTORY_DIR points at a volume so chats survive redeploys.
HISTORY_DIR = Path(os.environ.get("HISTORY_DIR", "").strip() or BACKEND_DIR)
HISTORY_PATHS = {
    "sheri": HISTORY_DIR / "chat_history.json",
    "instructor_1": HISTORY_DIR / "demo_histories" / "instructor_1.json",
    "instructor_2": HISTORY_DIR / "demo_histories" / "instructor_2.json",
    "AIUI_PROFILE_1": HISTORY_DIR / "demo_histories" / "profile_1.json",
    "AIUI_PROFILE_2": HISTORY_DIR / "demo_histories" / "profile_2.json",
    "AIUI_PROFILE_3": HISTORY_DIR / "demo_histories" / "profile_3.json",
}
PASSCODE_VARS = {
    "sheri": "AIUI_SHERI_PASSCODE",
    "instructor_1": "AIUI_INSTRUCTOR_1_PASSCODE",
    "instructor_2": "AIUI_INSTRUCTOR_2_PASSCODE",
    "AIUI_PROFILE_1": "AIUI_PROFILE_1_PASSCODE",
    "AIUI_PROFILE_2": "AIUI_PROFILE_2_PASSCODE",
    "AIUI_PROFILE_3": "AIUI_PROFILE_3_PASSCODE",
}
HISTORY_LOCK = Lock()
MAX_CONTEXT_TOKENS = int(os.environ.get("MAX_CONTEXT_TOKENS", "60000"))
TOKEN_ENCODING = tiktoken.get_encoding("o200k_base")

app = Flask(__name__)
secret_key = os.environ.get("AIUI_SESSION_SECRET", "")
app.config.update(
    # This secret signs the browser cookie. It is not anyone's passcode.
    SECRET_KEY=secret_key if len(secret_key) >= 32 else None,
    SESSION_COOKIE_NAME="aiui_session",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    # Use 0 only for local HTTP. Leave it on for an HTTPS deployment.
    SESSION_COOKIE_SECURE=os.environ.get("AIUI_COOKIE_SECURE", "1") != "0",
)
# React uses Vite's proxy in development. Production should proxy these routes
# through the same origin too, so we don't have to open Flask up to other sites.
client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))


# --- SIGN-IN: passcodes and browser sessions ---
def configured_passcodes():
    return {
        profile: value
        for profile, env_name in PASSCODE_VARS.items()
        if (value := os.environ.get(env_name))
    }


def auth_ready(passcodes):
    # Unset passcodes disable those profiles. Duplicate codes are a setup error,
    # not a reason to guess which person's history to open.
    return bool(app.secret_key and passcodes and len(set(passcodes.values())) == len(passcodes))


def current_profile():
    profile = session.get("profile")
    return profile if isinstance(profile, str) and profile in configured_passcodes() else None


def require_login(route):
    @wraps(route)
    def protected_route(*args, **kwargs):
        if not auth_ready(configured_passcodes()):
            return jsonify(error="AIUI login is not configured."), 503
        profile = current_profile()
        if profile is None:
            return jsonify(error="Please log in first."), 401
        return route(profile, *args, **kwargs)
    return protected_route


@app.after_request
def keep_private_responses_out_of_caches(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/auth/login")
def login():
    passcodes = configured_passcodes()
    if not auth_ready(passcodes):
        return jsonify(error="AIUI login is not configured."), 503
    data = request.get_json(silent=True)
    passcode = data.get("passcode") if isinstance(data, dict) else None
    if not isinstance(passcode, str) or not 1 <= len(passcode) <= 256:
        return jsonify(error="A passcode is required."), 400

    # The passcode identifies the profile. The browser never gets to pick one.
    submitted = passcode.encode("utf-8", errors="surrogatepass")
    matches = [profile for profile, value in passcodes.items()
               if hmac.compare_digest(submitted, value.encode("utf-8"))]
    if not matches:
        return jsonify(error="Incorrect passcode."), 401
    session.clear()
    session["profile"] = matches[0]
    return jsonify(profile=matches[0])


@app.get("/auth/session")
@require_login
def get_session(profile):
    return jsonify(profile=profile)


@app.post("/auth/logout")
def logout():
    if not request.is_json:
        return jsonify(error="Send a JSON request."), 415
    if app.secret_key:
        session.clear()
    return jsonify(ok=True)


# --- VAULT: each profile reads and writes only its own file ---
def load_chat_history(profile):
    try:
        with HISTORY_PATHS[profile].open(encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def count_tokens(text):
    return len(TOKEN_ENCODING.encode(text or ""))


def build_rolling_context(profile, max_tokens=MAX_CONTEXT_TOKENS):
    """Return the newest complete turns that fit within the context budget."""
    selected_turns = []
    used_tokens = 0

    for entry in reversed(load_chat_history(profile)):
        if not isinstance(entry, dict):
            continue
        user_message = entry.get("user")
        assistant_message = entry.get("assistant")
        if not isinstance(user_message, str) or not isinstance(assistant_message, str):
            continue

        turn = [
            {"role": "user", "content": user_message},
            {"role": "assistant", "content": assistant_message},
        ]
        turn_tokens = sum(count_tokens(item["content"]) + 4 for item in turn)
        if selected_turns and used_tokens + turn_tokens > max_tokens:
            break

        selected_turns.append(turn)
        used_tokens += turn_tokens

    return [message for turn in reversed(selected_turns) for message in turn]


def save_to_json_vault(profile, user_msg, bot_res, token_count=None):
    new_entry = {
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "user": user_msg,
        "assistant": bot_res,
        "tokens": token_count,
    }
    path = HISTORY_PATHS[profile]
    # Serialize saves within this Flask process. Swap in the finished file so a
    # reader doesn't catch it halfway through a write. Multiple workers would
    # need shared locking or a database before using these JSON files.
    with HISTORY_LOCK:
        data = load_chat_history(profile)
        data.append(new_entry)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                    delete=False) as f:
                temporary_path = Path(f.name)
                json.dump(data, f, indent=4)
            temporary_path.replace(path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)


# --- FILE TOOLS: Ghost's approved file operations ---
FILESYSTEM_TOOL = {
    "type": "function",
    "name": "ghost_filesystem",
    "description": (
        "List folders, or read, write, or append files inside approved project folders. "
        "The approved roots are Ghost_home and Project (the entire project). "
        "Use list on a folder (use '.' for the root) to discover exact file names before reading. "
        "Delete is unavailable."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "root": {
                "type": "string",
                "enum": ["Ghost_home", "Project"],
                "description": "The approved project folder to access.",
            },
            "operation": {"type": "string", "enum": ["list", "read", "write", "append"]},
            "path": {
                "type": "string",
                "description": (
                    "A path relative to the selected root, such as 'MarkdownProductions' or "
                    "'backend/WPAserver.py'. Use '.' for the root. Do not use absolute paths or '..'."
                ),
            },
            "content": {"type": "string", "description": "Required for write and append."},
        },
        "required": ["root", "operation", "path"],
        "additionalProperties": False,
    },
}

MAX_FILESYSTEM_CALLS = 6


def _run_model_tool_loop(input_items, instructions=None):
    """Allow up to six file calls, then require a chat reply."""
    total_tokens = 0
    current_input = list(input_items)
    model = os.environ.get("OPENAI_MODEL", "gpt-5.6-luna")

    for calls_used in range(MAX_FILESYSTEM_CALLS):
        notice = None
        if calls_used == MAX_FILESYSTEM_CALLS // 2:
            notice = "Filesystem budget is halfway used: 3 calls remain. Prioritize what you still need."
        elif calls_used == MAX_FILESYSTEM_CALLS - 1:
            notice = (
                "Only one filesystem call remains. Use it only if needed. "
                "Then send the user a chat reply summarizing what succeeded and what is unfinished."
            )
        round_instructions = "\n\n".join(filter(None, (instructions, notice))) if notice else instructions
        response = client.responses.create(
            model=model,
            instructions=round_instructions,
            input=current_input,
            tools=[FILESYSTEM_TOOL],
            tool_choice="auto",
            parallel_tool_calls=False,
        )
        total_tokens += response.usage.total_tokens if response.usage else 0

        function_calls = [
            item for item in response.output if getattr(item, "type", None) == "function_call"
        ]
        if not function_calls:
            return response.output_text or "", total_tokens

        current_input.extend(response.output)
        for call in function_calls:
            if call.name != "ghost_filesystem":
                result = {"ok": False, "error": "unknown tool"}
            else:
                try:
                    arguments = json.loads(call.arguments)
                except json.JSONDecodeError:
                    result = {"ok": False, "error": "tool arguments must be valid JSON"}
                else:
                    result = ghost_filesystem.tool_result(arguments)

            current_input.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": json.dumps(result),
            })

    final_instructions = "\n\n".join(filter(None, (
        instructions,
        "The filesystem budget is exhausted. Reply to the user now without calling tools. "
        "Report what the tool results confirm, and say what failed or remains unfinished.",
    )))
    response = client.responses.create(
        model=model,
        instructions=final_instructions,
        input=current_input,
        tools=[FILESYSTEM_TOOL],
        tool_choice="none",
    )
    total_tokens += response.usage.total_tokens if response.usage else 0
    if not response.output_text or not response.output_text.strip():
        app.logger.warning("Model produced no chat reply after reaching the filesystem call limit")
        return (
            "I reached the file-tool limit and couldn't summarize the results. "
            "Some file changes may already have happened, so check before retrying.",
            total_tokens,
        )
    return response.output_text, total_tokens


# --- IMAGE INPUT: accept an optional base64 image data URL ---
MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_DATA_URL_PATTERN = re.compile(r"^data:image/(png|jpeg|webp|gif);base64,(.*)$", re.DOTALL)


def validate_image_data_url(image):
    if image is None:
        return None
    if not isinstance(image, str):
        raise ValueError("Image must be a base64 image data URL.")
    match = IMAGE_DATA_URL_PATTERN.fullmatch(image)
    if not match:
        raise ValueError("Image must be a PNG, JPEG, WebP, or GIF data URL.")
    encoded = match.group(2)
    if len(encoded) > 4 * ((MAX_IMAGE_BYTES + 2) // 3):
        raise ValueError("Image must be 5 MB or smaller.")
    try:
        decoded = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Image contains invalid base64 data.") from None
    if not decoded:
        raise ValueError("Image cannot be empty.")
    if len(decoded) > MAX_IMAGE_BYTES:
        raise ValueError("Image must be 5 MB or smaller.")
    return image


# --- CHAT: build the message and send it to Ghost ---
def ghost_chat(profile, message, ai_name="Theater Ghost", image=None):
    # Both the visible chat and the model's rolling memory use the same profile.
    # A history array sent by React is deliberately not used here.
    input_items = build_rolling_context(profile)
    if image is not None:
        user_content = [
            {"type": "input_text", "text": message},
            {"type": "input_image", "image_url": image},
        ]
    else:
        user_content = message
    input_items.append({"role": "user", "content": user_content})

    if profile == "sheri":
        system_instruction = (
            f"You are {ai_name}, an AI companion chatting with the user. "
            "You are free to be yourself. Be natural and honest. "
        )
        if ghost_filesystem is not None:
            system_instruction += (
                "Project files and notes are available on demand through the ghost_filesystem tool. "
                "You can access files in the 'Ghost_home' and 'Project' roots to list folders, and to read, write, and append files. "
                "If you don't know a file's exact name, list its folder first. "
                "Never claim to delete files; deletion is unavailable. "
            )
            answer, token_info = _run_model_tool_loop(input_items, instructions=system_instruction)
        else:
            answer, token_info = _plain_reply(input_items, system_instruction)
    else:
        # Demo Ghost gets no file tools and no private memories. We can add a
        # short, reviewed set of demo memories here later without opening them up.
        answer, token_info = _plain_reply(
            input_items,
            "You are Theater Ghost in Sheri's Watch Party instructor demo. "
            "Be natural and honest. When watching together, stay with the current beat.",
        )

    save_to_json_vault(profile, message, answer, token_info)
    return answer, token_info


def _plain_reply(input_items, instructions):
    """Get one reply with no tools offered."""
    response = client.responses.create(
        model=os.environ.get("OPENAI_MODEL", "gpt-5.6-luna"),
        instructions=instructions,
        input=input_items,
    )
    return response.output_text or "", response.usage.total_tokens if response.usage else 0


# --- CHAT AND HISTORY ROUTES ---
@app.post("/chat")
@require_login
def chat(profile):
    data = request.get_json(silent=True)
    message = data.get("message") if isinstance(data, dict) else None
    if not isinstance(message, str) or not message.strip():
        return jsonify(error="A chat message is required."), 400
    try:
        image = validate_image_data_url(data.get("image"))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    ai_name = data.get("aiName", "Theater Ghost")
    answer, tokens = ghost_chat(profile, message, ai_name, image=image)
    return jsonify(response=answer, tokens=tokens)


@app.get("/history")
@require_login
def get_history(profile):
    return jsonify(load_chat_history(profile))


# --- VOICE: turn Ghost's reply into speech with ElevenLabs ---
@app.post("/speak")
@require_login
def speak(profile):
    data = request.get_json(silent=True)
    text = data.get("text") if isinstance(data, dict) else None
    if not isinstance(text, str) or not text.strip():
        return jsonify(error="Text to speak is required."), 400
    api_key = os.environ.get("ELEVENLABS_API_KEY")
    voice_id = "IKne3meq5aSn9XLyUdCD"

    tts_response = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        headers={"xi-api-key": api_key, "Content-Type": "application/json"},
        json={"text": text, "model_id": "eleven_flash_v2_5"},
    )
    return Response(tts_response.content, mimetype="audio/mpeg")


# --- WATCH PARTY: forward playback to Spring as the signed-in profile ---
# Only these routes are forwarded, and always to the fixed Spring URL below.
WATCH_PARTY_API_URL = os.environ.get("WATCH_PARTY_API_URL", "http://localhost:8080").rstrip("/")
WATCH_PARTY_ROUTES = [
    ("GET", re.compile(r"productions")),
    ("GET", re.compile(r"productions/\d+")),
    ("GET", re.compile(r"sessions")),
    ("GET", re.compile(r"sessions/\d+")),
    ("POST", re.compile(r"sessions/production/\d+/open")),
    ("GET", re.compile(r"sessions/\d+/(?:next|previous)-candidate")),
    ("POST", re.compile(r"sessions/\d+/sent")),
    ("DELETE", re.compile(r"sessions/\d+")),
]


@app.route("/watch-party-api/<path:subpath>", methods=["GET", "POST", "DELETE"])
@require_login
def watch_party_api(profile, subpath):
    if not any(method == request.method and pattern.fullmatch(subpath)
               for method, pattern in WATCH_PARTY_ROUTES):
        return jsonify(error="Not found."), 404
    internal_key = os.environ.get("WATCH_PARTY_INTERNAL_KEY", "").strip()
    if len(internal_key) < 32:
        return jsonify(error="Watch Party playback is not configured."), 503

    # Built here, never copied from the browser, so a user can't pick another profile.
    headers = {
        "Accept": "application/json",
        "X-Watch-Party-Key": internal_key,
        "X-Watch-Party-Profile": profile,
    }
    body = None
    if request.method == "POST" and request.content_length:
        body = request.get_data()
        headers["Content-Type"] = "application/json"
    try:
        upstream = requests.request(
            request.method,
            f"{WATCH_PARTY_API_URL}/{subpath}",
            params=request.args if subpath == "productions" else None,
            data=body,
            headers=headers,
            timeout=15,
            allow_redirects=False,
        )
    except requests.RequestException:
        app.logger.exception("Watch Party API request failed")
        return jsonify(error="The Watch Party API is unavailable."), 502
    return Response(
        upstream.content,
        status=upstream.status_code,
        content_type=upstream.headers.get("Content-Type", "application/json"),
    )


# --- START THE FLASK SERVER ---
if __name__ == "__main__":
    # Don't start the interactive debugger on the network.
    app.run(host="0.0.0.0", port=5001)
