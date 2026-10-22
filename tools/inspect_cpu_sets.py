"""Read-only Windows CPU topology inventory for reproducible CPU experiments."""
import ctypes
import json
import struct
from pathlib import Path


def inventory():
    n=ctypes.c_ulong()
    api=ctypes.WinDLL('kernel32',use_last_error=True).GetSystemCpuSetInformation
    api(None,0,ctypes.byref(n),None,0)
    buf=ctypes.create_string_buffer(n.value)
    if not api(buf,n.value,ctypes.byref(n),None,0):raise ctypes.WinError(ctypes.get_last_error())
    data=buf.raw
    rows=[]
    offset=0
    while offset<n.value:
        size,kind=struct.unpack_from('II',data,offset)
        if size<20:raise ValueError('Invalid CPU set size')
        if kind==0:
            ident,group,logical,core,cache,numa,eff,flags=struct.unpack_from('IHBBBBBB',data,offset+8)
            rows.append(dict(cpu=logical,core=core,efficiency=eff,group=group,parked=bool(flags&1)))
        offset+=size
    return rows


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    rows=inventory()
    args.output.write_text(json.dumps(rows,indent=2),encoding='utf-8')
    print(json.dumps(rows))
