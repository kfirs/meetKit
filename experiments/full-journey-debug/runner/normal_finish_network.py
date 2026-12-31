import re
from normal_finish_oracle import Hold, need
LISTENER_PREFIX={5554:'CONSOLE',5555:'ADB'}
LISTENER_SUFFIXES=('ABSENT','DUPLICATE','LOOPBACK','OWNER','READ')
LISTENER_CODES=frozenset(prefix+'_LISTENER_'+suffix for prefix in LISTENER_PREFIX.values() for suffix in LISTENER_SUFFIXES)

# Exact emulator 17302827 source 380d155cdad3474398a59ebbef25122b5eddcfa5,
# android/android-emu/android/console.cpp: android_console_start opens both
# socket_loopback4_server and socket_loopback6_server independently.
# Same exact pinned source android/android-emu/android/emulation/AdbHostListener.cpp
# uses createTcpLoopbackServer with kIPv4AndOptionalIPv6 (or IPv6 only).
_DUAL_LOOPBACK_OWNED=re.compile(r'users:\(\("[A-Za-z0-9_.-]{1,64}",pid=([1-9][0-9]*),fd=[0-9]+\)\)')

def dual_listener_observation(raw,pid,port):
    """Return finite redacted receipt, hold code (or None), selected address(es).
    No diagnostic contains addresses, PIDs, process names, or raw socket text.
    """
    need(type(port) is int and port in (5554,5555),'CONTROL_LISTENER_READ')
    label=LISTENER_PREFIX[port]
    ipv4,ipv6=f'127.0.0.1:{port}',f'[::1]:{port}'
    if type(raw) is not str or len(raw)>65536 or type(pid) is not int or pid<=1:
        return f'HOST_{label}_LISTENERS:V4_0:V6_0:OTHER_0:OWNER_INVALID',label+'_LISTENER_READ',None
    rows=[x.strip() for x in raw.splitlines() if x.strip()]
    addresses=[];owners=[];other=0
    for row in rows:
        columns=row.split(maxsplit=5)
        if len(columns)!=6 or columns[0]!='LISTEN' or not all(re.fullmatch(r'[0-9]+',x) for x in columns[1:3]) or (columns[3],columns[4]) not in {(ipv4,'0.0.0.0:*'),(ipv6,'[::]:*')}:
            other+=1
        else:
            addresses.append(columns[3])
        owner=_DUAL_LOOPBACK_OWNED.fullmatch(columns[5]) if len(columns)==6 else None
        owners.append('MATCH' if owner and owner.group(1)==str(pid) else 'FOREIGN' if owner else 'INVALID')
    v4=addresses.count(ipv4);v6=addresses.count(ipv6)
    owner='NONE' if not rows else 'INVALID' if 'INVALID' in owners else 'FOREIGN' if 'FOREIGN' in owners else 'MATCH'
    count=lambda n:str(n) if n<=2 else 'MANY'
    receipt=f'HOST_{label}_LISTENERS:V4_{count(v4)}:V6_{count(v6)}:OTHER_{count(other)}:OWNER_{owner}'
    code=(label+'_LISTENER_ABSENT' if not rows else
          label+'_LISTENER_DUPLICATE' if len(rows)>2 or v4>1 or v6>1 else
          label+'_LISTENER_LOOPBACK' if other else
          label+'_LISTENER_OWNER' if owner!='MATCH' else None)
    return receipt,code,None if code else ','.join(sorted(addresses))


def verify_control_socket(raw,pid,port):
    receipt,code,selected=dual_listener_observation(raw,pid,port)
    if code is not None:raise Hold(code)
    return selected
