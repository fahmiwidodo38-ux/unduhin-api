import os
import tempfile
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
import yt_dlp

app = FastAPI()

# Izinkan frontend GitHub Pages mengakses API ini
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {"status": "ok", "message": "Unduhin API aktif"}

@app.get("/info")
def get_info(url: str = Query(...)):
    try:
        ydl_opts = {"quiet": True, "no_warnings": True, "skip_download": True}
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

@app.get("/download")
def download(
    url: str = Query(...),
    format_type: str = Query("mp4"),
    quality: str = Query("720"),
):
    tmpdir = tempfile.mkdtemp()
    outtmpl = os.path.join(tmpdir, "%(title).80s.%(ext)s")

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
            "format": f"bestvideo[height<={max_h}][ext=mp4]+bestaudio[ext=m4a]/best[height<={max_h}][ext=mp4]/best",
            "merge_output_format": "mp4",
            "outtmpl": outtmpl,
            "quiet": True,
        }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        files = os.listdir(tmpdir)
        if not files:
            raise Exception("File hasil unduhan tidak ditemukan.")
        filepath = os.path.join(tmpdir, files[0])

        def cleanup():
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)

        return FileResponse(
            filepath,
            filename=files[0],
            background=BackgroundTask(cleanup),
        )
    except Exception as e:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(e))
