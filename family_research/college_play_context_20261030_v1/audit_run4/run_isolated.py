"""Linux seccomp audit: preload reviewed sources/data, deny file/network access.

No secrets or environment are forwarded. Code executes only after the kernel
filter is installed. Audit results leave via an existing stdout pipe.
"""
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys


def restrict():
    sec = ctypes.CDLL('libseccomp.so.2')
    sec.seccomp_init.argtypes = [ctypes.c_uint32]
    sec.seccomp_init.restype = ctypes.c_void_p
    sec.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    sec.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    sec.seccomp_load.argtypes = [ctypes.c_void_p]
    sec.seccomp_release.argtypes = [ctypes.c_void_p]
    ctx = sec.seccomp_init(0x7fff0000)
    if not ctx: raise RuntimeError('seccomp unavailable')
    denied = ('socket socketpair connect accept accept4 bind listen sendto sendmsg recvfrom recvmsg '
              'open openat openat2 creat execve execveat fork vfork clone clone3 ptrace '
              'mount umount2 chroot unshare setns process_vm_readv process_vm_writev '
              'unlink unlinkat rename renameat renameat2 mkdir mkdirat rmdir link linkat '
              'symlink symlinkat truncate chmod fchmodat chown fchownat mknod mknodat '
              'io_uring_setup io_uring_enter io_uring_register kill tkill tgkill').split()
    for name in denied:
        call = sec.seccomp_syscall_resolve_name(name.encode())
        if call >= 0 and sec.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, call, 0) != 0:
            raise RuntimeError('filter rule failed')
    if sec.seccomp_load(ctx) != 0: raise RuntimeError('filter could not load')
    sec.seccomp_release(ctx)


def child():
    # Preload standard library dependencies before denying every new file open.
    import collections, datetime, math, statistics, copy, unittest, types, socket
    import traceback, linecache, difflib, pprint, decimal, fractions
    work = Path(__file__).resolve().parent
    names = ('college_history', 'hypotheses', 'test_hypotheses', 'run_audit')
    codes = {name: compile((work/(name+'.py')).read_text(), '<'+name+'>', 'exec') for name in names}
    source = work/'COLLEGE_PATTERN_PACK.json'
    if not source.exists(): source = work.parent/'COLLEGE_PATTERN_PACK.json'
    raw = source.read_bytes()
    pack, digest = json.loads(raw), hashlib.sha256(raw).hexdigest()
    pack['_later_input']=json.loads((work/'LATER_INPUT.json').read_text())
    resource.setrlimit(resource.RLIMIT_CPU, (45,45))
    resource.setrlimit(resource.RLIMIT_AS, (512*1024*1024,)*2)
    resource.setrlimit(resource.RLIMIT_FSIZE, (16*1024*1024,)*2)
    restrict()
    for attempt in (lambda: open('/etc/passwd'), lambda: open('/tmp/write-test','w'), lambda:socket.socket()):
        try: attempt()
        except PermissionError: pass
        else: raise RuntimeError('isolation check failed')
    for name in names:
        module = types.ModuleType(name)
        module.__file__ = '<'+name+'>'
        sys.modules[name] = module
        exec(codes[name],module.__dict__)
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules['test_hypotheses'])
    test_result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not test_result.wasSuccessful(): sys.exit(1)
    result, features = sys.modules['run_audit'].audit(pack,digest)
    print(json.dumps({'isolation':'kernel seccomp: file opens/writes, sockets and process spawning denied; clean environment; preloaded source/data only',
                      'tests_run':test_result.testsRun,'audit':result,'features':features}))


def main():
    work = Path(__file__).resolve().parent
    run = subprocess.run(['/usr/bin/python3','-I','-B',str(Path(__file__).resolve()),'--child'],
                         env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},stdin=subprocess.DEVNULL,
                         capture_output=True,text=True,timeout=60)
    (work/'VALIDATION.log').write_text(run.stderr)
    if run.returncode:
        print(run.stdout,run.stderr); sys.exit(run.returncode)
    result = json.loads(run.stdout)
    (work/'AUDIT_RESULTS.json').write_text(json.dumps(result['audit'],indent=2)+'\n')
    (work/'NORMALIZED_HISTORY.json').write_text(json.dumps(result['features'],indent=2)+'\n')
    (work/'VALIDATION.log').write_text(result['isolation']+'\n'+run.stderr)
    print(json.dumps({'source_sha256':result['audit']['source_sha256'],
        'summary':result['audit']['summary'], 'final_status':result['audit']['final_status'], 'forecasts':len(result['audit']['forecasts'])},indent=2))
    print(result['isolation'])


if __name__=='__main__':
    if sys.argv[-1:] == ['--child']: child()
    else: main()
