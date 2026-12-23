"""Application-owned scratch folders: protected visibility and safe cleanup."""
import os
from pathlib import Path
import re
import shutil
import stat

JOB_ID=re.compile(r"[a-f0-9]{32}")
TERMINAL={"gotowe","błąd","anulowano"}

def windows_attributes(path):
    if os.name!="nt":return None
    import ctypes
    from ctypes import wintypes
    get=ctypes.WinDLL("kernel32",use_last_error=True).GetFileAttributesW
    get.argtypes=[wintypes.LPCWSTR];get.restype=wintypes.DWORD
    value=get(str(path))
    return None if value==0xffffffff else int(value)

def protect_visibility(path):
    if os.name!="nt":return True
    import ctypes
    from ctypes import wintypes
    value=windows_attributes(path)
    if value is None or value&0x400:return False # no reparse points
    set_attrs=ctypes.WinDLL("kernel32",use_last_error=True).SetFileAttributesW
    set_attrs.argtypes=[wintypes.LPCWSTR,wintypes.DWORD];set_attrs.restype=wintypes.BOOL
    return bool(set_attrs(str(path),value|0x2|0x4))

def is_redirected(path):
    # lstat checks an existing entry without following it. Resolving a non-existing
    # path while another worker creates/removes its parent is racy on Windows.
    try:info=path.lstat()
    except FileNotFoundError:return False
    return stat.S_ISLNK(info.st_mode) or getattr(info,"st_reparse_tag",0) in (0xA0000003,0xA000000C)

def managed_root(folder):
    root=Path(folder).resolve()/".tranyvid"
    if is_redirected(root):raise ValueError("Nieoczekiwane przekierowanie katalogu roboczego")
    return root

def checked_workdir(folder,jid):
    if not JOB_ID.fullmatch(str(jid)):raise ValueError("Nieprawidłowy identyfikator zadania")
    root=managed_root(folder)
    work=root/str(jid)
    if is_redirected(work):raise ValueError("Nieoczekiwane przekierowanie folderu zadania")
    return root,work

def make_workdir(folder,jid):
    for _ in range(5):
        root,work=checked_workdir(folder,jid)
        try:
            work.mkdir(parents=True,exist_ok=True)
            protect_visibility(root);protect_visibility(work)
            return work
        except FileNotFoundError:
            # Empty root can disappear between two worker mkdir operations.
            continue
    raise OSError("Nie udało się utworzyć katalogu roboczego")

def remove_empty_root(root):
    """Remove an empty scratch root, including the retired 0.3.2 lock file."""
    try:
        children=list(root.iterdir())
        if len(children)==1 and children[0].name=="publication.lock":
            legacy=children[0]
            if legacy.is_file() and not legacy.is_symlink():legacy.unlink()
        root.rmdir()
    except OSError:
        # Nonempty or busy directories must remain untouched until the next cleanup.
        pass

def clear_job_workspace(folder,jid,strict=False):
    """Only remove one validated application job directory; never a published video."""
    try:
        root,work=checked_workdir(folder,jid)
        if work.exists():
            if not work.is_dir():raise ValueError("Nieoczekiwana zawartość katalogu roboczego")
            shutil.rmtree(work)
        remove_empty_root(root)
        return True
    except (OSError,ValueError,RuntimeError):
        if strict:raise
        return False

def reconcile_workdirs(folder,status_by_id,active_ids=()):
    """Hide all recognized scratch folders; clean terminal jobs, not pending/resumable ones."""
    try:
        root=managed_root(folder)
        if not root.is_dir():return
        protect_visibility(root)
        for child in list(root.iterdir()):
            if not JOB_ID.fullmatch(child.name) or not child.is_dir() or is_redirected(child):continue
            if child.name in active_ids:
                protect_visibility(child)
            elif status_by_id.get(child.name) in TERMINAL:
                clear_job_workspace(folder,child.name)
            else:
                # Unknown or deferred work is kept, not blindly deleted.
                protect_visibility(child)
        remove_empty_root(root)
    except (OSError,ValueError,RuntimeError):
        pass
