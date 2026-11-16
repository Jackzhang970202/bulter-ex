# -*- coding: utf-8 -*-
"""Windows process containment for workspace commands.

This is not a full OS sandbox. It pins execution to a granted working
directory (enforced by the caller), strips the environment, blocklists shell
metacharacters and wraps the process tree in a Job Object with
kill-on-close, an active-process limit and a memory ceiling.
"""
import os
import sys


class SandboxError(Exception):
    pass


def available():
    return os.name == "nt" and sys.platform == "win32"


def create(memory_mb=2048, max_processes=16):
    if not available():
        return None
    try:
        import win32job
    except Exception:
        return None
    job = win32job.CreateJobObject(None, "")
    info = win32job.QueryInformationJobObject(
        job, win32job.JobObjectExtendedLimitInformation)
    basic = info["BasicLimitInformation"]
    basic["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    basic["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_PROCESS_MEMORY
    basic["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
    basic["ActiveProcessLimit"] = int(max_processes)
    info["ProcessMemoryLimit"] = int(memory_mb) * 1024 * 1024
    info["JobMemoryLimit"] = int(memory_mb) * 1024 * 1024 * 2
    win32job.SetInformationJobObject(
        job, win32job.JobObjectExtendedLimitInformation, info)
    return job


def assign(job, process):
    if not job:
        return False
    import win32api
    import win32con
    import win32job
    handle = win32api.OpenProcess(win32con.PROCESS_SET_QUOTA |
                                  win32con.PROCESS_TERMINATE, False,
                                  process.pid)
    try:
        win32job.AssignProcessToJobObject(job, handle)
        return True
    finally:
        win32api.CloseHandle(handle)


def terminate(job):
    if not job:
        return False
    try:
        import win32job
        win32job.TerminateJobObject(job, 1)
        return True
    except Exception:
        return False


def close(job):
    if not job:
        return
    try:
        job.Close()
    except Exception:
        pass