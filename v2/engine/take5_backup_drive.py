"""Copy verified V2 backup ZIPs into Nigel's configured Studio Drive sync folder.

Use the V1-configured Studio path read-only (fallback to the imported snapshot).
Never accept an arbitrary path from the renderer. Drive for desktop owns cloud
sync; this module verifies the bytes on the local synced filesystem, not cloud.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile

import preset_library as lib

SUBFOLDER = "Studio Manager V2"
MAX_SETTINGS = 256 * 1024


def configured_root(dest):
    # V1 settings are beside its database under the same LOCALAPPDATA root.
    # Do not instantiate V1 Settings (which can create directories).
    settings = dest.parent.parent.parent / "StudioManager" / "settings.json"
    try:
        with settings.open("rb") as f:
            content=f.read(MAX_SETTINGS+1)
        if len(content)>MAX_SETTINGS:
            raise lib.LibraryError("V1 Studio settings are too large; check the Studio location in V1.")
        data=json.loads(content)
        if not isinstance(data,dict):
            raise lib.LibraryError("V1 Studio settings are invalid.")
        root=data.get("studio_root")
        if root:
            if not isinstance(root,str):
                raise lib.LibraryError("V1 Studio location is invalid.")
            return Path(root)/"Patches"
    except FileNotFoundError:
        pass
    except (OSError,ValueError,TypeError) as e:
        if isinstance(e,lib.LibraryError):
            raise
        raise lib.LibraryError("Could not read the configured V1 Studio folder.") from e
    try:
        with lib.read_snapshot(dest) as con:
            row=con.execute("SELECT value FROM setting WHERE key='library_root'").fetchone()
        if row and isinstance(row[0],str) and row[0]:
            return Path(row[0])
    except (sqlite3.Error,lib.LibraryError):
        pass
    raise lib.LibraryError("Studio folder not configured. Load or refresh V1 presets, then retry.")


def target(dest):
    root=configured_root(dest)
    if not root.is_absolute() or root.name.casefold()!="patches" or root.parent.name.casefold()!="studio":
        raise lib.LibraryError("The configured library is not a Studio/Patches folder. Check the Studio location in V1.")
    take5=root/"Take 5"
    parent=take5/"Backups"
    if not parent.is_dir() or not (take5/"Sources").is_dir():
        raise lib.LibraryError("Studio Take 5 backup folder is unavailable. Start Google Drive for desktop and check the Studio location.")
    # Do not follow a user-created redirect at the write destination.
    directory=parent/SUBFOLDER
    if take5.is_symlink() or parent.is_symlink() or directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise lib.LibraryError("The Studio Manager V2 backup folder is a link or not a directory.")
    return directory


def info(dest):
    try:
        directory=target(dest)
        return {"available":True,"folder":str(directory),"exists":directory.is_dir(),"message":""}
    except (OSError,lib.LibraryError) as e:
        return {"available":False,"folder":None,"exists":False,"message":str(e)}


def digest(path,limit):
    if path.is_symlink() or not path.is_file():
        raise lib.LibraryError("Backup path is not a regular file.")
    with path.open("rb") as f:
        data=f.read(limit+1)
    if len(data)>limit:
        raise lib.LibraryError("Backup exceeds the archive size limit.")
    return len(data),hashlib.sha256(data).hexdigest()


def copy_verified(dest,path,verify,limit):
    """Publish exact verified bytes with no overwrite, or verify an existing copy."""
    verify(path)
    size,sha=digest(path,limit)
    directory=target(dest)
    directory.mkdir(exist_ok=True)
    if directory.is_symlink() or not directory.is_dir():
        raise lib.LibraryError("Studio Manager V2 backup folder is not a regular directory.")
    dst=directory/path.name
    def check_existing():
        if digest(dst,limit)!=(size,sha):
            raise lib.LibraryError("A different Drive-folder file has the same name. Neither copy was changed.")
        verify(dst)
        return "already"
    if dst.exists() or dst.is_symlink():
        return check_existing()
    fd,temp=tempfile.mkstemp(prefix=".copy-",suffix=".partial",dir=directory)
    temp=Path(temp)
    try:
        with os.fdopen(fd,"wb") as file, path.open("rb") as src:
            data=src.read(limit+1)
            if len(data)!=size or hashlib.sha256(data).hexdigest()!=sha:
                raise lib.LibraryError("The local backup changed during copy.")
            file.write(data);file.flush();os.fsync(file.fileno())
        if digest(temp,limit)!=(size,sha):
            raise lib.LibraryError("The copied backup bytes did not verify.")
        verify(temp)
        try:
            # Windows rename fails if the target exists. For POSIX synthetic
            # tests use hard-link for the same no-replace guarantee.
            if os.name=="nt":
                os.rename(temp,dst)
            else:
                os.link(temp,dst)
        except FileExistsError:
            return check_existing()
        if digest(dst,limit)!=(size,sha):
            raise lib.LibraryError("The published Drive-folder copy did not verify; the local backup is safe.")
        return "copied"
    finally:
        if temp.exists():
            temp.unlink()
