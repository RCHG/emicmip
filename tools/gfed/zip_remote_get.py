#!/usr/bin/env python3
# ╭────────────────────────────────────────────────────────────────────────────╮
# │ zip_remote_get.py                                     (updated 2026-12)    │
# │                                                                            │
# │ Author:  Ramiro Checa-Garcia (KNMI)                                        │
# │ Purpose: List or extract members of a remote zip with HTTP range           │
# │          requests, without downloading the whole archive (GFED5.1 daily    │
# │          zip in Zenodo is 18.4 GB). Standard library only.                 │
# │                                                                            │
# │ LLMs:    Initial version created by LLMs under developer directives.       │
# │          Developers provided method, sources, testing ideas. LLMs did      │
# │          the low level coding.                                             │
# │          Final version edited (and validated) by developer.                │
# │                                                                            │
# │ Usage:   python3 zip_remote_get.py URL                 list members        │
# │          python3 zip_remote_get.py URL OUTDIR NAME...  extract members     │
# │                                        whose name ends with NAME           │
# ╰────────────────────────────────────────────────────────────────────────────╯

import io
import os
import sys
import urllib.request
import zipfile


class HttpFile(io.RawIOBase):
    """Read-only seekable file over HTTP range requests.

    Each read is one HTTP request with a Range header, so zipfile can read the
    central directory and single members of a remote archive without
    downloading all of it.

    Attributes:
        url: URL of the file, after redirects.
        size: size in bytes (Content-Length of a HEAD request).
        pos: current position in bytes.
    """

    def __init__(self, url):
        """Open the remote file: one HEAD request for its final URL and size.

        Args:
            url: URL of the file.
        """
        self.url = url
        self.pos = 0
        req = urllib.request.Request(url, method="HEAD",
                                     headers={"User-Agent": "python-urllib"})
        with urllib.request.urlopen(req, timeout=60) as r:
            self.url = r.geturl()
            self.size = int(r.headers["Content-Length"])

    def seekable(self):
        """Declare the file seekable, so zipfile can jump to the central directory.

        zipfile reads the member list at the end of the archive and then each
        member at its offset; every position is reachable with an HTTP range.

        RChG -> this is needed because the library offers a protocol (io.RawIOBase)
                whose default answer is False; we override it to say True.
        Returns:
            True.
        """
        return True

    def readable(self):
        """Declare the file readable, as io.BufferedReader requires.

        RChG -> this is needed because the library offers a protocol (io.RawIOBase)
                whose default answer is False; we override it to say True.
        Returns:
            True.
        """
        return True

    def tell(self):
        """Return the current position in bytes."""
        return self.pos

    def seek(self, offset, whence=0):
        """Move the current position.

        Args:
            offset: number of bytes.
            whence: 0 from the start, 1 from the current position, 2 from the end.

        Returns:
            The new position in bytes.
        """
        if whence == 0:
            self.pos = offset
        elif whence == 1:
            self.pos += offset
        else:
            self.pos = self.size + offset
        return self.pos

    def read(self, n=-1):
        """Read bytes from the current position with one range request.

        Args:
            n: number of bytes to read; -1 reads to the end.

        Returns:
            The bytes read (empty at the end of the file).
        """
        if n < 0:
            n = self.size - self.pos
        if n == 0 or self.pos >= self.size:
            return b""
        end = min(self.pos + n, self.size) - 1
        req = urllib.request.Request(
            self.url, headers={"Range": f"bytes={self.pos}-{end}",
                               "User-Agent": "python-urllib"})
        with urllib.request.urlopen(req, timeout=300) as r:
            data = r.read()
        self.pos += len(data)
        return data

    def readinto(self, b):
        """Read into a buffer (used by io.BufferedReader).

        Args:
            b: writable buffer.

        Returns:
            Number of bytes read.
        """
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)


def main():
    """List the members of the zip (URL only) or extract members.

    With OUTDIR and NAMEs, each member whose name ends with a NAME is written to
    OUTDIR as .part and renamed when complete.
    """
    url = sys.argv[1]
    fh = io.BufferedReader(HttpFile(url), buffer_size=4 * 1024 * 1024)
    zf = zipfile.ZipFile(fh)
    if len(sys.argv) == 2:
        for i in zf.infolist():
            print(f"{i.file_size:>12d} {i.compress_size:>12d} {i.filename}")
        return
    outdir = sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    for want in sys.argv[3:]:
        for i in zf.infolist():
            if i.filename.endswith(want) and "__MACOSX" not in i.filename:
                out = os.path.join(outdir, os.path.basename(i.filename))
                with zf.open(i) as src, open(out + ".part", "wb") as dst:
                    while True:
                        buf = src.read(8 * 1024 * 1024)
                        if not buf:
                            break
                        dst.write(buf)
                os.replace(out + ".part", out)
                print("written", out, os.path.getsize(out))


if __name__ == "__main__":
    main()
