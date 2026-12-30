import os
import shutil
import tempfile
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
import yt_dlp

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_cookie_file():
    cookies_text = os.getenv("YOUTUBE_COOKIES")
    if not cookies_text:
        return None
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8")
    tmp.write(cookies_text)
    tmp.close()
    return tmp.name

@app.get("/")
def home():
    return {"status": "ok", "message": "Unduhin API aktif"}

@app.get("/info")
def get_info(url: str = Query(...)):
    cookie_file = get_cookie_file()
    try:
        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "ignore_no_formats_error": True,
            "extract_flat": False,
        }
        if cookie_file:
            ydl_opts["cookiefile"] = cookie_file
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return {
                "title": info.get("title"),
                "channel": info.get("uploader"),
                "duration": info.get("duration_string") or info.get("duration"),
                "thumbnail": info.get("thumbnail"),
            }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        if cookie_file and os.path.exists(cookie_file):
            os.remove(cookie_file)

@app.get("/download")
def download(
    url: str = Query(...),
    format_type: str = Query("mp4"),
    quality: str = Query("720"),
):
    tmpdir = tempfile.mkdtemp()
    outtmpl = os.path.join(tmpdir, "%(title).80s.%(ext)s")
    cookie_file = get_cookie_file()

    if format_type == "mp3":
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": outtmpl,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": quality if quality.isdigit() else "192",
                }
            ],
            "quiet": True,
        }
  else:
        max_h = quality.replace("p", "") if quality.replace("p", "").isdigit() else "720"
        ydl_opts = {
            "format": f"bv*[height<={max_h}][ext=mp4]+ba[ext=m4a]/bv*[height<={max_h}]+ba/b[height<={max_h}]/b",
            "merge_output_format": "mp4",
            "postprocessor_args": {
                "merger": ["-c:v", "copy", "-c:a", "aac"],
            },
            "outtmpl": outtmpl,
            "quiet": True,
        }

   

    if cookie_file:
        ydl_opts["cookiefile"] = cookie_file

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        files = os.listdir(tmpdir)
        if not files:
            raise Exception("File hasil unduhan tidak ditemukan.")
        filepath = os.path.join(tmpdir, files[0])

        def cleanup():
            shutil.rmtree(tmpdir, ignore_errors=True)
            if cookie_file and os.path.exists(cookie_file):
                os.remove(cookie_file)

        return FileResponse(
            filepath,
            filename=files[0],
            background=BackgroundTask(cleanup),
        )
    except Exception as e:
        shutil.rmtree(tmpdir, ignore_errors=True)
        if cookie_file and os.path.exists(cookie_file):
            os.remove(cookie_file)
        raise HTTPException(status_code=400, detail=str(e))
