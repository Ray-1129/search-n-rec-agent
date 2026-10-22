"""Inspect Windows process power throttling; opt-in HighQoS affects this process only."""
import ctypes
from ctypes import wintypes


class State(ctypes.Structure):
    _fields_=[('Version',wintypes.ULONG),('ControlMask',wintypes.ULONG),('StateMask',wintypes.ULONG)]


def power_state(pid=None,high_qos=False):
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
    for name in ('GetProcessInformation','SetProcessInformation'):
        getattr(kernel,name).argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    if pid is not None and high_qos:raise ValueError('Only the current process may be modified')
    handle=kernel.GetCurrentProcess() if pid is None else kernel.OpenProcess(0x1000,False,pid)
    if not handle:raise ctypes.WinError(ctypes.get_last_error())
    try:
        state=State(1,0,0)
        if not kernel.GetProcessInformation(handle,4,ctypes.byref(state),ctypes.sizeof(state)):
            raise ctypes.WinError(ctypes.get_last_error())
        before={name:getattr(state,name) for name,_ in state._fields_}
        if high_qos:
            state=State(1,1,0)
            if not kernel.SetProcessInformation(handle,4,ctypes.byref(state),ctypes.sizeof(state)):
                raise ctypes.WinError(ctypes.get_last_error())
        if not kernel.GetProcessInformation(handle,4,ctypes.byref(state),ctypes.sizeof(state)):
            raise ctypes.WinError(ctypes.get_last_error())
        after={name:getattr(state,name) for name,_ in state._fields_}
        if high_qos and (not state.ControlMask&1 or state.StateMask&1):
            raise RuntimeError('Requested HighQoS state was not applied')
        return dict(before=before,after=after,requested_high_qos=high_qos)
    finally:
        if pid is not None:kernel.CloseHandle(handle)


if __name__=='__main__':
    import argparse,json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pid',type=int)
    args=parser.parse_args()
    print(json.dumps(power_state(args.pid)))
