"""Bounded actual media/container verification of private upload files."""
import json, subprocess, warnings, struct
from PIL import Image

IMAGE_FORMATS = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}
AUDIO_FORMATS = {
    "audio/mp4": "mov", "audio/x-m4a": "mov", "audio/mpeg": "mp3",
    "audio/wav": "wav", "audio/webm": "matroska", "audio/aac": "aac",
    "audio/mp4a-latm": "loas",
}
MAX_IMAGE_PIXELS = 24_000_000

class InvalidMedia(ValueError):
    pass

class MediaUnavailable(RuntimeError):
    pass

def container_bounds(path,mime):
    """Cheap structural bounds for common RIFF and ISO-BMFF recorder output."""
    size=path.stat().st_size
    with path.open("rb") as f:
        header=f.read(12)
        if mime=="audio/wav" and len(header)==12 and header[:4]==b"RIFF":
            if header[8:12]!=b"WAVE" or struct.unpack("<I",header[4:8])[0]+8>size:
                raise InvalidMedia("truncated WAV container")
        if mime in {"audio/mp4","audio/x-m4a"}:
            # MP4 atom sizes must fit within the file. Read only top-level
            # headers, never scan mdat. A size of zero runs to EOF.
            offset=0; boxes=0; ftyp=False
            while offset<size:
                boxes+=1
                if boxes>10000: raise InvalidMedia("too many MP4 boxes")
                f.seek(offset)
                box=f.read(8)
                if len(box)!=8: raise InvalidMedia("truncated MP4 box")
                n,kind=struct.unpack(">I4s",box);header_size=8
                if n==1:
                    ext=f.read(8)
                    if len(ext)!=8: raise InvalidMedia("truncated MP4 box")
                    n=struct.unpack(">Q",ext)[0];header_size=16
                elif n==0: n=size-offset
                if n<header_size or n>size-offset: raise InvalidMedia("truncated MP4 box")
                if kind==b"ftyp":
                    brand=f.read(4)
                    if len(brand)!=4 or brand==b"qt  ": raise InvalidMedia("not MP4 audio")
                    ftyp=True
                offset+=n
            if not ftyp: raise InvalidMedia("MP4 branding missing")

def validate_media(path, mime):
    if mime in IMAGE_FORMATS:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(path, formats=[IMAGE_FORMATS[mime]]) as im:
                    if im.format != IMAGE_FORMATS[mime] or im.width * im.height > MAX_IMAGE_PIXELS:
                        raise InvalidMedia("unsupported image")
                    im.verify()
                # verify() checks structure, while load() catches truncated scan data.
                with Image.open(path, formats=[IMAGE_FORMATS[mime]]) as im:
                    im.load()
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            raise InvalidMedia("invalid image") from exc
        return
    fmt = AUDIO_FORMATS.get(mime)
    if not fmt:
        raise InvalidMedia("unsupported media")
    container_bounds(path,mime)
    # Restrict accepted demuxer and protocol. Never follow URLs in uploaded files.
    cmd = ["ffprobe", "-v", "error", "-protocol_whitelist", "file",
           "-format_whitelist", fmt, "-probesize", "5000000", "-analyzeduration", "5000000",
           "-read_intervals", "%+#1", "-show_packets",
           "-show_entries", "format=format_name:stream=codec_type,codec_name:packet=size", "-of", "json",
           str(path)]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=20, check=False)
    except FileNotFoundError as exc:
        raise MediaUnavailable("ffprobe required for audio validation") from exc
    except subprocess.TimeoutExpired as exc:
        raise InvalidMedia("audio validation timed out") from exc
    try:
        if result.returncode or len(result.stdout) > 128 * 1024:
            raise InvalidMedia("invalid audio")
        doc = json.loads(result.stdout)
        formats = doc["format"]["format_name"].split(",")
        streams = doc.get("streams", [])
        if fmt not in formats or not streams or not any(
            int(p.get("size",0))>0 for p in doc.get("packets",[])
        ) or not all(
            s["codec_type"] == "audio" and s.get("codec_name") not in {None, "unknown"} for s in streams
        ):
            raise InvalidMedia("not an audio container")
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise InvalidMedia("invalid audio probe") from exc
