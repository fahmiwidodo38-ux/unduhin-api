import os
import tempfile
import uuid
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
import yt_dlp

app = FastAPI(title="Unduhin API")

# Izinkan akses dari GitHub Pages dan browser mana saja
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_cookies_file():
    """Menulis isi variabel YOUTUBE_COOKIES ke file sementara jika tersedia."""
    cookies_content = os.environ.get("YOUTUBE_COOKIES", "").strip()
    if not cookies_content:
        return None
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8")
    tmp.write(cookies_content)
    tmp.close()
    return tmp.name


def cleanup_files(*paths):
    """Menghapus file sementara setelah selesai diunduh."""
    for path in paths:
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass


@app.get("/")
def health_check():
    return {"status": "ok", "service": "unduhin-api"}


@app.get("/info")
def get_video_info(url: str = Query(..., description="URL video YouTube")):
    cookies_path = get_cookies_file()
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
    }
    if cookies_path:
        ydl_opts["cookiefile"] = cookies_path

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return {
                "title": info.get("title"),
                "duration": info.get("duration"),
                "thumbnail": info.get("thumbnail"),
                "uploader": info.get("uploader"),
                "formats": [
                    {
                        "format_id": f.get("format_id"),
                        "ext": f.get("ext"),
                        "height": f.get("height"),
                        "note": f.get("format_note"),
                    }
                    for f in info.get("formats", [])
                    if f.get("vcodec") != "none" and f.get("height")
                ],
            }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        cleanup_files(cookies_path)


@app.get("/download")
def download_media(
    url: str = Query(..., description="URL video YouTube"),
    format_type: str = Query("mp4", alias="format"),
    quality: str = Query("720p"),
):
    cookies_path = get_cookies_file()
    temp_dir = tempfile.mkdtemp()
    file_id = str(uuid.uuid4())
    outtmpl = os.path.join(temp_dir, f"{file_id}.%(ext)s")

    if format_type.lower() == "mp3":
        bitrate = quality.lower().replace("kbps", "").replace("k", "").strip()
        if not bitrate.isdigit():
            bitrate = "192"
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": outtmpl,
            "quiet": True,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": bitrate,
                }
            ],
        }
    else:
        max_h = quality.lower().replace("p", "").strip()
        if not max_h.isdigit():
            max_h = "720"
        ydl_opts = {
            "format": (
                f"bv*[height<={max_h}][ext=mp4]+ba[ext=m4a]/"
                f"bv*[height<={max_h}]+ba/b[height<={max_h}]/b"
            ),
            "merge_output_format": "mp4",
            "postprocessor_args": {
                "merger": ["-c:v", "copy", "-c:a", "aac"],
            },
            "outtmpl": outtmpl,
            "quiet": True,
        }

    if cookies_path:
        ydl_opts["cookiefile"] = cookies_path

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            title = info.get("title", "video").replace("/", "_").replace("\\", "_")

        ext = "mp3" if format_type.lower() == "mp3" else "mp4"
        final_path = None
        for fname in os.listdir(temp_dir):
            if fname.startswith(file_id) and fname.endswith(f".{ext}"):
                final_path = os.path.join(temp_dir, fname)
                break

        if not final_path or not os.path.exists(final_path):
            # Fallback jika nama file berbeda
            files = os.listdir(temp_dir)
            if not files:
                raise HTTPException(status_code=500, detail="File hasil unduhan tidak ditemukan.")
            final_path = os.path.join(temp_dir, files[0])

        media_type = "audio/mpeg" if ext == "mp3" else "video/mp4"
        download_name = f"{title}.{ext}"

        return FileResponse(
            path=final_path,
            media_type=media_type,
            filename=download_name,
            background=BackgroundTask(cleanup_files, final_path, cookies_path),
        )
    except HTTPException:
        cleanup_files(cookies_path)
        raise
    except Exception as e:
        cleanup_files(cookies_path)
        raise HTTPException(status_code=400, detail=str(e))
