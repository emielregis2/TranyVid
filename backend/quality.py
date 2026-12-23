"""Deterministic format selection, independent of any website."""
MAX_HEIGHT = 1440

def number(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0

def source_mp4(f):
    return f.get("ext") == "mp4" and not str(f.get("protocol", "")).startswith("m3u8")

VIDEO_EXTENSIONS={"mp4","ts","webm","mov","mkv","flv"}

def video_evidence(f):
    # A missing codec is not the same as an explicitly audio-only stream.
    codec=f.get("vcodec")
    if codec=="none":return False
    if codec:return True
    protocol=str(f.get("protocol") or "").lower()
    return (number(f.get("height"))>0 and str(f.get("ext") or "").lower() in VIDEO_EXTENSIONS
            and (protocol in ("http","https","http_dash_segments","dash") or protocol.startswith("m3u8")))

def eligible_video(f):
    return not f.get("has_drm") and video_evidence(f) and 0<number(f.get("height"))<=MAX_HEIGHT

def choose_format(formats):
    video = [f for f in formats if eligible_video(f)]
    if not video:
        return None
    def score(f):
        return (number(f["height"]), source_mp4(f),
                number(f.get("vbr") or f.get("tbr")), f.get("acodec") not in (None, "none"))
    audio = [f for f in formats if not f.get("has_drm")
             and f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
    # Resolution is the primary criterion; prefer MP4 among equal heights.
    # Attach a companion audio stream whenever available, but don't silently
    # select a lower resolution solely because the highest source is silent.
    best = max(video, key=score)
    sound = None
    if best.get("acodec") in (None, "none") and audio:
        sound = max(audio, key=lambda a: (a.get("ext") == "m4a", number(a.get("abr") or a.get("tbr"))))
    return best, sound, score(best)

def selector(choice):
    """yt-dlp custom format function; called on freshly extracted metadata."""
    video, audio, _ = choice
    if not video.get("vcodec"):
        # The extractor confirmed video dimensions, not a particular codec.
        video=dict(video,vcodec="unknown")
    if audio:
        yield {
            "format_id": video["format_id"] + "+" + audio["format_id"],
            "ext": "mkv",
            "requested_formats": [video, audio],
            "protocol": video.get("protocol", "https") + "+" + audio.get("protocol", "https"),
        }
    else:
        yield video