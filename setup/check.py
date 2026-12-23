"""What is this computer, and how big a model could it hold? Changes nothing. The Windows and Linux parts are untested."""
import json
import os
import platform
import shutil
import subprocess


def run(*a):
    try: return subprocess.run(a, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception: return ""


def main():
    o = platform.system(); r = dict(system=o, version=platform.release(), processor=platform.machine(), cores=os.cpu_count(), free_disk_gb=round(shutil.disk_usage(os.path.expanduser("~")).free / 1e9)); ram = vram = 0
    if o == "Darwin":
        r["version"] = "macOS " + run("sw_vers", "-productVersion"); r["processor"] = run("sysctl", "-n", "machdep.cpu.brand_string"); ram = int(run("sysctl", "-n", "hw.memsize") or 0) / 2**30
        r["graphics"] = "built in, shares the main memory" if platform.machine() == "arm64" else "separate or Intel"
        try: r["sound"] = [dict(name=d["_name"], microphone="coreaudio_device_input" in d, speaker="coreaudio_device_output" in d) for x in json.loads(run("system_profiler", "SPAudioDataType", "-json"))["SPAudioDataType"] for d in x.get("_items", [])]
        except Exception: r["sound"] = "couldn't read"
        r["tools"] = {t: bool(shutil.which(t)) for t in ("swiftc", "uv", "brew", "llama-server")}
    elif o == "Linux":
        try: ram = int(open("/proc/meminfo").readline().split()[1]) / 2**20
        except Exception: pass
        r["graphics"] = run("sh", "-c", "lspci | grep -iE 'vga|3d|display'") or "unknown"; r["sound"] = run("sh", "-c", "arecord -l; aplay -l") or "unknown"
    elif o == "Windows":
        ps = lambda c: run("powershell", "-NoProfile", "-Command", c)
        try: ram = int(ps("(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory")) / 2**30
        except ValueError: pass
        r["graphics"] = ps("(Get-CimInstance Win32_VideoController).Name"); r["sound"] = ps("(Get-CimInstance Win32_SoundDevice).Name")
    try: vram = max(int(x) for x in run("nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits").split()) / 1024
    except ValueError: pass
    r["memory_gb"] = round(ram); room = max(vram - 2, min(ram - 10, 0.6 * ram), 1.5 if ram >= 8 else 0)
    if vram: r["graphics_memory_gb"] = round(vram)
    r["largest_model_file_gb"] = round(room, 1); r["supported_by_this_code"] = o == "Darwin" and platform.machine() == "arm64"
    r["note"] = "largest_model_file_gb is only a starting guess that leaves room for speech and normal apps. The contest decides."
    print(json.dumps(r, indent=1))


if __name__ == "__main__": main()
