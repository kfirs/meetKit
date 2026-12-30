"""Consume a private process log to EOF, retaining only a bounded prefix.

Never impose a process-wide file limit on an emulator's virtual user disk.
No raw output is printed. Return nonzero on I/O failure.
"""
import sys
from pathlib import Path

def consume(source,destination,limit):
    if not 0<limit<=16*1024*1024:
        raise ValueError("Invalid bounded log limit")
    total=0
    with Path(destination).open("xb") as out:
        while True:
            chunk=source.read(65536)
            if not chunk:break
            remaining=max(0,limit-total)
            if remaining:
                kept=chunk[:remaining];out.write(kept);total+=len(kept)
    return total

if __name__=="__main__":
    consume(sys.stdin.buffer,sys.argv[1],int(sys.argv[2]))
