"""Bounded retry policy for temporary connection failures; never bypass access controls."""
import re

class RetryableTransfer(RuntimeError):
    pass

MAX_ATTEMPTS=4
RETRY_DELAYS=(60,180,300)
HOST_COOLDOWNS=(30,90,180)

def http_status(exc):
    m=re.search(r"\b(?:http(?: error)?[\s:]*|status(?: code)?[: ]+)([1-5]\d\d)\b",str(exc),re.I)
    return int(m[1]) if m else None

def permanent_access_error(exc):
    return http_status(exc) in (401,403,404,410,451)

def retryable_error(exc):
    if isinstance(exc,RetryableTransfer):return True
    s=str(exc).lower()
    if permanent_access_error(exc):return False
    if http_status(exc) in (408,425,429,500,502,503,504):return True
    return bool(re.search(r"\b(?:429|502|503|504)\b|too many requests|timed? out|timeout|connection reset|connection aborted|connection refused|temporar(?:y|ily) unavailable|network is unreachable|remote end closed|incomplete read|broken pipe|aria2 pozostawił",s))

def retry_plan(attempt,segments):
    if attempt>=MAX_ATTEMPTS:return None
    i=max(0,min(attempt-1,len(RETRY_DELAYS)-1))
    return RETRY_DELAYS[i],HOST_COOLDOWNS[i],max(1,int(segments)//2)